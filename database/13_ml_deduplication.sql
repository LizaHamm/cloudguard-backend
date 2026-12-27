-- Migration 13 : Deduplication des predictions ML
-- PostgreSQL 15+ (environnement actuel : PostgreSQL 17)
--
-- Une meme analyse ne doit pas produire plusieurs
-- predictions pour un log, un modele et une fenetre identiques.

BEGIN;

ALTER TABLE public.ml_prediction
ADD CONSTRAINT ml_prediction_analysis_unique
UNIQUE NULLS NOT DISTINCT (
    log_id,
    model_name,
    model_version,
    window_start,
    window_end
);

COMMIT;