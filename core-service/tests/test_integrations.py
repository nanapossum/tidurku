from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine, inspect, text

from app import models_registry  # noqa: F401  (pastikan tabel model terdaftar)
from app.database import configure_sqlite_engine, init_db
from app.integrations.client import EXTERNAL_TIMEOUT_SECONDS, HealthifyClient, TeduhClient
from app.integrations.deps import get_healthify_client, get_teduh_client
from app.main import app


HEALTHIFY_BASE = "https://healthify.test/api"
TEDUH_BASE = "https://teduh.test/api"
HEALTHIFY_KEY = "healthify-test-key"
TEDUH_KEY = "teduh-test-key"


def register_user(client, email, city=None):
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Integration User",
            "email": email,
            "password": "integration-test-password",
            "age": 30,
            "city": city,
        },
    )
    assert response.status_code == 201
    body = response.json()
    return body["user"], {"Authorization": f"Bearer {body['accessToken']}"}


def override_healthify(client: httpx.AsyncClient):
    healthify = HealthifyClient(
        client,
        base_url=HEALTHIFY_BASE,
        api_key=HEALTHIFY_KEY,
    )
    app.dependency_overrides[get_healthify_client] = lambda: healthify
    return healthify


def override_teduh(client: httpx.AsyncClient):
    teduh = TeduhClient(client, base_url=TEDUH_BASE, api_key=TEDUH_KEY)
    app.dependency_overrides[get_teduh_client] = lambda: teduh
    return teduh


@pytest.fixture(autouse=True)
def clear_overrides():
    yield
    app.dependency_overrides.pop(get_healthify_client, None)
    app.dependency_overrides.pop(get_teduh_client, None)


def test_environment_includes_weather_risk_when_coordinates_are_set(client):
    _, headers = register_user(client, "weather-risk@example.com")
    located = client.patch(
        "/api/me",
        json={"lat": -6.8915, "lon": 107.6107},
        headers=headers,
    )
    assert located.status_code == 200

    requests = []

    def handler(request):
        requests.append(request)
        assert request.url.path == "/api/public/risk"
        assert request.url.params["lat"] == "-6.8915"
        assert request.url.params["lon"] == "107.6107"
        assert request.headers["x-api-key"] == HEALTHIFY_KEY
        return httpx.Response(
            200,
            json={
                "lat": -6.8915,
                "lon": 107.6107,
                "risk_score": 77,
                "risk_level": "tinggi",
                "humid_days": 7,
                "rainy_days": 3,
                "horizon_days": 7,
            },
        )

    transport = httpx.MockTransport(handler)
    async_client = httpx.AsyncClient(transport=transport)
    override_healthify(async_client)

    response = client.get("/api/insights/environment", headers=headers)
    assert response.status_code == 200
    assert response.json()["weatherRisk"] == {
        "status": "ok",
        "riskScore": 77,
        "riskLevel": "tinggi",
        "humidDays": 7,
        "rainyDays": 3,
        "horizonDays": 7,
    }
    assert len(requests) == 1


def test_environment_reports_not_configured_without_coordinates(client):
    _, headers = register_user(client, "weather-missing@example.com")

    def unexpected(_request):
        raise AssertionError("Healthify tidak boleh dipanggil tanpa koordinat")

    async_client = httpx.AsyncClient(transport=httpx.MockTransport(unexpected))
    override_healthify(async_client)

    response = client.get("/api/insights/environment", headers=headers)
    assert response.status_code == 200
    assert response.json()["weatherRisk"] == {
        "status": "not_configured",
        "riskScore": None,
        "riskLevel": None,
        "humidDays": None,
        "rainyDays": None,
        "horizonDays": None,
    }


