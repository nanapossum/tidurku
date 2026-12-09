from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.config import settings


def register(client, email="partner-summary@example.com"):
    response = client.post("/api/auth/register", json={
        "name": "Partner User", "email": email,
        "password": "partner-summary-password", "age": 30, "city": "Bandung",
    })
    assert response.status_code == 201
    body = response.json()
    return body["user"], {"Authorization": f"Bearer {body['accessToken']}"}


def test_partner_sleep_summary_requires_api_key_and_user_consent(client, monkeypatch):
    user, headers = register(client)
    monkeypatch.setattr(settings, "api_keys", "partner:partner-secret")
    url = f"/api/partner/users/{user['id']}/sleep-summary"

    missing_key = client.get(url)
    assert missing_key.status_code == 401
    assert missing_key.json()["code"] == "MISSING_API_KEY"

    unknown = client.get(
        "/api/partner/users/no-such-user/sleep-summary",
        headers={"X-API-Key": "partner-secret"},
    )
    assert unknown.status_code == 404
    assert unknown.json() == {"code": "NOT_FOUND", "detail": "Pengguna tidak ditemukan."}

    client.patch("/api/me", json={"shareSleepData": False}, headers=headers)
    revoked = client.get(url, headers={"X-API-Key": "partner-secret"})
    assert revoked.status_code == 403
    assert revoked.json() == {
        "code": "CONSENT_REVOKED",
        "detail": "Pengguna tidak mengizinkan berbagi data tidur.",
    }


def test_partner_sleep_summary_returns_minimized_user_data_when_allowed(client, monkeypatch):
    user, headers = register(client, "partner-summary-data@example.com")
    monkeypatch.setattr(settings, "api_keys", "partner:partner-secret")
    today = datetime.now(ZoneInfo(settings.timezone)).date()
    start = datetime.combine(today - timedelta(days=1), time(22, 0), tzinfo=ZoneInfo(settings.timezone))
    session = client.post("/api/sleep-sessions", headers=headers, json={
        "startAt": start.isoformat(),
        "endAt": (start + timedelta(hours=8)).isoformat(),
        "quality": 4,
    })
    assert session.status_code == 201

    response = client.get(
        f"/api/partner/users/{user['id']}/sleep-summary",
        headers={"X-API-Key": "partner-secret"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["userId"] == user["id"]
    assert body["name"] == "Partner User"
    assert body["city"] == "Bandung"
    assert body["goalHours"] is not None
    assert body["latestSession"]["durationHours"] == 8
    assert body["latestSession"]["quality"] == 4
    assert body["latestSession"]["score"] is not None
