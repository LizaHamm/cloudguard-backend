-- Migration 14 : Correlation des incidents ML
-- Un seul incident ML actif par service et type de panne.

BEGIN;

-- 1. Ajouter la cle de correlation aux incidents.

ALTER TABLE public.incident
ADD COLUMN correlation_key varchar(64);

-- 2. Ajouter la cle de correlation aux predictions.

ALTER TABLE public.ml_prediction
ADD COLUMN correlation_key varchar(64);

-- 3. Verifier le format des cles SHA-256.

ALTER TABLE public.incident
ADD CONSTRAINT incident_correlation_key_check
CHECK (
    correlation_key IS NULL
    OR (
        source = 'ML'
        AND correlation_key ~ '^[0-9a-f]{64}$'
    )
);

ALTER TABLE public.ml_prediction
ADD CONSTRAINT ml_prediction_correlation_key_check
CHECK (
    correlation_key IS NULL
    OR correlation_key ~ '^[0-9a-f]{64}$'
);

-- 4. Empecher plusieurs incidents ML actifs
-- pour un meme service et une meme cle.

CREATE UNIQUE INDEX ux_incident_ml_active_correlation
ON public.incident (service_id, correlation_key)
WHERE source = 'ML'
  AND status IN ('OPEN', 'IN_PROGRESS')
  AND correlation_key IS NOT NULL;

-- 5. Faciliter la recherche des predictions correlees.

CREATE INDEX idx_ml_prediction_correlation
ON public.ml_prediction (correlation_key)
WHERE correlation_key IS NOT NULL;

-- 6. Autoriser le ML a renseigner la cle
-- uniquement lors de l'insertion d'une prediction.

GRANT INSERT (correlation_key)
ON public.ml_prediction
TO cloudguard_ml;

COMMIT;