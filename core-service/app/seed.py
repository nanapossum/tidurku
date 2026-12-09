"""Idempotent demo data for local and STB deployments.

Run from ``core-service`` with ``python -m app.seed``.
"""

import os
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# The API container receives .env via compose. For direct local invocations,
# load the deployment variables before importing database settings.
_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"
if _ROOT_ENV.is_file():
    for _line in _ROOT_ENV.read_text(encoding="utf-8").splitlines():
        _key, _separator, _value = _line.partition("=")
        if _separator and _key.strip() and not _key.lstrip().startswith("#"):
            os.environ.setdefault(_key.strip(), _value.strip().strip("\"'"))
# The compose path is mounted as /data in Linux containers. On Windows use
# the matching repository data directory for a direct local run.
if os.name == "nt" and os.environ.get("DATABASE_URL", "").endswith("/data/tidurku.db"):
    _local_db = (_ROOT_ENV.parent / "data" / "tidurku.db").as_posix()
    os.environ["DATABASE_URL"] = f"sqlite:///{_local_db}"

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from . import models_registry  # noqa: E402,F401
from .config import settings  # noqa: E402
from .database import SessionLocal  # noqa: E402
from .environment.models import CityLocationCache, NightTemperatureCache  # noqa: E402
from .goals.models import RecommendationCompletion, SleepGoal  # noqa: E402
from .identity.models import User  # noqa: E402
from .reminders.models import ReminderSetting  # noqa: E402
from .security import hash_password  # noqa: E402
from .tracking.models import SleepSession  # noqa: E402


DEMO_ACCOUNT_EMAIL = "demo@tidurku.id"
SEED_ACCOUNT_EMAIL = DEMO_ACCOUNT_EMAIL  # Backward-compatible import name.
BANDUNG_EMAILS = (DEMO_ACCOUNT_EMAIL, *(f"bandung{n:02d}@tidurku.id" for n in range(2, 13)))
JAKARTA_EMAILS = tuple(f"jakarta{n:02d}@tidurku.id" for n in range(1, 7))
SURABAYA_EMAILS = tuple(f"surabaya{n:02d}@tidurku.id" for n in range(1, 7))
DEMO_ACCOUNT_EMAILS = BANDUNG_EMAILS[1:]  # legacy name used by existing callers
# Akun uji bersama lintas aplikasi. Semua akun seed dianggap sudah
# terverifikasi agar skenario auto-linking bisa langsung diuji.
SHARED_TEST_EMAILS = (
    "uji@teduh.example",
    "ujicobasetl@gmail.com",
)
VERIFIED_SEED_EMAILS = frozenset(
    {DEMO_ACCOUNT_EMAIL, *SHARED_TEST_EMAILS, *BANDUNG_EMAILS, *JAKARTA_EMAILS, *SURABAYA_EMAILS}
)
_SEED_NAMESPACE = "https://tidurku.id/seed/v2/"
DEMO_START_DATE = date(2026, 11, 27)
DEMO_END_DATE = date(2026, 12, 10)


def _local_timezone():
    try:
        return ZoneInfo(settings.timezone)
    except ZoneInfoNotFoundError:
        if settings.timezone == "Asia/Jakarta":
            return timezone(timedelta(hours=7))
        raise


