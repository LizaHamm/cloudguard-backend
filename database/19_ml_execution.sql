
BEGIN;

CREATE TABLE public.ml_execution (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    pipeline_version VARCHAR(100) NOT NULL,

    window_start TIMESTAMPTZ NOT NULL,
    window_end TIMESTAMPTZ NOT NULL,

    is_synthetic BOOLEAN NOT NULL DEFAULT FALSE,

    status VARCHAR(20) NOT NULL DEFAULT 'RUNNING',

    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,

    attempt_count INTEGER NOT NULL DEFAULT 1,

    received_logs INTEGER NOT NULL DEFAULT 0,
    rejected_logs INTEGER NOT NULL DEFAULT 0,
    inserted_logs INTEGER NOT NULL DEFAULT 0,
    duplicate_logs INTEGER NOT NULL DEFAULT 0,

    analyzed_windows INTEGER NOT NULL DEFAULT 0,
    normal_windows INTEGER NOT NULL DEFAULT 0,
    suspect_windows INTEGER NOT NULL DEFAULT 0,
    anomaly_windows INTEGER NOT NULL DEFAULT 0,

    inserted_predictions INTEGER NOT NULL DEFAULT 0,
    duplicate_predictions INTEGER NOT NULL DEFAULT 0,

    manual_reviews INTEGER NOT NULL DEFAULT 0,
    ticket_candidates INTEGER NOT NULL DEFAULT 0,
    blocked_tickets INTEGER NOT NULL DEFAULT 0,
    linked_incidents INTEGER NOT NULL DEFAULT 0,

    error_message VARCHAR(2000),

    CONSTRAINT ml_execution_status_check
        CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED')),

    CONSTRAINT ml_execution_window_check
        CHECK (
            window_end = window_start + INTERVAL '5 minutes'
            AND MOD(EXTRACT(EPOCH FROM window_start), 300) = 0
        ),

    CONSTRAINT ml_execution_attempt_check
        CHECK (attempt_count >= 1),

    CONSTRAINT ml_execution_finished_check
        CHECK (
            (status = 'RUNNING' AND finished_at IS NULL)
            OR
            (
                status IN ('SUCCESS', 'FAILED')
                AND finished_at IS NOT NULL
                AND finished_at >= started_at
            )
        ),

    CONSTRAINT ml_execution_error_check
        CHECK (
            (status = 'FAILED' AND error_message IS NOT NULL)
            OR
            (status <> 'FAILED' AND error_message IS NULL)
        ),

    CONSTRAINT ml_execution_counters_check
        CHECK (
            received_logs >= 0
            AND rejected_logs >= 0
            AND inserted_logs >= 0
            AND duplicate_logs >= 0
            AND analyzed_windows >= 0
            AND normal_windows >= 0
            AND suspect_windows >= 0
            AND anomaly_windows >= 0
            AND inserted_predictions >= 0
            AND duplicate_predictions >= 0
            AND manual_reviews >= 0
            AND ticket_candidates >= 0
            AND blocked_tickets >= 0
            AND linked_incidents >= 0
        ),

    CONSTRAINT ml_execution_unique_window
        UNIQUE (
            pipeline_version,
            window_start,
            window_end,
            is_synthetic
        )
);

CREATE INDEX idx_ml_execution_status_started
    ON public.ml_execution (status, started_at DESC);

CREATE INDEX idx_ml_execution_window
    ON public.ml_execution (window_start DESC);

REVOKE ALL ON public.ml_execution FROM PUBLIC;

GRANT SELECT, INSERT, UPDATE
    ON public.ml_execution
    TO cloudguard_ml;

GRANT USAGE
    ON SEQUENCE public.ml_execution_id_seq
    TO cloudguard_ml;

GRANT SELECT
    ON public.ml_execution
    TO cloudguard_app;


CREATE VIEW public.v_ml_execution_stats AS
SELECT
    is_synthetic,

    COUNT(*) AS total_executions,

    COUNT(*) FILTER (
        WHERE status = 'SUCCESS'
    ) AS successful_executions,

    COUNT(*) FILTER (
        WHERE status = 'FAILED'
    ) AS failed_executions,

    COUNT(*) FILTER (
        WHERE status = 'RUNNING'
    ) AS running_executions,

    COALESCE(SUM(received_logs) FILTER (
        WHERE status = 'SUCCESS'
    ), 0) AS total_received_logs,

    COALESCE(SUM(analyzed_windows) FILTER (
        WHERE status = 'SUCCESS'
    ), 0) AS total_analyzed_windows,

    COALESCE(SUM(anomaly_windows) FILTER (
        WHERE status = 'SUCCESS'
    ), 0) AS total_anomaly_windows,

    COALESCE(SUM(linked_incidents) FILTER (
        WHERE status = 'SUCCESS'
    ), 0) AS total_linked_incidents,

    ROUND(
        AVG(
            EXTRACT(EPOCH FROM (finished_at - started_at))
        ) FILTER (WHERE status = 'SUCCESS'),
        2
    ) AS average_duration_seconds,

    MAX(finished_at) FILTER (
        WHERE status = 'SUCCESS'
    ) AS last_successful_execution

FROM public.ml_execution
GROUP BY is_synthetic;

REVOKE ALL ON public.v_ml_execution_stats FROM PUBLIC;

GRANT SELECT ON public.v_ml_execution_stats
    TO cloudguard_ml, cloudguard_app;

COMMIT;
