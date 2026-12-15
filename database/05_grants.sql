-- cloudguard_app doit être créé auparavant et ne doit pas être le propriétaire.
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO cloudguard_app;
GRANT SELECT ON app_user,service,incident,incident_history,v_status_counts,v_priority_counts,v_service_counts,v_resolution TO cloudguard_app;
GRANT INSERT (title,description,priority,service_id,created_by), UPDATE (status,priority,assigned_to) ON incident TO cloudguard_app;
GRANT USAGE ON SEQUENCE incident_id_seq TO cloudguard_app;
