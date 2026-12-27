"""Parsing et normalisation des logs CloudGuard."""

import hashlib
import re
from datetime import datetime, timezone


HTTP_PATTERN = re.compile(
    r'"(?P<method>GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS) '
    r'(?P<path>\S+) HTTP/[\d.]+"\s+(?P<status>\d{3})'
)

SEVERITY_PATTERN = re.compile(
    r"\b(DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL|"
    r"FATAL|PANIC|LOG|NOTICE)\s*:"
)

LATENCY_PATTERN = re.compile(
    r"\b(?:response_time_ms|duration_ms|latency_ms)"
    r"\s*[=:]\s*(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)

VALID_SOURCES = {"BACKEND", "NGINX", "POSTGRESQL"}


def normalize_timestamp(value):
    """Convertit un timestamp ISO en UTC."""

    value = re.sub(
        r"(\.\d{6})\d+",
        r"\1",
        value,
    )

    timestamp = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if timestamp.tzinfo is None:
        raise ValueError("Timestamp sans fuseau horaire")

    return timestamp.astimezone(timezone.utc)


def extract_severity(message, http_status=None):
    """Determine la severite technique du log."""

    match = SEVERITY_PATTERN.search(message)

    severity = match.group(1) if match else "UNKNOWN"

    mapping = {
        "WARN": "WARNING",
        "FATAL": "CRITICAL",
        "PANIC": "CRITICAL",
        "LOG": "INFO",
        "NOTICE": "INFO",
    }

    severity = mapping.get(severity, severity)

    if severity == "CRITICAL":
        return severity

    if http_status is not None:
        if http_status >= 500:
            return "ERROR"

        if severity == "ERROR":
            return severity

        if http_status >= 400:
            return "WARNING"

        if severity == "UNKNOWN":
            return "INFO"

    return severity


def parse_log(
    raw_log,
    source,
    service_id=None,
    is_synthetic=False,
):
    """Transforme un log brut en enregistrement structure."""

    source = source.strip().upper()

    if source not in VALID_SOURCES:
        raise ValueError(f"Source inconnue : {source}")

    raw_log = raw_log.strip()

    if not raw_log:
        raise ValueError("Log vide")

    # Split once: linear scan, no ambiguous regex backtracking.
    parts = raw_log.split(maxsplit=1)
    if len(parts) != 2 or len(parts[0]) < 11 or parts[0][10] != "T":
        raise ValueError("Timestamp ISO absent ou invalide")

    logged_at = normalize_timestamp(parts[0])
    message = parts[1].strip()

    if not message:
        raise ValueError("Message vide")
    if "\n" in message:
        raise ValueError("Message multiligne invalide")

    http_match = HTTP_PATTERN.search(message)

    http_status = None
    http_method = None
    request_path = None

    if http_match:
        http_status = int(http_match.group("status"))
        http_method = http_match.group("method")
        request_path = http_match.group("path").split("?")[0]

        if not 100 <= http_status <= 599:
            raise ValueError("Code HTTP invalide")

    latency_match = LATENCY_PATTERN.search(message)

    response_time_ms = (
        float(latency_match.group(1))
        if latency_match
        else None
    )

    severity = extract_severity(
        message,
        http_status,
    )

    is_healthcheck = (
        request_path == "/health"
        or "kube-probe/" in message.lower()
    )

    fingerprint = hashlib.sha256(
        f"{source}|{raw_log}".encode("utf-8")
    ).hexdigest()

    return {
        "source": source,
        "logged_at": logged_at,
        "severity": severity,
        "message": message,
        "service_id": service_id,
        "http_status": http_status,
        "response_time_ms": response_time_ms,
        "fingerprint": fingerprint,
        "is_synthetic": is_synthetic,
        "http_method": http_method,
        "request_path": request_path,
        "is_healthcheck": is_healthcheck,
    }
