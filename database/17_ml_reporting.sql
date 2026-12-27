
BEGIN;

CREATE OR REPLACE VIEW public.v_ml_detection_stats AS
SELECT
    COUNT(*) AS total_predictions,
    COUNT(*) FILTER (
        WHERE is_anomaly
    ) AS anomaly_predictions,
    COUNT(*) FILTER (
        WHERE NOT is_anomaly
    ) AS normal_predictions,
    COUNT(*) FILTER (
        WHERE incident_id IS NOT NULL
    ) AS linked_predictions,
    COUNT(DISTINCT incident_id) AS generated_incidents,
    COUNT(*) FILTER (
        WHERE is_anomaly
        AND incident_id IS NULL
    ) AS unlinked_anomalies,
    ROUND(
        AVG(confidence)::numeric,
        4
    ) AS average_confidence
FROM public.ml_prediction;


CREATE OR REPLACE VIEW public.v_ml_incident_stats AS
SELECT
    COUNT(*) AS total_ml_incidents,
    COUNT(*) FILTER (
        WHERE status = 'OPEN'
    ) AS open_incidents,
    COUNT(*) FILTER (
        WHERE status = 'IN_PROGRESS'
    ) AS in_progress_incidents,
    COUNT(*) FILTER (
        WHERE status = 'RESOLVED'
    ) AS resolved_incidents,
    COUNT(*) FILTER (
        WHERE assigned_to IS NOT NULL
    ) AS assigned_incidents,
    COUNT(*) FILTER (
        WHERE assigned_to IS NULL
    ) AS unassigned_incidents,
    COUNT(*) FILTER (
        WHERE priority = 'CRITICAL'
    ) AS critical_incidents
FROM public.incident
WHERE source = 'ML';


CREATE OR REPLACE VIEW public.v_ml_priority_stats AS
SELECT
    predicted_priority AS priority,
    COUNT(*) AS prediction_count,
    COUNT(DISTINCT incident_id) AS incident_count,
    ROUND(
        AVG(confidence)::numeric,
        4
    ) AS average_confidence
FROM public.ml_prediction
WHERE is_anomaly
AND predicted_priority IS NOT NULL
GROUP BY predicted_priority;


CREATE OR REPLACE VIEW public.v_ml_log_stats AS
SELECT
    source,
    severity,
    is_synthetic,
    COUNT(*) AS log_count
FROM public.system_log
GROUP BY
    source,
    severity,
    is_synthetic;


REVOKE ALL ON
    public.v_ml_detection_stats,
    public.v_ml_incident_stats,
    public.v_ml_priority_stats,
    public.v_ml_log_stats
FROM PUBLIC;


GRANT SELECT ON
    public.v_ml_detection_stats,
    public.v_ml_incident_stats,
    public.v_ml_priority_stats,
    public.v_ml_log_stats
TO cloudguard_app, cloudguard_ml;

COMMIT;
