-- Migration 16 : Protection contre les tickets synthetiques
-- Conservation des protections des migrations precedentes.

BEGIN;

-- Configuration de securite ML.
-- Les tickets synthetiques sont interdits par defaut.

CREATE TABLE public.ml_settings (
    id smallint PRIMARY KEY CHECK (id = 1),
    allow_synthetic_incidents boolean NOT NULL DEFAULT false
);

INSERT INTO public.ml_settings (
    id, allow_synthetic_incidents
)
VALUES (1, false);

REVOKE ALL ON public.ml_settings FROM PUBLIC;
REVOKE ALL ON public.ml_settings FROM cloudguard_ml;
REVOKE ALL ON public.ml_settings FROM cloudguard_app;



CREATE OR REPLACE FUNCTION public.create_ml_incident(
    p_prediction_id bigint,
    p_title text,
    p_description text
)
RETURNS bigint
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $function$

DECLARE
    v_prediction public.ml_prediction%ROWTYPE;
    v_log public.system_log%ROWTYPE;
    v_actor_id bigint;
    v_incident_id bigint;
    v_previous_actor text;
    v_created boolean;

BEGIN

    -- 1. Verrouiller la prediction.

    SELECT *
    INTO v_prediction
    FROM public.ml_prediction
    WHERE id = p_prediction_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Prediction ML introuvable';
    END IF;

    -- 2. Garantir l'idempotence.

    IF v_prediction.incident_id IS NOT NULL THEN
        RETURN v_prediction.incident_id;
    END IF;

    -- 3. Valider la prediction.

    IF NOT v_prediction.is_anomaly THEN
        RAISE EXCEPTION
            'Une prediction normale ne peut pas creer un incident';
    END IF;

    IF v_prediction.predicted_priority IS NULL THEN
        RAISE EXCEPTION 'Priorite ML manquante';
    END IF;

    IF v_prediction.correlation_key IS NULL THEN
        RAISE EXCEPTION 'Cle de correlation ML manquante';
    END IF;

    -- 4. Valider le contenu du ticket.

    IF p_title IS NULL
       OR length(btrim(p_title)) NOT BETWEEN 1 AND 180 THEN
        RAISE EXCEPTION 'Titre ML invalide';
    END IF;

    IF p_description IS NULL
       OR length(btrim(p_description)) NOT BETWEEN 1 AND 4000 THEN
        RAISE EXCEPTION 'Description ML invalide';
    END IF;

    -- 5. Recuperer le log source.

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


    -- Interdire les tickets synthetiques par defaut.

    IF v_log.is_synthetic AND NOT EXISTS (
        SELECT 1
        FROM public.ml_settings
        WHERE id = 1
          AND allow_synthetic_incidents = true
    ) THEN
        RAISE EXCEPTION
            'Creation de ticket synthetique interdite';
    END IF;

    -- 6. Recuperer l'identite applicative ML.

    SELECT id
    INTO v_actor_id
    FROM public.app_user
    WHERE email = 'ml@cloudguard.invalid'
      AND role = 'SERVICE';

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Identite applicative ML introuvable';
    END IF;

    -- 7. Verifier le technicien recommande.

    IF v_prediction.recommended_technician_id IS NOT NULL
       AND NOT EXISTS (
           SELECT 1
           FROM public.app_user
           WHERE id = v_prediction.recommended_technician_id
             AND role = 'TECHNICIAN'
       ) THEN
        RAISE EXCEPTION 'Technicien recommande invalide';
    END IF;

    -- 8. Configurer le contexte d'historisation.

    v_previous_actor :=
        current_setting('cloudguard.actor_id', true);

    PERFORM set_config(
        'cloudguard.actor_id',
        v_actor_id::text,
        true
    );

    -- 9. Rechercher ou creer un incident correle.
    -- La boucle gere egalement les conflits concurrents.

    LOOP

        SELECT id
        INTO v_incident_id
        FROM public.incident
        WHERE service_id = v_log.service_id
          AND correlation_key = v_prediction.correlation_key
          AND source = 'ML'
          AND status IN ('OPEN', 'IN_PROGRESS')
        FOR UPDATE;

        IF FOUND THEN
            v_created := false;
            EXIT;
        END IF;

        INSERT INTO public.incident (
            title,
            description,
            priority,
            service_id,
            created_by,
            source,
            correlation_key
        )
        VALUES (
            btrim(p_title),
            btrim(p_description),
            v_prediction.predicted_priority,
            v_log.service_id,
            v_actor_id,
            'ML',
            v_prediction.correlation_key
        )
        ON CONFLICT (service_id, correlation_key)
        WHERE source = 'ML'
          AND status IN ('OPEN', 'IN_PROGRESS')
          AND correlation_key IS NOT NULL
        DO NOTHING
        RETURNING id INTO v_incident_id;

        IF FOUND THEN
            v_created := true;
            EXIT;
        END IF;

    END LOOP;

    -- 10. Affecter uniquement les nouveaux tickets.

    IF v_created
       AND v_prediction.recommended_technician_id IS NOT NULL THEN

        UPDATE public.incident
        SET assigned_to =
            v_prediction.recommended_technician_id
        WHERE id = v_incident_id;

    END IF;

    -- 11. Associer la prediction au ticket.

    UPDATE public.ml_prediction
    SET incident_id = v_incident_id
    WHERE id = p_prediction_id;

    -- 12. Restaurer le contexte precedent.

    PERFORM set_config(
        'cloudguard.actor_id',
        coalesce(v_previous_actor, ''),
        true
    );

    RETURN v_incident_id;

END;

$function$;

-- Maintenir les permissions restrictives.

REVOKE ALL
ON FUNCTION public.create_ml_incident(bigint, text, text)
FROM PUBLIC;

GRANT EXECUTE
ON FUNCTION public.create_ml_incident(bigint, text, text)
TO cloudguard_ml;

COMMIT;
