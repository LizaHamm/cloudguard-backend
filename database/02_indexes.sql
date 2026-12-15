-- UNIQUE(email) fournit déjà un index ; ne pas le dupliquer.
CREATE INDEX ix_incident_status_priority ON incident(status, priority);
CREATE INDEX ix_incident_service ON incident(service_id);
CREATE INDEX ix_incident_assignee ON incident(assigned_to);
CREATE INDEX ix_incident_creator ON incident(created_by);
CREATE INDEX ix_incident_created ON incident(created_at DESC, id DESC);
CREATE INDEX ix_history_incident_time ON incident_history(incident_id, created_at, id);
CREATE INDEX ix_incident_unresolved_critical ON incident(created_at DESC) WHERE priority='CRITICAL' AND status<>'RESOLVED';