@pytest.mark.parametrize(
    "failure",
    [
        lambda request: (_ for _ in ()).throw(
            httpx.ConnectTimeout("timeout", request=request)
        ),
        lambda _request: httpx.Response(530),
        lambda _request: httpx.Response(503),
        lambda _request: httpx.Response(200, json={"unexpected": True}),
    ],
)
def test_environment_degrades_when_healthify_fails(client, failure):
    _, headers = register_user(client, "weather-down@example.com")
    client.patch(
        "/api/me",
        json={"lat": -6.2, "lon": 106.8},
        headers=headers,
    )
    async_client = httpx.AsyncClient(transport=httpx.MockTransport(failure))
    override_healthify(async_client)

    response = client.get("/api/insights/environment", headers=headers)
    assert response.status_code == 200
    assert response.json()["weatherRisk"]["status"] == "unavailable"
    assert response.json()["weatherRisk"]["riskScore"] is None


def test_healthify_nearby_pharmacies_uses_radius_and_falls_back():
    requests = []

    def handler(request):
        requests.append(request)
        assert request.url.path == "/api/public/pharmacies"
        assert request.url.params["radius_m"] == "3000"
        return httpx.Response(200, json={"pharmacies": [{"name": "Apotek Sehat"}]})

    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client = HealthifyClient(async_client, base_url=HEALTHIFY_BASE, api_key=HEALTHIFY_KEY)

    import asyncio

    result = asyncio.run(client.get_nearby_pharmacies(-6.2, 106.8))
    assert result["status"] == "ok"
    assert result["pharmacies"][0]["name"] == "Apotek Sehat"
    assert len(requests) == 1

    failing = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _request: httpx.Response(530))
    )
    failing_client = HealthifyClient(
        failing, base_url=HEALTHIFY_BASE, api_key=HEALTHIFY_KEY
    )
    fallback = asyncio.run(failing_client.get_nearby_pharmacies(-6.2, 106.8))
    assert fallback == {"status": "unavailable", "pharmacies": []}


def test_client_uses_four_second_timeout_constant():
    assert EXTERNAL_TIMEOUT_SECONDS == 4.0


def test_healthify_personal_calls_use_delegated_bearer_and_degrade():
    requests = []

    def handler(request):
        requests.append(request)
        assert request.headers["authorization"] == "Bearer user-healthify-jwt"
        assert "x-api-key" not in request.headers
        if request.url.path.endswith("/medicines"):
            return httpx.Response(200, json={"medicines": [{"name": "Cetirizine"}]})
        return httpx.Response(200, json={"readiness": [{"score": 72}]})

    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    healthify = HealthifyClient(async_client, base_url=HEALTHIFY_BASE, api_key=HEALTHIFY_KEY)

    import asyncio

    async def load_personal_data():
        return await asyncio.gather(
            healthify.get_user_medicines("user-healthify-jwt"),
            healthify.get_user_readiness("user-healthify-jwt"),
        )

    medicines, readiness = asyncio.run(load_personal_data())
    assert medicines["status"] == "ok"
    assert medicines["medicines"][0]["name"] == "Cetirizine"
    assert readiness["readiness"][0]["score"] == 72
    assert len(requests) == 2

    expired_client = HealthifyClient(
        httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(401))),
        base_url=HEALTHIFY_BASE,
    )
    assert asyncio.run(expired_client.get_user_medicines("expired"))["status"] == "token_expired"
    unavailable_client = HealthifyClient(
        httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(530))),
        base_url=HEALTHIFY_BASE,
    )
    assert asyncio.run(unavailable_client.get_user_readiness("temporary"))["status"] == "unavailable"


