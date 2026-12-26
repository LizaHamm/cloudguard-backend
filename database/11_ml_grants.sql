
-- CloudGuard - Extension Machine Learning
-- Migration 11 : permissions du service ML.
-- Le role cloudguard_ml doit etre provisionne au prealable.

BEGIN;

-- 1. Acces au schema

GRANT USAGE ON SCHEMA public TO cloudguard_ml;

-- 2. Lecture des donnees necessaires au pipeline

GRANT SELECT ON public.service
TO cloudguard_ml;

GRANT SELECT (id, name, role)
ON public.app_user
TO cloudguard_ml;

GRANT SELECT ON public.incident
TO cloudguard_ml;

GRANT SELECT ON public.technician_skill
TO cloudguard_ml;

-- 3. Collecte et consultation des logs

GRANT SELECT, INSERT ON public.system_log
TO cloudguard_ml;

GRANT USAGE ON SEQUENCE public.system_log_id_seq
TO cloudguard_ml;

-- 4. Enregistrement des predictions

GRANT SELECT, INSERT ON public.ml_prediction
TO cloudguard_ml;

GRANT UPDATE (incident_id, recommended_technician_id)
ON public.ml_prediction
TO cloudguard_ml;

GRANT USAGE ON SEQUENCE public.ml_prediction_id_seq
TO cloudguard_ml;

-- 5. Creation et affectation des incidents
-- Les operations d'ecriture seront realisees
-- via une fonction SQL securisee dediee au ML.

-- 6. Consultation des statistiques

GRANT SELECT ON
    public.v_technician_stats,
    public.v_technician_service_stats
TO cloudguard_ml;

GRANT SELECT ON
    public.v_technician_stats,
    public.v_technician_service_stats
TO cloudguard_app;

COMMIT;
