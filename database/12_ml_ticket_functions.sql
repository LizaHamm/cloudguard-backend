
-- CloudGuard - Extension Machine Learning
-- Migration 12 : identite ML et permissions applicatives.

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

-- La fonction finale create_ml_incident est definie
-- dans la migration 16, apres les contraintes de correlation.

COMMIT;
