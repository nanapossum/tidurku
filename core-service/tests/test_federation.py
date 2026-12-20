import base64
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.identity.models import User
from app.federation.jwks import jwks_cache
from app.federation.keys import get_active_signing_key
from app.federation.models import FederationLink, OutboundFederationConsent
from app.federation.rate_limit import reset_rate_limits
from app.security import FEDERATED_PASSWORD_PLACEHOLDER, has_usable_password


@pytest.fixture(autouse=True)
def reset_federation_caches():
    jwks_cache.reset()
    reset_rate_limits()
    yield
    jwks_cache.reset()
    reset_rate_limits()


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


@dataclass
class IssuerKey:
    private_key: Ed25519PrivateKey
    kid: str
    jwk: dict[str, str]


def make_issuer_key(kid: str) -> IssuerKey:
    private_key = Ed25519PrivateKey.generate()
    public = private_key.public_key().public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    return IssuerKey(
        private_key=private_key,
        kid=kid,
        jwk={
            "kty": "OKP",
            "crv": "Ed25519",
            "alg": "EdDSA",
            "use": "sig",
            "kid": kid,
            "x": _b64url(public),
        },
    )


def prime_issuer(issuer: str, key: IssuerKey) -> None:
    jwks_cache.prime(issuer, {"keys": [key.jwk]})


def sign_token(
    key: IssuerKey,
    *,
    issuer: str = "teduh",
    audience: str = "tidurku",
    subject: str = "teduh-1",
    email: str = "uji@teduh.example",
    email_verified: bool = True,
    name: str = "Uji Bersama",
    iat: int | None = None,
    ttl: int = 120,
    jti: str | None = None,
) -> str:
    issued_at = int(time.time()) if iat is None else iat
    payload = {
        "iss": issuer,
        "aud": audience,
        "sub": subject,
        "email": email,
        "email_verified": email_verified,
        "name": name,
        "iat": issued_at,
        "exp": issued_at + ttl,
        "jti": jti or _b64url(os.urandom(24)),
    }
    return jwt.encode(
        payload,
        key.private_key,
        algorithm="EdDSA",
        headers={"kid": key.kid, "typ": "JWT"},
    )


