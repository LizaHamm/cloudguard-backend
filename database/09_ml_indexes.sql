
-- CloudGuard - Extension Machine Learning
-- Migration 09 : indexation des donnees ML.

BEGIN;

-- 1. Recherche chronologique des logs

CREATE INDEX idx_system_log_logged_at
ON public.system_log (logged_at DESC);

-- 2. Analyse temporelle par source technique

CREATE INDEX idx_system_log_source_logged_at
ON public.system_log (source, logged_at DESC);

-- 3. Analyse temporelle par service metier

CREATE INDEX idx_system_log_service_logged_at
ON public.system_log (service_id, logged_at DESC);

-- 4. Recherche des logs en erreur

CREATE INDEX idx_system_log_error_logged_at
ON public.system_log (logged_at DESC)
WHERE severity IN ('ERROR', 'CRITICAL');

-- 5. Recherche des predictions associees aux logs

CREATE INDEX idx_ml_prediction_log_id
ON public.ml_prediction (log_id);

-- 6. Recherche des predictions associees aux incidents

CREATE INDEX idx_ml_prediction_incident_id
ON public.ml_prediction (incident_id)
WHERE incident_id IS NOT NULL;

-- 7. Consultation des anomalies recentes

CREATE INDEX idx_ml_prediction_anomaly_date
ON public.ml_prediction (predicted_at DESC)
WHERE is_anomaly = true;

-- 8. Recherche des techniciens competents par service

CREATE INDEX idx_technician_skill_service_level
ON public.technician_skill (service_id, skill_level DESC);

-- 9. Consultation des incidents generes par le ML

CREATE INDEX idx_incident_ml_created_at
ON public.incident (created_at DESC)
WHERE source = 'ML';

COMMIT;
