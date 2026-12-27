
-- CloudGuard - Extension Machine Learning
-- Migration 10 : statistiques des techniciens.

BEGIN;

-- 1. Statistiques globales par technicien

CREATE VIEW public.v_technician_stats AS
SELECT
    u.id AS technician_id,
    u.name AS technician_name,

    COUNT(i.id) AS total_tickets,

    COUNT(i.id) FILTER (
        WHERE i.status = 'OPEN'
    ) AS open_tickets,

    COUNT(i.id) FILTER (
        WHERE i.status = 'IN_PROGRESS'
    ) AS in_progress_tickets,

    COUNT(i.id) FILTER (
        WHERE i.status = 'RESOLVED'
    ) AS resolved_tickets,

    COUNT(i.id) FILTER (
        WHERE i.status IN ('OPEN', 'IN_PROGRESS')
    ) AS active_tickets,

    COUNT(i.id) FILTER (
        WHERE i.priority = 'CRITICAL'
          AND i.status <> 'RESOLVED'
    ) AS critical_active_tickets,

    ROUND(
        100.0 * COUNT(i.id) FILTER (
            WHERE i.status = 'RESOLVED'
        ) / NULLIF(COUNT(i.id), 0),
        2
    ) AS resolution_rate,

    ROUND(
        AVG(
            EXTRACT(EPOCH FROM (
                i.resolved_at - i.created_at
            )) / 3600.0
        ) FILTER (
            WHERE i.status = 'RESOLVED'
        ),
        2
    ) AS avg_resolution_hours

FROM public.app_user u

LEFT JOIN public.incident i
    ON i.assigned_to = u.id

WHERE u.role = 'TECHNICIAN'

GROUP BY u.id, u.name;


-- 2. Statistiques par technicien et par service

CREATE VIEW public.v_technician_service_stats AS
SELECT
    u.id AS technician_id,
    u.name AS technician_name,

    s.id AS service_id,
    s.name AS service_name,

    ts.skill_level,

    COUNT(i.id) AS total_tickets,

    COUNT(i.id) FILTER (
        WHERE i.status = 'RESOLVED'
    ) AS resolved_tickets,

    COUNT(i.id) FILTER (
        WHERE i.status IN ('OPEN', 'IN_PROGRESS')
    ) AS active_tickets,

    ROUND(
        100.0 * COUNT(i.id) FILTER (
            WHERE i.status = 'RESOLVED'
        ) / NULLIF(COUNT(i.id), 0),
        2
    ) AS resolution_rate,

    ROUND(
        AVG(
            EXTRACT(EPOCH FROM (
                i.resolved_at - i.created_at
            )) / 3600.0
        ) FILTER (
            WHERE i.status = 'RESOLVED'
        ),
        2
    ) AS avg_resolution_hours

FROM public.app_user u

CROSS JOIN public.service s

LEFT JOIN public.technician_skill ts
    ON ts.technician_id = u.id
    AND ts.service_id = s.id

LEFT JOIN public.incident i
    ON i.assigned_to = u.id
    AND i.service_id = s.id

WHERE u.role = 'TECHNICIAN'

GROUP BY
    u.id,
    u.name,
    s.id,
    s.name,
    ts.skill_level;

COMMIT;
