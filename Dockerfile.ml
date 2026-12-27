
FROM python:3.13-slim AS base

LABEL org.opencontainers.image.source="https://github.com/LizaHamm/cloudguard-backend"

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=2 \
    OPENBLAS_NUM_THREADS=2 \
    MKL_NUM_THREADS=2

COPY requirements.lock requirements-ml.lock ./

RUN pip install --no-cache-dir \
    --only-binary=:all: \
    --require-hashes \
    -r requirements.lock \
    -r requirements-ml.lock \
    && pip check

COPY app ./app


FROM base AS training

ENV MPLBACKEND=Agg

COPY scripts ./scripts

RUN mkdir -p models data/ml \
    && python -m scripts.generate_ml_data \
    && python -m scripts.prepare_ml_data \
    && python -m scripts.build_ml_features \
    && python -m scripts.split_ml_data \
    && python -m scripts.train_anomaly_detector \
    && python -m scripts.optimize_anomaly_threshold \
    && python -m scripts.save_detection_policy \
    && python -m scripts.generate_ml_holdout \
    && python -m scripts.prepare_ml_holdout \
    && python -m scripts.evaluate_detection_policy \
    && python -m scripts.prepare_priority_data \
    && python -m scripts.train_priority_classifier \
    && python -m scripts.evaluate_priority_classifier \
    && python -m scripts.evaluate_combined_pipeline


FROM base AS runtime

RUN useradd --system --uid 10001 --create-home cloudguard \
    && mkdir -p /app/models /app/data \
    && chown -R cloudguard:cloudguard /app

COPY --from=training --chown=cloudguard:cloudguard /app/models/ /app/models/

ENV ML_MODEL_DIR=/app/models

USER cloudguard

ENTRYPOINT ["python", "-m", "app.ml.runner"]

CMD ["--help"]
