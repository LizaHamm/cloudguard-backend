CREATE VIEW v_status_counts AS SELECT status, count(*) AS total FROM incident GROUP BY status;
CREATE VIEW v_priority_counts AS SELECT priority, count(*) AS total FROM incident GROUP BY priority;
CREATE VIEW v_service_counts AS
SELECT s.id, s.name, count(i.id) AS total FROM service s LEFT JOIN incident i ON s.id=i.service_id GROUP BY s.id,s.name;
CREATE VIEW v_resolution AS
SELECT count(*) AS total, count(*) FILTER (WHERE status='RESOLVED') AS resolved,
       round(avg(extract(epoch FROM (resolved_at-created_at))/3600)::numeric,2) AS mean_resolution_hours
FROM incident;
