
BEGIN;

CREATE OR REPLACE VIEW public.v_ml_predictions_api AS
SELECT
    p.id,
    p.log_id,
    p.incident_id,
    p.model_name,
    p.model_version,
    p.is_anomaly,
    p.anomaly_score,
    p.predicted_priority,
    p.confidence,
    p.recommended_technician_id,
    u.name AS recommended_technician_name,
    p.predicted_at,
    p.window_start,
    p.window_end,
    l.source AS log_source,
    l.severity,
    l.service_id,
    s.name AS service_name,
    l.is_synthetic
FROM public.ml_prediction p
JOIN public.system_log l ON l.id = p.log_id
LEFT JOIN public.service s ON s.id = l.service_id
LEFT JOIN public.app_user u
    ON u.id = p.recommended_technician_id;

REVOKE ALL ON public.v_ml_predictions_api
FROM PUBLIC;

GRANT SELECT ON public.v_ml_predictions_api
TO cloudguard_app;

COMMIT;
