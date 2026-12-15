-- UNIQUEMENT dans la base de test et comme propriétaire.
-- Les 20 000 incidents et l'index supprimé sont annulés par ROLLBACK.
BEGIN;
SELECT set_config('cloudguard.actor_id',(SELECT id::text FROM app_user WHERE email='admin@cloudguard.test'),true);
INSERT INTO incident(title,description,priority,service_id,created_by)
SELECT 'Benchmark '||g, 'Synthétique',
  CASE WHEN g%100=0 THEN 'CRITICAL' ELSE 'LOW' END,
  (SELECT min(id) FROM service),
  (SELECT id FROM app_user WHERE email='admin@cloudguard.test')
FROM generate_series(1,20000) g;
ANALYZE incident;
DROP INDEX ix_incident_status_priority, ix_incident_unresolved_critical;
EXPLAIN (ANALYZE, BUFFERS) SELECT id,title FROM incident WHERE status='OPEN' AND priority='CRITICAL';
CREATE INDEX ix_incident_status_priority ON incident(status,priority);
CREATE INDEX ix_incident_unresolved_critical ON incident(created_at DESC) WHERE priority='CRITICAL' AND status<>'RESOLVED';
EXPLAIN (ANALYZE, BUFFERS) SELECT id,title FROM incident WHERE status='OPEN' AND priority='CRITICAL';
ROLLBACK;