def _stable_id(value: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{_SEED_NAMESPACE}{value}"))


def _password(password: str) -> str:
    if not 8 <= len(password.encode("utf-8")) <= 72:
        raise ValueError("SEED_PASSWORD harus berukuran 8-72 byte UTF-8.")
    return password


def _users() -> list[tuple[str, str, str, int, float, float]]:
    users = [(DEMO_ACCOUNT_EMAIL, "Naomi Demo TidurKu", "Bandung", 28, -6.8915, 107.6107)]
    for index, email in enumerate(BANDUNG_EMAILS[1:], start=2):
        city = "Bandung" if index % 2 == 0 else "bandung"
        users.append((email, f"Pengguna Bandung {index:02d}", city, 21 + index % 16, -6.9, 107.6))
    for city, emails in (("Jakarta", JAKARTA_EMAILS), ("Surabaya", SURABAYA_EMAILS)):
        for index, email in enumerate(emails, start=1):
            users.append((email, f"Pengguna {city} {index:02d}", city, 22 + index % 18, None, None))
    users.append(("uji@teduh.example", "Uji Bersama Teduh", "Bandung", 30, -6.9, 107.6))
    users.append(("ujicobasetl@gmail.com", "Uji Coba Set L", "Jakarta", 27, None, None))
    return users


def _get_or_create_user(
    db: Session,
    row: tuple[str, str, str, int, float, float],
    password_hash: str,
) -> User:
    email, name, city, age, lat, lon = row
    email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(id=_stable_id(f"user:{email}"), name=name, email=email,
                    password_hash=password_hash, age=age, city=city, lat=lat, lon=lon)
        db.add(user)
        db.flush()
    else:
        user.name, user.age, user.city = name, age, city
        user.lat, user.lon = lat, lon
        user.password_hash = password_hash
    if email in VERIFIED_SEED_EMAILS and user.email_verified_at is None:
        user.email_verified_at = datetime.now(timezone.utc)
    return user


def _session_values(index: int, day_index: int, wake_date: date) -> dict[str, object]:
    local_timezone = _local_timezone()
    # Durations cover 5.5-8.5 hours; the final three nights are short and late
    # to make debt and late-night recommendations visible in the demo.
    duration_minutes = 330 + ((day_index * 37 + index * 19) % 181)
    if day_index >= 11 and index == 0:
        duration_minutes = 330 + (day_index - 11) * 15
    end_minute = 6 * 60 + 30 + ((day_index + index) % 4) * 15
    start_minute = end_minute - duration_minutes
    start_date = wake_date
    if start_minute < 0:
        start_date -= timedelta(days=1)
        start_minute += 24 * 60
    if index == 0 and day_index >= 9:
        start_date = wake_date
        start_minute = 70 + (day_index - 9) * 5
        duration_minutes = 330
    start_naive = datetime.combine(
        start_date, time(start_minute // 60, start_minute % 60)
    )
    start_at = start_naive.replace(tzinfo=local_timezone)
    end_at = start_at + timedelta(minutes=duration_minutes)
    quality = max(1, min(5, 1 + ((day_index * 2 + index + (duration_minutes // 60)) % 5)))
    return {
        "start_at": start_at,
        "end_at": end_at,
        "quality": quality,
        "stress": ("Rendah", "Sedang", "Tinggi")[(day_index + index) % 3],
        "caffeine": (day_index * 2 + index) % 5,
        "screen_minutes": 15 + ((day_index * 31 + index * 23) % 181),
        "notes": "Seed demo TidurKu" if index == 0 else None,
    }


def _upsert_session(db: Session, user: User, index: int, day_index: int, wake_date: date) -> None:
    session_id = _stable_id(f"session:{user.email}:{wake_date.isoformat()}")
    session = db.get(SleepSession, session_id)
    values = {"user_id": user.id, **_session_values(index, day_index, wake_date)}
    if session is None:
        db.add(SleepSession(id=session_id, **values))
    else:
        for field, value in values.items():
            setattr(session, field, value)


def _upsert_singleton(db: Session, model: type, key: object, values: dict[str, object]) -> None:
    row = db.get(model, key)
    if row is None:
        db.add(model(**values))
    else:
        for field, value in values.items():
            setattr(row, field, value)


def seed_data(db: Session, password: str, today: date | None = None) -> None:
    password = _password(password)
    password_hash = hash_password(password)
    # The demo window is fixed so today's checks and tomorrow's presentation
    # produce identical results regardless of when or where seeding runs.
    del today
    for index, row in enumerate(_users()):
        user = _get_or_create_user(db, row, password_hash)
        if user.email == DEMO_ACCOUNT_EMAIL:
            _upsert_singleton(db, SleepGoal, user.id,
                              {"user_id": user.id, "target_hours": 8.0, "bedtime": "22:30"})
            _upsert_singleton(db, ReminderSetting, user.id,
                              {"user_id": user.id, "enabled": True, "time": "21:30", "is_custom": True})
        for day_index in range((DEMO_END_DATE - DEMO_START_DATE).days + 1):
            wake_date = DEMO_START_DATE + timedelta(days=day_index)
            _upsert_session(db, user, index, day_index, wake_date)

    # Prime demo-city temperature insights so they do not depend on a live
    # Open-Meteo request during a local or offline presentation.
    city_key = "bandung"
    _upsert_singleton(db, CityLocationCache, city_key,
                      {"city_key": city_key, "lat": -6.8915, "lon": 107.6107})
    for day_index in range((DEMO_END_DATE - DEMO_START_DATE).days + 1):
        wake_date = DEMO_START_DATE + timedelta(days=day_index)
        _upsert_singleton(db, NightTemperatureCache, (city_key, wake_date), {
            "city_key": city_key, "date": wake_date,
            "avg_c": round(24.5 + ((day_index * 7) % 13) / 10, 1),
        })

    demo = db.scalar(select(User).where(User.email == DEMO_ACCOUNT_EMAIL))
    if demo is not None:
        # This code is among the expected recommendations from the recent
        # late-night pattern and is keyed to the current local day.
        local_today = datetime.now(_local_timezone()).date()
        for completion_date in {local_today, DEMO_END_DATE}:
            completion_id = (demo.id, "shift_bedtime_earlier", completion_date)
            if db.get(RecommendationCompletion, completion_id) is None:
                db.add(RecommendationCompletion(
                    user_id=demo.id,
                    code="shift_bedtime_earlier",
                    date_local=completion_date,
                ))
    db.commit()


def main() -> None:
    password = os.environ.get("SEED_PASSWORD") or "testingnaomi123"
    db = SessionLocal()
    try:
        from .database import init_db
        init_db()
        seed_data(db, password)
    finally:
        db.close()


if __name__ == "__main__":
    main()
