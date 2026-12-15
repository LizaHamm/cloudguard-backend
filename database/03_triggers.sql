-- Un seul UPDATE côté API ; les événements et dates sont atomiques.
CREATE FUNCTION public.incident_rules() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
  IF NEW.assigned_to IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM public.app_user WHERE id=NEW.assigned_to AND role='TECHNICIAN'
  ) THEN RAISE EXCEPTION 'Affectation réservée à un technicien' USING ERRCODE='23514'; END IF;
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'OPEN' OR NEW.assigned_to IS NOT NULL THEN
      RAISE EXCEPTION 'Incident initial OPEN, non affecté' USING ERRCODE='23514';
    END IF;
    NEW.resolved_at := NULL;
  ELSE
    IF NEW.status IS DISTINCT FROM OLD.status AND NOT (
      (OLD.status='OPEN' AND NEW.status='IN_PROGRESS') OR
      (OLD.status='IN_PROGRESS' AND NEW.status='RESOLVED')
    ) THEN RAISE EXCEPTION 'Transition de statut invalide' USING ERRCODE='23514'; END IF;
    NEW.updated_at := clock_timestamp();
    IF NEW.status = 'RESOLVED' AND OLD.status <> 'RESOLVED' THEN
      NEW.resolved_at := clock_timestamp();
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER trg_incident_rules BEFORE INSERT OR UPDATE ON public.incident
FOR EACH ROW EXECUTE FUNCTION public.incident_rules();

-- SECURITY DEFINER : le propriétaire peut écrire l'historique, pas le rôle API.
CREATE FUNCTION public.log_incident() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE actor bigint;
BEGIN
  actor := NULLIF(current_setting('cloudguard.actor_id', true), '')::bigint;
  IF TG_OP='INSERT' THEN
    IF actor IS DISTINCT FROM NEW.created_by THEN RAISE EXCEPTION 'Auteur invalide' USING ERRCODE='23514'; END IF;
    INSERT INTO public.incident_history(incident_id, changed_by, action, before_value, after_value)
    VALUES(NEW.id, actor, 'CREATED', NULL, NEW.status);
  ELSE
    IF NEW.status IS DISTINCT FROM OLD.status THEN
      INSERT INTO public.incident_history(incident_id, changed_by, action, before_value, after_value)
      VALUES(NEW.id, actor, 'STATUS_CHANGED', OLD.status, NEW.status);
    END IF;
    IF NEW.priority IS DISTINCT FROM OLD.priority THEN
      INSERT INTO public.incident_history(incident_id, changed_by, action, before_value, after_value)
      VALUES(NEW.id, actor, 'PRIORITY_CHANGED', OLD.priority, NEW.priority);
    END IF;
    IF NEW.assigned_to IS DISTINCT FROM OLD.assigned_to THEN
      INSERT INTO public.incident_history(incident_id, changed_by, action, before_value, after_value)
      VALUES(NEW.id, actor, 'ASSIGNMENT_CHANGED', OLD.assigned_to::text, NEW.assigned_to::text);
    END IF;
  END IF;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.log_incident() FROM PUBLIC;
CREATE TRIGGER trg_log_incident AFTER INSERT OR UPDATE ON public.incident
FOR EACH ROW EXECUTE FUNCTION public.log_incident();