def register(client, email: str, password: str = "password-aman-123", **overrides):
    payload = {
        "name": "Nara",
        "email": email,
        "password": password,
        "age": 21,
        "city": "Bandung",
        **overrides,
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def login(client, email: str, password: str = "password-aman-123") -> str:
    response = client.post(
        "/api/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()["accessToken"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def grant_consent(client, token: str, provider: str = "teduh"):
    response = client.post(
        "/api/auth/federation/consent",
        json={"provider": provider},
        headers=auth_headers(token),
    )
    assert response.status_code == 200, response.text
    return response.json()


def issue_token(client, token: str, audience: str = "teduh"):
    return client.post(
        "/api/auth/federation-token",
        json={"audience": audience},
        headers=auth_headers(token),
    )


def exchange(client, token: str, password: str | None = None):
    body = {"token": token}
    if password is not None:
        body["password"] = password
    return client.post("/api/auth/federated", json=body)


def mark_verified(db, user_id: str) -> None:
    user = db.get(User, user_id)
    user.email_verified_at = datetime.now(timezone.utc)
    db.commit()


def test_jwks_is_available_at_api_and_root(client):
    api = client.get("/api/.well-known/jwks.json")
    root = client.get("/.well-known/jwks.json")
    assert api.status_code == root.status_code == 200
    assert api.json() == root.json()

    keys = api.json()["keys"]
    assert keys
    active = keys[0]
    assert active["kty"] == "OKP"
    assert active["crv"] == "Ed25519"
    assert active["alg"] == "EdDSA"
    assert active["use"] == "sig"
    assert active["kid"]
    assert active["x"]


def test_federation_token_requires_explicit_consent(client):
    registered = register(client, "consent@example.com")
    token = registered["accessToken"]

    response = issue_token(client, token)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NOT_LINKED"
    assert set(response.json()["error"]) == {"code", "message", "details"}

    status = grant_consent(client, token)
    assert status["consents"] == ["teduh"]
    assert issue_token(client, token).status_code == 200


@pytest.mark.parametrize("audience", [None, "tidurku", "lainnya", ""])
def test_federation_token_rejects_invalid_audience(client, audience):
    registered = register(client, f"aud-{audience or 'empty'}@example.com")
    token = registered["accessToken"]
    grant_consent(client, token)
    response = issue_token(client, token, audience)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_federation_token_has_required_eddsa_claims(client, db):
    registered = register(client, "Claims@Example.com")
    token = registered["accessToken"]
    grant_consent(client, token)

    response = issue_token(client, token)
    assert response.status_code == 200
    body = response.json()
    assert body["expiresIn"] == 120

    signing_key = get_active_signing_key()
    header = jwt.get_unverified_header(body["token"])
    assert header["alg"] == "EdDSA"
    assert header["kid"] == signing_key.kid
    payload = jwt.decode(
        body["token"],
        signing_key.public_key,
        algorithms=["EdDSA"],
        audience="teduh",
        issuer="tidurku",
    )
    assert payload["iss"] == "tidurku"
    assert payload["aud"] == "teduh"
    assert payload["sub"] == registered["user"]["id"]
    assert payload["email"] == "claims@example.com"
    assert payload["email_verified"] is False
    assert payload["name"] == "Nara"
    assert payload["exp"] - payload["iat"] == 120
    assert len(payload["jti"]) >= 22

    mark_verified(db, registered["user"]["id"])
    verified_payload = jwt.decode(
        issue_token(client, token).json()["token"],
        signing_key.public_key,
        algorithms=["EdDSA"],
        audience="teduh",
        issuer="tidurku",
    )
    assert verified_payload["email_verified"] is True


def test_federated_creates_new_local_account_and_links_it(client, db):
    key = make_issuer_key("teduh-test-1")
    prime_issuer("teduh", key)
    token = sign_token(
        key,
        subject="new-user-1",
        email="Baru@Teduh.Example",
        email_verified=True,
    )

    response = exchange(client, token)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["created"] is True
    assert body["linked"] is True
    assert body["user"]["email"] == "baru@teduh.example"
    assert body["accessToken"]

    me = client.get("/api/me", headers=auth_headers(body["accessToken"]))
    assert me.status_code == 200
    assert me.json()["email"] == "baru@teduh.example"

    user = db.get(User, body["user"]["id"])
    assert user.email_verified_at is None
    assert user.password_hash == FEDERATED_PASSWORD_PLACEHOLDER
    assert not has_usable_password(user.password_hash)
    link = db.query(FederationLink).one()
    assert (link.issuer, link.subject) == ("teduh", "new-user-1")


def test_federated_second_exchange_uses_existing_link(client, db):
    key = make_issuer_key("teduh-test-2")
    prime_issuer("teduh", key)
    first = exchange(
        client,
        sign_token(key, subject="repeat-1", email="repeat@teduh.example"),
    ).json()
    second = exchange(
        client,
        sign_token(
            key,
            subject="repeat-1",
            email="different-email@teduh.example",
            jti="j" * 40,
        ),
    )
    assert second.status_code == 200, second.text
    second_body = second.json()
    assert second_body["created"] is False
    assert second_body["linked"] is True
    assert second_body["user"]["id"] == first["user"]["id"]
    assert db.query(FederationLink).count() == 1


def test_federated_auto_links_verified_email_both_sides(client, db):
    registered = register(client, "auto@example.com")
    mark_verified(db, registered["user"]["id"])
    key = make_issuer_key("teduh-test-3")
    prime_issuer("teduh", key)

    response = exchange(
        client,
        sign_token(
            key,
            subject="auto-1",
            email="auto@example.com",
            email_verified=True,
        ),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["created"] is False
    assert body["linked"] is True
    assert body["user"]["id"] == registered["user"]["id"]


def test_federated_requires_password_once_then_links(client, db):
    registered = register(client, "secure@example.com", "local-password-123")
    key = make_issuer_key("teduh-test-4")
    prime_issuer("teduh", key)
    token = sign_token(
        key,
        subject="secure-1",
        email="secure@example.com",
        email_verified=True,
    )

    first = exchange(client, token)
    assert first.status_code == 409
    assert first.json()["error"]["code"] == "LINK_REQUIRES_PASSWORD"

    wrong = exchange(client, token, password="salah-password")
    assert wrong.status_code == 409
    assert wrong.json()["error"]["code"] == "LINK_REQUIRES_PASSWORD"

    linked = exchange(client, token, password="local-password-123")
    assert linked.status_code == 200, linked.text
    body = linked.json()
    assert body["created"] is False
    assert body["linked"] is True
    assert body["user"]["id"] == registered["user"]["id"]
    assert db.query(FederationLink).count() == 1


@pytest.mark.parametrize(
    ("token_verified", "local_verified"),
    [(True, False), (False, True), (False, False)],
)
def test_federated_requires_password_when_either_side_unverified(
    client, db, token_verified, local_verified
):
    registered = register(client, "either@example.com", "local-password-123")
    if local_verified:
        mark_verified(db, registered["user"]["id"])
    key = make_issuer_key("teduh-test-5")
    prime_issuer("teduh", key)
    token = sign_token(
        key,
        subject=f"either-{token_verified}-{local_verified}",
        email="either@example.com",
        email_verified=token_verified,
    )
    response = exchange(client, token)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "LINK_REQUIRES_PASSWORD"


def test_federated_rejects_link_conflict(client, db):
    registered = register(client, "conflict@example.com")
    mark_verified(db, registered["user"]["id"])
    key = make_issuer_key("teduh-test-6")
    prime_issuer("teduh", key)

    first = exchange(
        client,
        sign_token(key, subject="conflict-1", email="conflict@example.com"),
    )
    assert first.status_code == 200

    second = exchange(
        client,
        sign_token(key, subject="conflict-2", email="conflict@example.com"),
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "LINK_CONFLICT"


def test_federated_rejects_replayed_token(client):
    key = make_issuer_key("teduh-test-7")
    prime_issuer("teduh", key)
    token = sign_token(key, subject="replay-1", email="replay@teduh.example")
    assert exchange(client, token).status_code == 200
    replay = exchange(client, token)
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "TOKEN_REPLAYED"


@pytest.mark.parametrize(
    "case",
    ["expired", "wrong_audience", "too_long", "alg_none", "bad_signature", "wrong_issuer"],
)
def test_federated_rejects_invalid_tokens(client, case):
    key = make_issuer_key("teduh-test-8")
    prime_issuer("teduh", key)
    now = int(time.time())
    token = sign_token(key, subject=f"invalid-{case}", email="invalid@teduh.example")

    if case == "expired":
        token = sign_token(
            key,
            subject="invalid-expired",
            email="invalid@teduh.example",
            iat=now - 300,
        )
    elif case == "wrong_audience":
        token = sign_token(
            key,
            subject="invalid-aud",
            email="invalid@teduh.example",
            audience="healthify",
        )
    elif case == "too_long":
        token = sign_token(
            key,
            subject="invalid-long",
            email="invalid@teduh.example",
            iat=now,
            ttl=121,
        )
    elif case == "alg_none":
        payload = jwt.decode(token, options={"verify_signature": False})
        token = jwt.encode(payload, "", algorithm="none", headers={"kid": key.kid})
    elif case == "bad_signature":
        other = make_issuer_key(key.kid)
        payload = jwt.decode(token, options={"verify_signature": False})
        token = jwt.encode(
            payload,
            other.private_key,
            algorithm="EdDSA",
            headers={"kid": key.kid},
        )
    elif case == "wrong_issuer":
        token = sign_token(
            key,
            issuer="tidurku",
            subject="invalid-iss",
            email="invalid@teduh.example",
        )

    response = exchange(client, token)
    assert response.status_code == 401, response.text
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


def test_jwks_fetcher_uses_publisher_url_and_reuses_cache(client, monkeypatch):
    key = make_issuer_key("remote-healthify-1")
    calls: list[str] = []

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"keys": [key.jwk]}

    def fake_get(url, timeout, follow_redirects):
        calls.append(url)
        assert timeout == 5.0
        assert follow_redirects is True
        return Response()

    monkeypatch.setattr("app.federation.jwks.httpx.get", fake_get)
    first = exchange(
        client,
        sign_token(
            key,
            issuer="healthify",
            subject="remote-1",
            email="remote@healthify.example",
        ),
    )
    assert first.status_code == 200, first.text
    assert calls == ["https://healthify.stei.site/api/.well-known/jwks.json"]

    second = exchange(
        client,
        sign_token(
            key,
            issuer="healthify",
            subject="remote-1",
            email="remote@healthify.example",
            jti="k" * 40,
        ),
    )
    assert second.status_code == 200
    assert len(calls) == 1


def test_jwks_cache_refreshes_when_kid_is_unknown(client, monkeypatch):
    old_key = make_issuer_key("teduh-old")
    new_key = make_issuer_key("teduh-new")
    prime_issuer("teduh", old_key)
    calls: list[str] = []

    def fake_fetch(issuer: str):
        calls.append(issuer)
        return {new_key.kid: new_key.private_key.public_key()}

    monkeypatch.setattr(jwks_cache, "_fetch", fake_fetch)
    response = exchange(
        client,
        sign_token(
            new_key,
            subject="rotated-1",
            email="rotated@teduh.example",
        ),
    )
    assert response.status_code == 200, response.text
    assert calls == ["teduh"]


def test_federated_returns_issuer_unavailable_when_jwks_cannot_be_fetched(
    client, monkeypatch
):
    key = make_issuer_key("healthify-test-1")

    def unavailable(_issuer):
        raise RuntimeError("network down")

    monkeypatch.setattr(jwks_cache, "_fetch", unavailable)
    response = exchange(
        client,
        sign_token(
            key,
            issuer="healthify",
            subject="healthify-1",
            email="healthify@example.com",
        ),
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ISSUER_UNAVAILABLE"


def test_federated_is_rate_limited_per_ip(client):
    for _ in range(10):
        response = exchange(client, "bukan-token")
        assert response.status_code == 401
    limited = exchange(client, "bukan-token")
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"


def test_unlink_revokes_consent_and_links(client, db):
    registered = register(client, "unlink@example.com")
    token = registered["accessToken"]
    grant_consent(client, token, "teduh")
    assert issue_token(client, token, "teduh").status_code == 200

    response = client.delete(
        "/api/auth/federation/link?provider=teduh",
        headers=auth_headers(token),
    )
    assert response.status_code == 200
    body = response.json()
    assert body == {"deletedLinks": 0, "revokedConsents": 1}
    assert db.query(OutboundFederationConsent).count() == 0

    again = issue_token(client, token, "teduh")
    assert again.status_code == 403
    assert again.json()["error"]["code"] == "NOT_LINKED"


def test_unlink_accepts_provider_from_body_and_can_remove_all(client):
    registered = register(client, "unlink-body@example.com")
    token = registered["accessToken"]
    grant_consent(client, token, "teduh")
    grant_consent(client, token, "healthify")

    body_response = client.request(
        "DELETE",
        "/api/auth/federation/link",
        json={"provider": "teduh"},
        headers=auth_headers(token),
    )
    assert body_response.status_code == 200, body_response.text
    assert body_response.json() == {
        "deletedLinks": 0,
        "revokedConsents": 1,
    }

    all_response = client.delete(
        "/api/auth/federation/link", headers=auth_headers(token)
    )
    assert all_response.status_code == 200
    assert all_response.json()["revokedConsents"] == 1

    invalid = client.delete(
        "/api/auth/federation/link?provider=tidurku",
        headers=auth_headers(token),
    )
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "INVALID_REQUEST"


def test_federation_status_and_revoke_consent(client):
    registered = register(client, "status@example.com")
    token = registered["accessToken"]
    grant_consent(client, token, "healthify")

    status = client.get(
        "/api/auth/federation/status", headers=auth_headers(token)
    )
    assert status.status_code == 200
    body = status.json()
    assert body["emailVerified"] is False
    assert body["hasPassword"] is True
    assert body["consents"] == ["healthify"]
    assert body["links"] == []

    revoked = client.delete(
        "/api/auth/federation/consent?provider=healthify",
        headers=auth_headers(token),
    )
    assert revoked.status_code == 200
    assert revoked.json()["consents"] == []


def test_federation_errors_use_standard_envelope(client):
    response = client.post("/api/auth/federated", json={})
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == "VALIDATION_ERROR"
