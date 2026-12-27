
"""Stable fault signatures for CloudGuard ML."""

import re
from urllib.parse import urlsplit

from app.ml.prediction_repository import (
    build_correlation_key,
)


HTTP_PATH = re.compile(
    r'"(?:GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)'
    r'\s+(\S+)\s+HTTP/',
    re.IGNORECASE,
)

UUID_PATTERN = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-"
    r"[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    re.IGNORECASE,
)


def normalize_path(path):

    if not path:
        return "unknown"

    path = urlsplit(path).path.lower()

    path = UUID_PATTERN.sub(":id", path)

    path = re.sub(
        r"(?<=/)\d+(?=/|$)",
        ":id",
        path,
    )

    return path or "/"


def fault_signature(log):

    source = log["source"].upper()
    message = str(log["message"]).lower()
    status = log.get("http_status")

    if source == "POSTGRESQL":

        if any(
            term in message
            for term in [
                "too many connections",
                "connection pool exhausted",
                "remaining connection slots",
            ]
        ):
            return "database_connection_saturation"

        if any(
            term in message
            for term in [
                "connection refused",
                "database unavailable",
                "could not connect",
                "database system is shutting down",
            ]
        ):
            return "database_unavailable"

        if "deadlock" in message:
            return "database_deadlock"

        if "timeout" in message:
            return "database_timeout"

        return None

    path = log.get("request_path")

    if not path:

        match = HTTP_PATH.search(message)

        if match:
            path = match.group(1)

    path = normalize_path(path)

    if status is not None:

        status = int(status)

        if status >= 400:
            return f"http_{status}:{path}"

    latency = log.get("response_time_ms")

    if latency is not None and latency >= 1500:
        return f"high_latency:{path}"

    return None


def correlation_for_log(log):

    signature = fault_signature(log)

    if signature is None:
        return None

    return build_correlation_key(
        int(log["service_id"]),
        log["source"],
        signature,
    )
