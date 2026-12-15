import os

import httpx

SA_DIR = "/var/run/secrets/kubernetes.io/serviceaccount"


class K8s:
    """Tiny in-cluster Kubernetes API client (no extra dependencies)."""

    def __init__(self) -> None:
        host = os.getenv("KUBERNETES_SERVICE_HOST", "kubernetes.default.svc")
        port = os.getenv("KUBERNETES_SERVICE_PORT", "443")
        self.base = f"https://{host}:{port}"

    def _client(self) -> httpx.AsyncClient:
        with open(f"{SA_DIR}/token") as f:
            token = f.read().strip()
        return httpx.AsyncClient(
            base_url=self.base,
            verify=f"{SA_DIR}/ca.crt",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )

    async def get_json(self, path: str, params: dict | None = None) -> dict:
        async with self._client() as c:
            r = await c.get(path, params=params)
            r.raise_for_status()
            return r.json()

    async def get_text(self, path: str, params: dict | None = None) -> str:
        async with self._client() as c:
            r = await c.get(path, params=params)
            r.raise_for_status()
            return r.text

    async def post_json(self, path: str, body: dict) -> dict:
        async with self._client() as c:
            r = await c.post(path, json=body)
            r.raise_for_status()
            return r.json()
