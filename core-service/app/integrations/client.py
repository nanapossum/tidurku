"""Klien HTTP untuk layanan eksternal Healthify dan Teduh.

Semua kegagalan jaringan maupun respons non-200 diubah menjadi objek fallback
dengan ``status: "unavailable"`` supaya endpoint TidurKu tidak pernah
mengembalikan HTTP 500 karena layanan pihak ketiga bermasalah.
"""

import logging
from typing import Any
from urllib.parse import quote

import httpx

from ..config import settings


logger = logging.getLogger(__name__)

EXTERNAL_TIMEOUT_SECONDS = 4.0
USER_AGENT = "TidurKu/1.0 (tugas-kuliah)"

RISK_FIELDS = (
    "risk_score",
    "risk_level",
    "humid_days",
    "rainy_days",
    "horizon_days",
)


class ExternalAPIClient:
    """Basis klien async dengan timeout pendek dan header API key."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=EXTERNAL_TIMEOUT_SECONDS)
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _headers(self) -> dict[str, str]:
        headers = {"User-Agent": USER_AGENT}
        if self._api_key:
            headers["X-API-Key"] = self._api_key
        return headers

    async def _request_json(
        self,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> tuple[int | None, Any | None]:
        """Kembalikan ``(status_code, payload)``; status ``None`` = gagal koneksi."""
        url = f"{self._base_url}{path}"
        try:
            response = await self._client.get(
                url,
                params=params,
                headers=self._headers(),
                timeout=EXTERNAL_TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as error:
            logger.warning("External request to %s failed: %s", url, error)
            return None, None

        if response.status_code != 200:
            logger.warning(
                "External request to %s returned HTTP %s",
                url,
                response.status_code,
            )
            return response.status_code, None

        try:
            payload = response.json()
        except ValueError:
            logger.warning("External request to %s returned invalid JSON", url)
            return response.status_code, None

        return response.status_code, payload


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _as_str(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _unavailable_risk() -> dict[str, Any]:
    return {"status": "unavailable", **{field: None for field in RISK_FIELDS}}


class HealthifyClient(ExternalAPIClient):
    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
    ) -> None:
        super().__init__(
            base_url=base_url if base_url is not None else settings.healthify_base_url,
            api_key=api_key if api_key is not None else settings.healthify_api_key,
            client=client,
        )

    async def get_location_risk(self, lat: float, lon: float) -> dict[str, Any]:
        _status, payload = await self._request_json(
            "/public/risk",
            {"lat": lat, "lon": lon},
        )
        if not isinstance(payload, dict):
            return _unavailable_risk()

        risk_score = _as_int(payload.get("risk_score"))
        risk_level = _as_str(payload.get("risk_level"))
        if risk_score is None or risk_level is None:
            return _unavailable_risk()

        return {
            "status": "ok",
            "risk_score": risk_score,
            "risk_level": risk_level,
            "humid_days": _as_int(payload.get("humid_days")),
            "rainy_days": _as_int(payload.get("rainy_days")),
            "horizon_days": _as_int(payload.get("horizon_days")),
        }

    async def _request_user_data(
        self, path: str, user_bearer_token: str, collection_key: str
    ) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        try:
            response = await self._client.get(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Authorization": f"Bearer {user_bearer_token}",
                },
                timeout=EXTERNAL_TIMEOUT_SECONDS,
            )
        except httpx.HTTPError as error:
            logger.warning("Healthify personal request to %s failed: %s", url, error)
            return {"status": "unavailable", collection_key: []}

        if response.status_code == 401:
            return {"status": "token_expired", collection_key: []}
        if response.status_code != 200:
            logger.warning(
                "Healthify personal request to %s returned HTTP %s",
                url,
                response.status_code,
            )
            return {"status": "unavailable", collection_key: []}
        try:
            payload = response.json()
        except ValueError:
            return {"status": "unavailable", collection_key: []}

        if isinstance(payload, list):
            return {"status": "ok", collection_key: payload}
        if not isinstance(payload, dict):
            return {"status": "unavailable", collection_key: []}
        result = dict(payload)
        result["status"] = "ok"
        if collection_key not in result:
            # Accept common collection wrappers while offering a stable list
            # field to the mobile client.
            candidates = [result.get(key) for key in ("items", "results", "scores", "data")]
            for candidate in candidates:
                if isinstance(candidate, list):
                    result[collection_key] = candidate
                    break
                if isinstance(candidate, dict):
                    nested = candidate.get(collection_key)
                    if isinstance(nested, list):
                        result[collection_key] = nested
                        break
            result.setdefault(collection_key, [])
        return result

    async def get_user_medicines(self, user_bearer_token: str) -> dict[str, Any]:
        return await self._request_user_data(
            "/medicines", user_bearer_token, "medicines"
        )

    async def get_user_readiness(self, user_bearer_token: str) -> dict[str, Any]:
        return await self._request_user_data(
            "/readiness", user_bearer_token, "readiness"
        )

    async def get_nearby_pharmacies(
        self,
        lat: float,
        lon: float,
        radius_m: int = 3000,
    ) -> dict[str, Any]:
        _status, payload = await self._request_json(
            "/public/pharmacies",
            {"lat": lat, "lon": lon, "radius_m": radius_m},
        )
        if isinstance(payload, dict):
            result = dict(payload)
            result["status"] = "ok"
            return result
        if isinstance(payload, list):
            return {"status": "ok", "pharmacies": payload}
        return {"status": "unavailable", "pharmacies": []}


class TeduhClient(ExternalAPIClient):
    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
    ) -> None:
        super().__init__(
            base_url=base_url if base_url is not None else settings.teduh_base_url,
            api_key=api_key if api_key is not None else settings.teduh_api_key,
            client=client,
        )

    async def get_user_wellbeing_summary(self, teduh_user_id: str) -> dict[str, Any]:
        status_code, payload = await self._request_json(
            f"/partner/users/{quote(teduh_user_id, safe='')}/wellbeing-summary",
        )
        if status_code == 403:
            return {"status": "consent_revoked"}
        if not isinstance(payload, dict):
            return {"status": "unavailable"}
        result = dict(payload)
        result["status"] = "ok"
        return result

    async def get_aggregate_wellbeing_index(self) -> dict[str, Any]:
        _status, payload = await self._request_json("/partner/wellbeing-index")
        if not isinstance(payload, dict):
            return {"status": "unavailable"}
        result = dict(payload)
        result["status"] = "ok"
        return result


async def get_location_risk(lat: float, lon: float) -> dict[str, Any]:
    client = HealthifyClient()
    try:
        return await client.get_location_risk(lat, lon)
    finally:
        await client.aclose()


async def get_nearby_pharmacies(
    lat: float,
    lon: float,
    radius_m: int = 3000,
) -> dict[str, Any]:
    client = HealthifyClient()
    try:
        return await client.get_nearby_pharmacies(lat, lon, radius_m)
    finally:
        await client.aclose()


async def get_user_wellbeing_summary(teduh_user_id: str) -> dict[str, Any]:
    client = TeduhClient()
    try:
        return await client.get_user_wellbeing_summary(teduh_user_id)
    finally:
        await client.aclose()


async def get_aggregate_wellbeing_index() -> dict[str, Any]:
    client = TeduhClient()
    try:
        return await client.get_aggregate_wellbeing_index()
    finally:
        await client.aclose()