def test_healthify_link_is_private_and_wellbeing_synthesizes_personal_data(client):
    _, headers = register_user(client, "healthify-wellbeing@example.com", "Bandung")
    linked = client.put(
        "/api/integrations/healthify", json={"token": "delegated-jwt"}, headers=headers
    )
    assert linked.status_code == 400
    assert linked.json() == {
        "code": "INVALID_TOKEN_FORMAT",
        "detail": "Format access_token JWT Healthify tidak valid.",
    }
    linked = client.put(
        "/api/integrations/healthify",
        json={"token": "Bearer header.payload.signature"},
        headers=headers,
    )
    assert linked.status_code == 200
    assert linked.json() == {
        "connected": True,
        "provider": "healthify",
        "hasHealthifyLinked": True,
        "message": "Token akun Healthify berhasil disimpan.",
    }
    profile = client.get("/api/me", headers=headers)
    assert profile.json()["hasHealthifyLinked"] is True
    assert "delegated-jwt" not in profile.text

    client.put(
        "/api/integrations/teduh", json={"teduhUserId": "teduh-personal"}, headers=headers
    )
    client.patch("/api/me", json={"lat": -6.2, "lon": 106.8}, headers=headers)

    def healthify_handler(request):
        if request.url.path.endswith("/medicines"):
            assert request.headers["authorization"] == "Bearer header.payload.signature"
            return httpx.Response(200, json={"medicines": [{"name": "Cetirizine", "stock": 3}]})
        if request.url.path.endswith("/readiness"):
            return httpx.Response(200, json={"readiness": [{"score": 74}]})
        assert request.url.path.endswith("/public/risk")
        return httpx.Response(200, json={"risk_score": 72, "risk_level": "tinggi", "rainy_days": 4})

    healthify_http = httpx.AsyncClient(transport=httpx.MockTransport(healthify_handler))
    override_healthify(healthify_http)

    def teduh_handler(request):
        if request.url.path.endswith("/wellbeing-summary"):
            return httpx.Response(200, json={
                "average_mood_7d": 2.5,
                "dominant_emotion": "cemas",
                "who5_score": 42,
            })
        return httpx.Response(200, json={"index": 0.7})

    teduh_http = httpx.AsyncClient(transport=httpx.MockTransport(teduh_handler))
    override_teduh(teduh_http)

    response = client.get("/api/wellbeing", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["healthify"]["medicines"][0]["name"] == "Cetirizine"
    assert body["healthify"]["status"] == "ok"
    assert body["healthify"]["readiness"]["readiness"][0]["score"] == 74
    assert body["weatherRisk"]["status"] == "ok"
    assert body["weatherRisk"]["data"]["riskLevel"] == "tinggi"
    assert body["teduh"]["status"] == "ok"
    assert body["teduh"]["data"]["average_mood_7d"] == 2.5
    assert body["teduh"]["data"]["averageMood7d"] == 2.5
    assert body["teduh"]["data"]["dominantEmotion"] == "cemas"
    assert body["teduh"]["data"]["who5Score"] == 42
    assert body["teduhPersonal"]["who5_score"] == 42
    assert body["teduhPersonal"]["averageMood7d"] == 2.5
    assert body["teduhPersonal"]["who5Score"] == 42
    assert {item["source"] for item in body["sleepImpacts"]} == {
        "healthify", "teduh", "weather"
    }
    assert all("severity" in item and "description" in item for item in body["sleepImpacts"])


def test_healthify_401_clears_only_the_linked_users_token(client):
    _, headers = register_user(client, "healthify-expired@example.com")
    client.put("/api/integrations/healthify", json={"access_token": "header.payload.signature"}, headers=headers)

    def handler(_request):
        return httpx.Response(401)

    healthify_http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    override_healthify(healthify_http)
    response = client.get("/api/wellbeing", headers=headers)
    assert response.status_code == 200
    assert response.json()["healthify"]["status"] == "token_expired"
    profile = client.get("/api/me", headers=headers)
    assert profile.json()["hasHealthifyLinked"] is False
    assert "healthifyToken" not in profile.json()


def test_teduh_link_put_and_delete_and_me_visibility(client):
    _, headers = register_user(client, "teduh-link@example.com")

    linked = client.put(
        "/api/integrations/teduh",
        json={"teduh_user_id": "teduh-user-123"},
        headers=headers,
    )
    assert linked.status_code == 200
    assert linked.json() == {
        "connected": True,
        "provider": "teduh",
        "teduhUserId": "teduh-user-123",
        "message": "Akun Teduh berhasil ditautkan.",
    }
    assert client.get("/api/me", headers=headers).json()["teduhUserId"] == "teduh-user-123"

    unlinked = client.delete("/api/integrations/teduh", headers=headers)
    assert unlinked.status_code == 200
    assert unlinked.json() == {
        "connected": False,
        "provider": "teduh",
        "message": "Tautan akun Teduh diputuskan.",
    }
    assert client.get("/api/me", headers=headers).json()["teduhUserId"] is None

    blank = client.put(
        "/api/integrations/teduh",
        json={"teduh_user_id": "   "},
        headers=headers,
    )
    assert blank.status_code == 400
    assert blank.json()["code"] == "INVALID_TEDUH_USER_ID"

    malformed = client.put(
        "/api/integrations/healthify",
        json={"access_token": "a-user-id-not-a-jwt"},
        headers=headers,
    )
    assert malformed.status_code == 400
    assert malformed.json() == {
        "code": "INVALID_TOKEN_FORMAT",
        "detail": "Format access_token JWT Healthify tidak valid.",
    }

    healthify_link = client.put(
        "/api/integrations/healthify",
        json={"healthify_token": "Bearer header.payload.signature"},
        headers=headers,
    )
    assert healthify_link.status_code == 200
    assert healthify_link.json()["hasHealthifyLinked"] is True
    disconnected = client.delete("/api/integrations/healthify", headers=headers)
    assert disconnected.status_code == 200
    assert disconnected.json() == {
        "connected": False,
        "provider": "healthify",
        "hasHealthifyLinked": False,
        "message": "Tautan akun Healthify diputuskan.",
    }


def test_wellbeing_combines_sleep_teduh_and_index_in_parallel(client):
    _, headers = register_user(client, "wellbeing@example.com")
    client.put(
        "/api/integrations/teduh",
        json={"teduh_user_id": "teduh-user-456"},
        headers=headers,
    )
    paths = []

    def handler(request):
        paths.append(request.url.path)
        if request.url.path == "/api/partner/users/teduh-user-456/wellbeing-summary":
            assert request.headers["x-api-key"] == TEDUH_KEY
            return httpx.Response(200, json={"wellbeing_score": 78, "mood": "baik"})
        assert request.url.path == "/api/partner/wellbeing-index"
        return httpx.Response(200, json={"index": 0.72, "sample_size": 120})
    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    override_teduh(async_client)

    response = client.get("/api/wellbeing", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["sleep"]["weekStart"]
    assert body["teduhPersonal"]["status"] == "ok"
    assert body["teduhPersonal"]["wellbeing_score"] == 78
    assert body["teduhPersonal"]["who5Score"] == 78
    assert body["teduhPersonal"]["mood"] == "baik"
    assert body["teduhPersonal"]["averageMood7d"] == "baik"
    assert body["teduhAggregate"]["status"] == "ok"
    assert body["teduhAggregate"]["index"] == 0.72
    assert sorted(paths) == [
        "/api/partner/users/teduh-user-456/wellbeing-summary",
        "/api/partner/wellbeing-index",
    ]


def test_wellbeing_normalizes_current_teduh_payload_for_ui_and_impacts(client):
    _, headers = register_user(client, "teduh-live-shape@example.com")
    client.put(
        "/api/integrations/teduh",
        json={"teduh_user_id": "live-shape-user"},
        headers=headers,
    )

    def handler(request):
        if request.url.path.endswith("/wellbeing-summary"):
            return httpx.Response(200, json={
                "userId": "live-shape-user",
                "averageMood7Days": 3.29,
                "latestWho5Score": 64,
                "updatedAt": "2026-12-10T04:17:49.213Z",
            })
        assert request.url.path == "/api/partner/wellbeing-index"
        return httpx.Response(200, json={"index": 0.5})

    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    override_teduh(async_client)

    response = client.get("/api/wellbeing", headers=headers)
    assert response.status_code == 200
    body = response.json()
    data = body["teduh"]["data"]
    assert data["averageMood7d"] == 3.29
    assert data["averageMood7Days"] == 3.29
    assert data["who5Score"] == 64
    assert data["latestWho5Score"] == 64
    assert body["teduhPersonal"]["averageMood7d"] == 3.29
    assert body["teduhPersonal"]["who5Score"] == 64

    impact = next(item for item in body["sleepImpacts"] if item["source"] == "teduh")
    assert "3.29" in impact["description"]
    assert "64" in impact["description"]
    assert "belum memuat metrik" not in impact["description"]


def test_wellbeing_clears_link_when_teduh_returns_403(client, db):
    _, headers = register_user(client, "wellbeing-revoked@example.com")
    client.put(
        "/api/integrations/teduh",
        json={"teduh_user_id": "revoked-user"},
        headers=headers,
    )

    def handler(request):
        if request.url.path.endswith("/wellbeing-summary"):
            return httpx.Response(403, json={"detail": "consent revoked"})
        return httpx.Response(200, json={"index": 0.5})

    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    override_teduh(async_client)

    response = client.get("/api/wellbeing", headers=headers)
    assert response.status_code == 200
    assert response.json()["teduhPersonal"]["status"] == "consent_revoked"
    assert response.json()["teduhAggregate"]["status"] == "ok"
    assert client.get("/api/me", headers=headers).json()["teduhUserId"] is None


def test_wellbeing_without_link_marks_personal_not_configured(client):
    _, headers = register_user(client, "wellbeing-unlinked@example.com")
    paths = []

    def handler(request):
        paths.append(request.url.path)
        assert request.url.path == "/api/partner/wellbeing-index"
        return httpx.Response(200, json={"index": 0.4})

    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    override_teduh(async_client)

    response = client.get("/api/wellbeing", headers=headers)
    assert response.status_code == 200
    assert response.json()["teduhPersonal"] == {"status": "not_configured"}
    assert response.json()["teduh"] == {"status": "not_linked", "data": None}
    assert response.json()["healthify"] == {
        "status": "not_linked", "medicines": [], "readiness": {}
    }
    assert response.json()["weatherRisk"] == {"status": "missing_location", "data": None}
    assert response.json()["sleepImpacts"] == []
    assert paths == ["/api/partner/wellbeing-index"]


def test_wellbeing_degrades_when_teduh_unreachable(client):
    _, headers = register_user(client, "wellbeing-offline@example.com")
    client.put(
        "/api/integrations/teduh",
        json={"teduh_user_id": "offline-user"},
        headers=headers,
    )

    def handler(request):
        raise httpx.ConnectError("offline", request=request)

    async_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    override_teduh(async_client)

    response = client.get("/api/wellbeing", headers=headers)
    assert response.status_code == 200
    assert response.json()["teduhPersonal"]["status"] == "unavailable"
    assert response.json()["teduhAggregate"]["status"] == "unavailable"
    assert client.get("/api/me", headers=headers).json()["teduhUserId"] == "offline-user"


def test_init_db_adds_new_columns_to_existing_sqlite(tmp_path: Path):
    database_path = tmp_path / "legacy.db"
    engine = create_engine(f"sqlite:///{database_path}")
    configure_sqlite_engine(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE users ("
                "id VARCHAR(36) PRIMARY KEY, "
                "name VARCHAR(80) NOT NULL, "
                "email VARCHAR(320) NOT NULL UNIQUE, "
                "password_hash VARCHAR(255) NOT NULL, "
                "age INTEGER NOT NULL, "
                "city VARCHAR(60), "
                "created_at DATETIME NOT NULL"
                ")"
            )
        )
        connection.execute(text(
            "INSERT INTO users (id, name, email, password_hash, age, city, created_at) "
            "VALUES ('legacy-user', 'Legacy', 'legacy@example.com', 'hash', 30, 'Bandung', CURRENT_TIMESTAMP)"
        ))

    init_db(engine)
    init_db(engine)  # idempotent

    columns = {column["name"] for column in inspect(engine).get_columns("users")}
    assert {"lat", "lon", "teduh_user_id", "healthify_token", "share_sleep_data"} <= columns
    with engine.connect() as connection:
        migrated = connection.execute(text(
            "SELECT name, email, city, share_sleep_data FROM users WHERE id='legacy-user'"
        )).one()
        assert migrated == ("Legacy", "legacy@example.com", "Bandung", 1)
    engine.dispose()
