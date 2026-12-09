from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app import seed as seed_module
from app.config import settings
from app.identity.models import User
from app.seed import (
    BANDUNG_EMAILS,
    DEMO_ACCOUNT_EMAIL,
    JAKARTA_EMAILS,
    SHARED_TEST_EMAILS,
    SURABAYA_EMAILS,
    main,
    seed_data,
)
from app.security import verify_password
from app.tracking.models import SleepSession


def test_seed_twice_is_idempotent_and_creates_expected_scenarios(db):
    password = "seed-test-password"
    seed_data(db, password, date(2026, 12, 9))
    seed_data(db, password, date(2026, 12, 9))

    users = db.scalars(select(User).order_by(User.email)).all()
    assert len(users) == 26
    assert {user.email for user in users} == {
        *BANDUNG_EMAILS, *JAKARTA_EMAILS, *SURABAYA_EMAILS, *SHARED_TEST_EMAILS,
    }
    assert all(user.email_verified_at is not None for user in users)
    primary = db.scalar(select(User).where(User.email == DEMO_ACCOUNT_EMAIL))
    assert primary is not None
    assert primary.city == "Bandung"
    assert (primary.lat, primary.lon) == (-6.8915, 107.6107)
    assert verify_password(password, primary.password_hash)
    shared = {user.email for user in users if user.email in SHARED_TEST_EMAILS}
    assert shared == set(SHARED_TEST_EMAILS)

    primary_sessions = db.scalars(
        select(SleepSession).where(SleepSession.user_id == primary.id)
    ).all()
    assert len(primary_sessions) == 14
    durations = [
        (session.end_at - session.start_at).total_seconds() / 60
        for session in primary_sessions
    ]
    assert min(durations) >= 330
    assert max(durations) <= 510
    local_timezone = ZoneInfo(settings.timezone)
    wake_dates = {session.end_at.astimezone(local_timezone).date() for session in primary_sessions}
    assert len(wake_dates) == 14
    assert min(wake_dates) == date(2026, 11, 27)
    assert max(wake_dates) == date(2026, 12, 10)
    assert db.query(SleepSession).count() == 26 * 14
    assert all(
        db.query(SleepSession).filter(SleepSession.user_id == user.id).count() == 14
        for user in users
    )


def test_seed_uses_documented_fallback_password(monkeypatch):
    monkeypatch.delenv("SEED_PASSWORD", raising=False)
    seen = {}

    class FakeSession:
        def close(self):
            seen["closed"] = True

    monkeypatch.setattr(seed_module, "SessionLocal", FakeSession)
    monkeypatch.setattr("app.database.init_db", lambda: None)
    monkeypatch.setattr(
        seed_module,
        "seed_data",
        lambda _db, password: seen.update(password=password),
    )
    main()
    assert seen == {"password": "testingnaomi123", "closed": True}
