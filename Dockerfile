
FROM python:3.13-slim

LABEL org.opencontainers.image.source="https://github.com/LizaHamm/cloudguard-backend"

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.lock .

RUN pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.lock

RUN useradd --system --uid 10001 --create-home cloudguard

COPY app ./app

USER cloudguard

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
