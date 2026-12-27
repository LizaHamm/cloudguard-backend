
import json
import re
import ssl
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


TOKEN_PATH = Path(
    "/var/run/secrets/kubernetes.io/serviceaccount/token"
)

CA_PATH = Path(
    "/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"
)

VALID_SOURCES = {"BACKEND", "NGINX", "POSTGRESQL"}


def parse_timestamp(line):
    timestamp = line.split(" ", 1)[0]

    # Normalize Kubernetes nanoseconds to Python microseconds.
    timestamp = re.sub(
        r"\.(\d{6})\d+",
        lambda match: "." + match.group(1),
        timestamp,
    )

    value = datetime.fromisoformat(
        timestamp.replace("Z", "+00:00")
    )

    if value.tzinfo is None:
        raise ValueError("Missing timezone")

    return value.astimezone(timezone.utc)


class KubernetesCollector:

    def __init__(
        self,
        namespace,
        api_url="https://kubernetes.default.svc",
        token_path=TOKEN_PATH,
        ca_path=CA_PATH,
    ):
        self.namespace = namespace
        self.api_url = api_url.rstrip("/")
        self.token_path = Path(token_path)

        self.ssl_context = ssl.create_default_context(
            cafile=str(ca_path)
        )

    def request(self, path, params=None):
        url = f"{self.api_url}{path}"

        if params:
            url += "?" + urlencode(params)

        token = self.token_path.read_text(
            encoding="utf-8"
        ).strip()

        request = Request(
            url,
            headers={
                "Authorization": f"Bearer {token}"
            },
        )

        with urlopen(
            request,
            context=self.ssl_context,
            timeout=30,
        ) as response:
            return response.read().decode(
                "utf-8", errors="replace"
            )

    def list_pods(self, selector):
        namespace = quote(self.namespace, safe="")
        path = f"/api/v1/namespaces/{namespace}/pods"

        pods = []
        continuation = None

        while True:
            params = {
                "labelSelector": selector,
                "limit": 200,
            }

            if continuation:
                params["continue"] = continuation

            payload = json.loads(
                self.request(path, params)
            )

            pods.extend(
                item["metadata"]["name"]
                for item in payload.get("items", [])
                if item.get("status", {}).get("phase")
                == "Running"
            )

            continuation = payload.get(
                "metadata", {}
            ).get("continue")

            if not continuation:
                return sorted(set(pods))

    def read_logs(self, pod, container, start):
        namespace = quote(self.namespace, safe="")
        pod = quote(pod, safe="")

        path = (
            f"/api/v1/namespaces/{namespace}"
            f"/pods/{pod}/log"
        )

        return self.request(
            path,
            {
                "container": container,
                "timestamps": "true",
                "sinceTime": start.astimezone(
                    timezone.utc
                ).isoformat().replace("+00:00", "Z"),
            },
        ).splitlines()

    def collect(self, targets, start, end):
        if start.tzinfo is None or end.tzinfo is None:
            raise ValueError("Timezone required")

        if start >= end:
            raise ValueError("Invalid collection window")

        records = []
        rejected = 0

        for target in targets:
            source = target["source"]
            service_id = target["service_id"]
            selector = target["selector"]
            container = target["container"]

            if source not in VALID_SOURCES:
                raise ValueError("Invalid log source")

            if (
                type(service_id) is not int
                or service_id <= 0
            ):
                raise ValueError("Invalid service ID")

            if not selector.strip() or not container.strip():
                raise ValueError(
                    "Missing target configuration"
                )

            pods = self.list_pods(selector)

            if not pods:
                raise RuntimeError(
                    f"No running pods for {selector}"
                )

            for pod in pods:
                lines = self.read_logs(
                    pod, container, start
                )

                for line in lines:
                    try:
                        timestamp = parse_timestamp(line)
                    except (ValueError, IndexError):
                        rejected += 1
                        continue

                    if start <= timestamp < end:
                        records.append({
                            "raw_log": line,
                            "source": source,
                            "service_id": service_id,
                            "is_synthetic": False,
                        })

        return {
            "records": records,
            "rejected_logs": rejected,
        }
