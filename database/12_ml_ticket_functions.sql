
-- CloudGuard - Extension Machine Learning
-- Migration 12 : creation securisee des incidents ML.

BEGIN;

-- 1. Extension des roles applicatifs

ALTER TABLE public.app_user
DROP CONSTRAINT app_user_role_check;

ALTER TABLE public.app_user
ADD CONSTRAINT app_user_role_check
CHECK (role IN (
    'ADMIN',
    'TECHNICIAN',
    'SUPERVISOR',
    'SERVICE'
));

-- 2. Creation de l'identite applicative ML

INSERT INTO public.app_user (
    name,
    email,
    role,
    password_hash
)
VALUES (
    'CloudGuard ML',
    'ml@cloudguard.invalid',
    'SERVICE',
    'DISABLED_SERVICE_ACCOUNT'
);

-- 3. Protection du lien entre prediction et incident

REVOKE UPDATE (incident_id, recommended_technician_id)
ON public.ml_prediction
FROM cloudguard_ml;

REVOKE INSERT ON public.ml_prediction
FROM cloudguard_ml;

GRANT INSERT (
    log_id,
    model_name,
    model_version,
    is_anomaly,
    anomaly_score,
    predicted_priority,
    confidence,
    recommended_technician_id,
    window_start,
    window_end
)
ON public.ml_prediction
TO cloudguard_ml;

-- 4. Fonction securisee de creation des tickets

CREATE FUNCTION public.create_ml_incident(
    p_prediction_id bigint,
    p_title text,
    p_description text
)
RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_prediction public.ml_prediction%ROWTYPE;
    v_log public.system_log%ROWTYPE;
    v_actor_id bigint;
    v_incident_id bigint;
    v_previous_actor text;
BEGIN

    -- Verrouillage pour eviter deux creations simultanees
    -- a partir de la meme prediction.

    SELECT *
    INTO v_prediction
    FROM public.ml_prediction
    WHERE id = p_prediction_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Prediction ML introuvable';
    END IF;

    -- Idempotence : retourner le ticket deja cree.

    IF v_prediction.incident_id IS NOT NULL THEN
        RETURN v_prediction.incident_id;
    END IF;

    -- Verification de la prediction.

    IF NOT v_prediction.is_anomaly THEN
        RAISE EXCEPTION
            'Une prediction normale ne peut pas creer un incident';
    END IF;

    IF v_prediction.predicted_priority IS NULL THEN
        RAISE EXCEPTION 'Priorite ML manquante';
    END IF;

    -- Validation du titre et de la description.

    IF p_title IS NULL
       OR length(btrim(p_title)) NOT BETWEEN 1 AND 180 THEN
        RAISE EXCEPTION 'Titre ML invalide';
    END IF;

    IF p_description IS NULL
       OR length(btrim(p_description)) NOT BETWEEN 1 AND 4000 THEN
        RAISE EXCEPTION 'Description ML invalide';
    END IF;

    -- Recuperation du log source.

    SELECT *
    INTO v_log
    FROM public.system_log
    WHERE id = v_prediction.log_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Log source introuvable';
    END IF;

    IF v_log.service_id IS NULL THEN
        RAISE EXCEPTION 'Service du log non identifie';
    END IF;

    -- Recuperation de l'identite applicative ML.

    SELECT id
    INTO v_actor_id
    FROM public.app_user
    WHERE email = 'ml@cloudguard.invalid'
      AND role = 'SERVICE';

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Identite applicative ML introuvable';
    END IF;

    -- Verification du technicien recommande.

    IF v_prediction.recommended_technician_id IS NOT NULL
       AND NOT EXISTS (
           SELECT 1
           FROM public.app_user
           WHERE id = v_prediction.recommended_technician_id
             AND role = 'TECHNICIAN'
       ) THEN
        RAISE EXCEPTION 'Technicien recommande invalide';
    END IF;

    -- Identification de l'auteur pour les triggers existants.

    v_previous_actor :=
        current_setting('cloudguard.actor_id', true);

    PERFORM set_config(
        'cloudguard.actor_id',
        v_actor_id::text,
        true
    );

    -- Creation initiale du ticket OPEN et non affecte.

    INSERT INTO public.incident (
        title,
        description,
        priority,
        service_id,
        created_by,
        source
    )
    VALUES (
        btrim(p_title),
        btrim(p_description),
        v_prediction.predicted_priority,
        v_log.service_id,
        v_actor_id,
        'ML'
    )
    RETURNING id INTO v_incident_id;

    -- Affectation automatique si un technicien est recommande.

    IF v_prediction.recommended_technician_id IS NOT NULL THEN

        UPDATE public.incident
        SET assigned_to =
            v_prediction.recommended_technician_id
        WHERE id = v_incident_id;

    END IF;

    -- Association entre la prediction et le ticket.

    UPDATE public.ml_prediction
    SET incident_id = v_incident_id
    WHERE id = p_prediction_id;

    -- Restauration du contexte applicatif precedent.

    PERFORM set_config(
        'cloudguard.actor_id',
        coalesce(v_previous_actor, ''),
        true
    );

    RETURN v_incident_id;

END;
$$;

-- 5. Restriction des droits d'execution

REVOKE ALL ON FUNCTION
public.create_ml_incident(bigint, text, text)
FROM PUBLIC;

GRANT EXECUTE ON FUNCTION
public.create_ml_incident(bigint, text, text)
TO cloudguard_ml;

COMMIT;
