SELECT * FROM v_status_counts;
SELECT * FROM v_priority_counts;
SELECT * FROM v_service_counts;
SELECT *, round(100.0*resolved/nullif(total,0),2) AS resolution_rate FROM v_resolution;
SELECT id,title,service_id,created_at FROM incident WHERE priority='CRITICAL' AND status<>'RESOLVED' ORDER BY created_at DESC;
EXPLAIN (ANALYZE, BUFFERS) SELECT id,title FROM incident WHERE status='OPEN' AND priority='CRITICAL';
