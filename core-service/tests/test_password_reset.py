import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.federation.rate_limit import reset_rate_limits
from app.identity.models import PasswordResetToken

UNIFORM_MESSAGE = "Jika email terdaftar, kode reset akan dikirim."
SUCCESS_MESSAGE = "Kata sandi berhasil diperbarui."


@pytest.fixture(autouse=True)
def clear_rate_limits():
    reset_rate_limits()
    yield
    reset_rate_limits()


@pytest.fixture
def captured_codes(monkeypatch):
    captured: list[tuple[object, str]] = []

    def fake_send(user, code):
        captured.append((user, code))

    monkeypatch.setattr(
        "app.identity.router.send_password_reset_email",
        fake_send,
    )
    return captured


def register(client, email="reset@example.com", password="password-lama-123"):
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


def request_code(client, email):
    return client.post(
        "/api/auth/password/reset/request",
        json={"email": email},
    )


def submit_reset(client, email, token, password="password-baru-456"):
    return client.post(
        "/api/auth/password/reset",
        json={"email": email, "token": token, "password": password},
    )


def login(client, email, password):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )


def test_request_response_is_uniform_for_registered_and_unknown_email(
    client, captured_codes
):
    register(client, "known@example.com")

    known = request_code(client, "KNOWN@example.com")
    unknown = request_code(client, "unknown@example.com")

    assert known.status_code == unknown.status_code == 202
    expected = {"message": UNIFORM_MESSAGE}
    assert known.json() == unknown.json() == expected
    assert len(captured_codes) == 1
    user, _code = captured_codes[0]
    assert user.email == "known@example.com"


def test_reset_code_is_hashed_short_lived_and_single_use(
    client, db, captured_codes
):
    register(client, "flow@example.com")
    assert request_code(client, "flow@example.com").status_code == 202

    _user, code = captured_codes[0]
    row = db.scalar(select(PasswordResetToken))
    assert row.token_hash == hashlib.sha256(code.encode("utf-8")).hexdigest()
    assert code not in row.token_hash
    remaining = row.expires_at - datetime.now(timezone.utc)
    assert timedelta(minutes=14) < remaining <= timedelta(minutes=15)
    assert row.used_at is None
    assert row.attempts == 0

    changed = submit_reset(client, "flow@example.com", code)
    assert changed.status_code == 200
    assert changed.json() == {"message": SUCCESS_MESSAGE}

    assert login(client, "flow@example.com", "password-lama-123").status_code == 401
    assert login(client, "flow@example.com", "password-baru-456").status_code == 200

    reused = submit_reset(client, "flow@example.com", code)
    assert reused.status_code == 400
    assert reused.json() == {
        "detail": "Kode reset tidak valid atau sudah kedaluwarsa."
    }


def test_wrong_code_and_wrong_email_are_rejected_with_detail_only(
    client, captured_codes
):
    register(client, "owner@example.com")
    register(client, "other@example.com")
    request_code(client, "owner@example.com")
    _user, code = captured_codes[0]

    wrong_code = submit_reset(client, "owner@example.com", "SALAHKODE")
    assert wrong_code.status_code == 400
    assert set(wrong_code.json()) == {"detail"}
    assert wrong_code.json()["detail"]

    wrong_email = submit_reset(client, "other@example.com", code)
    assert wrong_email.status_code == 400
    assert set(wrong_email.json()) == {"detail"}


def test_expired_and_superseded_codes_are_rejected(client, db, captured_codes):
    register(client, "expired@example.com")
    request_code(client, "expired@example.com")
    _user, expired_code = captured_codes[0]
    row = db.scalar(select(PasswordResetToken))
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.commit()

    expired = submit_reset(client, "expired@example.com", expired_code)
    assert expired.status_code == 400
    assert set(expired.json()) == {"detail"}

    register(client, "latest@example.com")
    request_code(client, "latest@example.com")
    _user, first_code = captured_codes[1]
    request_code(client, "latest@example.com")
    _user, second_code = captured_codes[2]

    assert submit_reset(client, "latest@example.com", first_code).status_code == 400
    assert submit_reset(client, "latest@example.com", second_code).status_code == 200


def test_code_is_locked_after_five_wrong_email_attempts(client, captured_codes):
    register(client, "lock@example.com")
    register(client, "wrong@example.com")
    request_code(client, "lock@example.com")
    _user, code = captured_codes[0]

    for _ in range(5):
        assert submit_reset(client, "wrong@example.com", code).status_code == 400

    blocked = submit_reset(client, "lock@example.com", code)
    assert blocked.status_code == 400
    assert set(blocked.json()) == {"detail"}


def test_reset_rejects_password_outside_utf8_byte_limits(client, captured_codes):
    register(client, "password@example.com")
    request_code(client, "password@example.com")
    _user, code = captured_codes[0]

    for password in ("short7", "x" * 73):
        response = submit_reset(client, "password@example.com", code, password)
        assert response.status_code == 422
        assert set(response.json()) == {"detail"}
        assert isinstance(response.json()["detail"], str)

    # Empat karakter "é" = 8 byte UTF-8, jadi masih valid.
    accepted = submit_reset(client, "password@example.com", code, "é" * 4)
    assert accepted.status_code == 200


def test_request_code_is_limited_to_three_emails_per_hour(
    client, db, captured_codes
):
    register(client, "limit@example.com")
    for _ in range(4):
        response = request_code(client, "limit@example.com")
        assert response.status_code == 202
        assert response.json() == {"message": UNIFORM_MESSAGE}

    assert len(captured_codes) == 3
    assert len(db.scalars(select(PasswordResetToken)).all()) == 3


def test_reset_attempts_are_rate_limited_per_ip(client):
    for index in range(11):
        response = submit_reset(
            client,
            f"nobody{index}@example.com",
            "SALAHKODE",
        )
        if index < 10:
            assert response.status_code == 400, response.text
            assert set(response.json()) == {"detail"}
        else:
            assert response.status_code == 429
            assert response.json() == {
                "detail": "Terlalu banyak permintaan. Coba lagi nanti."
            }
