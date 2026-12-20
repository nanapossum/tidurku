import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.federation.models import EmailVerification
from app.identity.models import User
from app.security import (
    FEDERATED_PASSWORD_PLACEHOLDER,
    create_access_token,
    has_usable_password,
)


def register(client, email="verify@example.com", password="password-aman-123"):
    response = client.post(
        "/api/auth/register",
        json={
            "name": "Nara",
            "email": email,
            "password": password,
            "age": 21,
            "city": "Bandung",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def captured_tokens(monkeypatch):
    captured: list[str] = []

    def fake_send(_user, token):
        captured.append(token)

    monkeypatch.setattr("app.federation.router.send_verification_email", fake_send)
    return captured


def request_verification(client, token):
    return client.post(
        "/api/auth/email/verify/request", headers=auth(token)
    )


def verify(client, token):
    return client.post("/api/auth/email/verify", json={"token": token})


def test_verification_flow_hashes_token_and_is_single_use(
    client, db, captured_tokens
):
    registered = register(client)
    token = registered["accessToken"]

    requested = request_verification(client, token)
    assert requested.status_code == 202
    assert set(requested.json()) == {"message"}
    assert len(captured_tokens) == 1

    row = db.scalar(select(EmailVerification))
    assert row.token_hash == hashlib.sha256(
        captured_tokens[0].encode("utf-8")
    ).hexdigest()
    assert captured_tokens[0] not in row.token_hash
    assert row.email == "verify@example.com"
    assert row.expires_at - datetime.now(timezone.utc) > timedelta(hours=23)

    verified = verify(client, captured_tokens[0])
    assert verified.status_code == 200
    db.refresh(row)
    user = db.get(User, registered["user"]["id"])
    assert row.used_at is not None
    assert user.email_verified_at is not None

    reused = verify(client, captured_tokens[0])
    assert reused.status_code == 400
    assert reused.json()["error"]["code"] == "VERIFICATION_INVALID"
    assert set(reused.json()["error"]) == {"code", "message", "details"}


def test_verification_rejects_expired_wrong_and_old_email(
    client, db, captured_tokens
):
    registered = register(client)
    token = registered["accessToken"]
    request_verification(client, token)
    row = db.scalar(select(EmailVerification))
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()
    assert verify(client, captured_tokens[0]).status_code == 400

    assert verify(client, "token-yang-salah").status_code == 400

    # Token lama harus batal setelah email berubah.
    registered = register(client, "old@example.com")
    token = registered["accessToken"]
    captured_tokens.clear()
    request_verification(client, token)
    user = db.get(User, registered["user"]["id"])
    user.email = "new@example.com"
    db.commit()
    response = verify(client, captured_tokens[0])
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VERIFICATION_INVALID"


def test_verification_token_is_invalid_after_five_failed_attempts(
    client, db, captured_tokens
):
    registered = register(client, "attempts@example.com")
    token = registered["accessToken"]
    request_verification(client, token)
    row = db.scalar(select(EmailVerification))

    user = db.get(User, registered["user"]["id"])
    user.email = "changed@example.com"
    db.commit()

    for _ in range(5):
        assert verify(client, captured_tokens[0]).status_code == 400
        db.refresh(row)
        if row.attempts < 5:
            assert row.used_at is None

    assert row.attempts == 5
    db.refresh(user)
    user.email = "attempts@example.com"
    db.commit()
    assert verify(client, captured_tokens[0]).status_code == 400


def test_request_verification_is_limited_to_three_per_hour(
    client, db, captured_tokens
):
    registered = register(client, "limit@example.com")
    token = registered["accessToken"]
    for _ in range(4):
        response = request_verification(client, token)
        assert response.status_code == 202
        assert response.json()["message"]

    assert len(captured_tokens) == 3
    rows = db.scalars(select(EmailVerification)).all()
    assert len(rows) == 3


def test_verified_user_request_still_returns_uniform_202(
    client, db, captured_tokens
):
    registered = register(client, "already@example.com")
    user = db.get(User, registered["user"]["id"])
    user.email_verified_at = datetime.now(timezone.utc)
    db.commit()

    response = request_verification(client, registered["accessToken"])
    assert response.status_code == 202
    assert response.json()["message"]
    assert captured_tokens == []


def test_federated_born_user_can_set_first_password(client, db):
    user = User(
        name="Federasi",
        email="federasi@example.com",
        password_hash=FEDERATED_PASSWORD_PLACEHOLDER,
        age=18,
    )
    db.add(user)
    db.commit()
    assert not has_usable_password(user.password_hash)
    token, _ = create_access_token(user.id)

    response = client.post(
        "/api/auth/set-password",
        json={"password": "kata-sandi-pertama"},
        headers=auth(token),
    )
    assert response.status_code == 200, response.text
    db.refresh(user)
    assert has_usable_password(user.password_hash)

    login = client.post(
        "/api/auth/login",
        json={"email": "federasi@example.com", "password": "kata-sandi-pertama"},
    )
    assert login.status_code == 200


def test_existing_user_must_supply_current_password(client):
    registered = register(client, "ganti@example.com", "password-lama-123")
    token = registered["accessToken"]

    missing = client.post(
        "/api/auth/set-password",
        json={"password": "password-baru-123"},
        headers=auth(token),
    )
    assert missing.status_code == 400
    assert missing.json()["error"]["code"] == "INVALID_REQUEST"

    wrong = client.post(
        "/api/auth/set-password",
        json={
            "password": "password-baru-123",
            "currentPassword": "salah-password",
        },
        headers=auth(token),
    )
    assert wrong.status_code == 400

    changed = client.post(
        "/api/auth/set-password",
        json={
            "password": "password-baru-123",
            "currentPassword": "password-lama-123",
        },
        headers=auth(token),
    )
    assert changed.status_code == 200
    assert client.post(
        "/api/auth/login",
        json={"email": "ganti@example.com", "password": "password-baru-123"},
    ).status_code == 200


def test_set_password_rejects_short_password(client):
    registered = register(client)
    response = client.post(
        "/api/auth/set-password",
        json={"password": "pendek"},
        headers=auth(registered["accessToken"]),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_unauthenticated_verification_request_uses_standard_envelope(client):
    response = request_verification(client, "not-a-token")
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "TOKEN_INVALID"
    assert set(body["error"]) == {"code", "message", "details"}
