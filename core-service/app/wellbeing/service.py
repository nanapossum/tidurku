"""Per-user wellbeing aggregation and cautious cross-app sleep insights."""

import asyncio
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from ..analysis.schemas import WeeklySummaryOut
from ..analysis.service import get_patterns, get_weekly_summary, score_sessions
from ..config import settings
from ..environment.service import NOT_CONFIGURED_RISK
from ..goals.service import get_goal
from ..identity.models import User
from ..integrations.client import HealthifyClient, TeduhClient
from ..integrations.service import clear_healthify_link, clear_teduh_link
from ..tracking import repository


def sleep_summary(db: Session, user: User) -> dict[str, Any]:
    local_timezone = ZoneInfo(settings.timezone)
    today = datetime.now(local_timezone).date()
    latest_sessions = repository.list_by_wake_date(db, user.id, None, None, limit=1)
    week_sessions = repository.list_by_wake_date(
        db, user.id, today - timedelta(days=6), today
    )
    goal_hours = get_goal(db, user).target_hours
    average_hours = (
        sum((item.end_at - item.start_at).total_seconds() / 3600 for item in week_sessions)
        / len(week_sessions)
        if week_sessions
        else None
    )
    latest = latest_sessions[0] if latest_sessions else None
    latest_score = score_sessions(db, user, [latest]).get(latest.id) if latest else None
    latest_payload = None
    if latest is not None:
        duration_hours = (latest.end_at - latest.start_at).total_seconds() / 3600
        latest_payload = {
            "date": latest.end_at.astimezone(local_timezone).date(),
            "durationHours": round(duration_hours, 2),
            "quality": latest.quality,
            "score": latest_score,
        }
    patterns = get_patterns(db, user)
    weekly = WeeklySummaryOut.model_validate(get_weekly_summary(db, user)).model_dump(by_alias=True)
    return {
        **weekly,
        "latestSleepScore": latest_score,
        "averageDurationHours7d": round(average_hours, 2) if average_hours is not None else None,
        "goalHours": goal_hours,
        "sleepDurationDeltaHours": (
            round(average_hours - goal_hours, 2) if average_hours is not None else None
        ),
        "latestSession": latest_payload,
        "patterns": [pattern.type for pattern in patterns["patterns"]],
        "patternsAvailable": patterns["patterns_available"],
    }


# Teduh memakai beberapa bentuk nama kunci antar versi API. UI dan analisis
# memakai kunci kanonis di bawah, sementara kunci asli tetap dipertahankan.
_TEDUH_ALIASES: dict[str, tuple[str, ...]] = {
    "averageMood7d": (
        "averageMood7d",
        "averageMood7Days",
        "average_mood_7d",
        "mood_average",
        "averageMood",
        "mood",
    ),
    "who5Score": (
        "who5Score",
        "latestWho5Score",
        "who5_score",
        "wellbeing_score",
        "wellbeingScore",
    ),
    "dominantEmotion": (
        "dominantEmotion",
        "dominant_emotion",
        "dominant_mood",
        "dominantMood",
    ),
}


def _normalize_teduh_summary(data: dict[str, Any]) -> dict[str, Any]:
    """Tambahkan kunci kanonis agar bentuk respons Teduh yang berbeda tetap terbaca."""
    normalized = dict(data)
    for canonical, aliases in _TEDUH_ALIASES.items():
        if normalized.get(canonical) is not None:
            continue
        for alias in aliases:
            value = normalized.get(alias)
            if value is not None:
                normalized[canonical] = value
                break
    return normalized


async def _teduh_personal(
    db: Session, user: User, client: TeduhClient
) -> dict[str, Any]:
    if not user.teduh_user_id:
        return {"status": "not_linked", "data": None}
    summary = await client.get_user_wellbeing_summary(user.teduh_user_id)
    if summary.get("status") == "consent_revoked":
        clear_teduh_link(db, user)
        return {"status": "consent_revoked", "data": None}
    status = summary.get("status")
    if status != "ok":
        return {"status": "unavailable", "data": None}
    summary_data = {key: value for key, value in summary.items() if key != "status"}
    nested_data = summary_data.pop("data", None)
    if isinstance(nested_data, dict):
        summary_data = {**nested_data, **summary_data}
    return {
        "status": "ok",
        "data": _normalize_teduh_summary(summary_data),
    }


async def _healthify_personal(
    db: Session, user: User, client: HealthifyClient
) -> dict[str, Any]:
    if not user.healthify_token:
        return {"status": "not_linked", "medicines": [], "readiness": {}}
    medicines, readiness = await asyncio.gather(
        client.get_user_medicines(user.healthify_token),
        client.get_user_readiness(user.healthify_token),
    )
    if medicines.get("status") == "token_expired" or readiness.get("status") == "token_expired":
        clear_healthify_link(db, user)
    statuses = {medicines.get("status"), readiness.get("status")}
    status = (
        "token_expired" if "token_expired" in statuses
        else "unavailable" if "unavailable" in statuses
        else "ok"
    )
    medicine_items = _items(medicines, "medicines")
    readiness_data = {
        key: value for key, value in readiness.items() if key != "status"
    }
    if isinstance(readiness_data.get("readiness"), list):
        readiness_data["items"] = readiness_data["readiness"]
    return {"status": status, "medicines": medicine_items, "readiness": readiness_data}


def _first(mapping: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = mapping.get(key)
        if value is not None:
            return value
    return None


def _items(payload: Any, *keys: str) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in (*keys, "items", "data", "results"):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
        if isinstance(value, dict):
            nested = _items(value, *keys)
            if nested:
                return nested
    return []


_MEDICINE_EFFECTS = {
    "diphenhydramine": "antihistamin ini dapat menyebabkan kantuk; amati apakah skor atau durasi tidur ikut berubah.",
    "chlorpheniramine": "antihistamin ini dapat menyebabkan kantuk; amati apakah skor atau durasi tidur ikut berubah.",
    "ctm": "antihistamin ini dapat menyebabkan kantuk; amati apakah skor atau durasi tidur ikut berubah.",
    "cetirizine": "sebagian orang merasa mengantuk setelah menggunakannya; amati pola tidur pribadi.",
    "melatonin": "produk ini berkaitan dengan rasa kantuk; waktu penggunaan dapat bertepatan dengan perubahan pola tidur.",
    "prednisone": "kortikosteroid ini dapat mengganggu tidur pada sebagian orang; perhatikan perubahan tidur setelah pemakaian.",
    "dexamethasone": "kortikosteroid ini dapat mengganggu tidur pada sebagian orang; perhatikan perubahan tidur setelah pemakaian.",
}


def build_sleep_impacts(
    sleep: dict[str, Any],
    teduh: dict[str, Any],
    healthify: dict[str, Any],
    weather: dict[str, Any],
) -> list[dict[str, str]]:
    impacts: list[dict[str, str]] = []
    medicines = _items(healthify.get("medicines"), "medicines")
    other_medicines: list[str] = []
    for medicine in medicines:
        is_active = _first(medicine, "is_active", "isActive", "active")
        medicine_status = _first(medicine, "status", "state")
        if is_active is False or (
            isinstance(medicine_status, str)
            and medicine_status.casefold() in {"inactive", "stopped", "discontinued", "deleted"}
        ):
            continue
        name = _first(medicine, "name", "medicine_name", "medicineName", "drug_name")
        if not isinstance(name, str) or not name.strip():
            continue
        normalized = name.casefold()
        effect = next((text for key, text in _MEDICINE_EFFECTS.items() if key in normalized), None)
        sleep_context = (
            f" Rata-rata tidur 7 hari {sleep['averageDurationHours7d']} jam dibanding target {sleep['goalHours']} jam; "
            f"skor tidur terbaru {sleep['latestSleepScore']}."
            if sleep.get("averageDurationHours7d") is not None and sleep.get("latestSleepScore") is not None
            else " Riwayat tidur belum cukup untuk membandingkan pola."
        )
        if effect:
            message = f"{name}: {effect}{sleep_context} Ini pengamatan umum, bukan penilaian interaksi atau saran mengubah obat."
            impacts.append({
                "source": "healthify",
                "severity": "warning",
                "title": f"Obat dan tidur: {name}",
                "description": message,
            })
        else:
            other_medicines.append(name)

    if other_medicines:
        names = ", ".join(dict.fromkeys(other_medicines))
        sleep_summary = (
            f"Rata-rata tidur 7 hari {sleep['averageDurationHours7d']} jam dari target {sleep['goalHours']} jam; "
            f"skor tidur terbaru {sleep['latestSleepScore']}."
            if sleep.get("averageDurationHours7d") is not None and sleep.get("latestSleepScore") is not None
            else "Catatan tidur belum tersedia untuk periode yang sama."
        )
        impacts.append({
            "source": "healthify",
            "severity": "info",
            "title": "Catatan obat dan tidur",
            "description": f"Lemari obat Healthify: {names}. {sleep_summary}",
        })

    if teduh.get("status") == "ok":
        mood = _first(
            teduh,
            "averageMood7d",
            "averageMood7Days",
            "average_mood_7d",
            "mood_average",
            "averageMood",
            "mood",
        )
        emotion = _first(
            teduh,
            "dominantEmotion",
            "dominant_emotion",
            "dominant_mood",
            "dominantMood",
        )
        who5 = _first(
            teduh,
            "who5Score",
            "latestWho5Score",
            "who5_score",
            "wellbeing_score",
            "wellbeingScore",
        )
        details = []
        if mood is not None:
            details.append(f"rata-rata mood 7 hari {mood}")
        if emotion is not None:
            details.append(f"emosi dominan {emotion}")
        if who5 is not None:
            details.append(f"skor WHO-5 {who5}")
        pattern_text = ", ".join(sleep.get("patterns") or []) or "belum tampak pola konsistensi khusus"
        sleep_text = (
            f"TidurKu mencatat skor terbaru {sleep.get('latestSleepScore')} dan rata-rata durasi "
            f"{sleep.get('averageDurationHours7d')} jam; pola tidur: {pattern_text}."
        )
        mood_text = ", ".join(details) if details else "ringkasan mood/WHO-5 belum memuat metrik yang dikenali"
        relation = ""
        if isinstance(mood, (int, float)) and not isinstance(mood, bool):
            relation = (
                " Nilai mood yang lebih rendah tercatat bersamaan dengan ringkasan tidur ini; "
                "amati apakah perubahan mood dan tidur bergerak bersama dari waktu ke waktu."
                if mood <= 2.5
                else " Amati perubahan mood dan tidur bersama dari waktu ke waktu."
            )
        if isinstance(who5, (int, float)) and not isinstance(who5, bool):
            low_who5 = who5 <= (12 if who5 <= 25 else 50)
            relation += (
                " Skor WHO-5 yang rendah muncul bersama catatan tidur ini; "
                "pertimbangkan untuk memantau keduanya dan mencari dukungan bila dibutuhkan."
                if low_who5
                else " Catatan WHO-5 dan tidur dapat dibandingkan lagi pada periode berikutnya."
            )
        low_mood = isinstance(mood, (int, float)) and not isinstance(mood, bool) and mood <= 2.5
        low_who5 = isinstance(who5, (int, float)) and not isinstance(who5, bool) and who5 <= (12 if who5 <= 25 else 50)
        positive_who5 = isinstance(who5, (int, float)) and not isinstance(who5, bool) and not low_who5
        impacts.append({
            "source": "teduh",
            "severity": "warning" if low_mood or low_who5 else "positive" if positive_who5 else "info",
            "title": "Mood, WHO-5, dan pola tidur",
            "description": f"Teduh melaporkan {mood_text}. {sleep_text}{relation} Data beriringan ini menunjukkan konteks, bukan sebab-akibat.",
        })

    if weather.get("status") == "ok":
        level = weather.get("risk_level")
        rainy_days = weather.get("rainy_days")
        score = sleep.get("latestSleepScore")
        duration = sleep.get("averageDurationHours7d")
        context = (
            f" Riwayat tidurmu: skor terbaru {score} dan rata-rata durasi 7 hari {duration} jam."
            if score is not None and duration is not None else ""
        )
        warning_weather = (isinstance(rainy_days, (int, float)) and rainy_days >= 3) or (
            isinstance(level, str) and level.casefold() in {"tinggi", "high", "sangat tinggi", "severe"}
        )
        impacts.append({
            "source": "weather",
            "severity": "warning" if warning_weather else "info",
            "title": "Cuaca lokasi dan kenyamanan tidur",
            "description": f"Risiko lokasi Healthify berada pada level {level or 'belum diketahui'} dengan {rainy_days if rainy_days is not None else 'data yang belum tersedia'} hari hujan.{context} Periksa kondisi kamar; prakiraan luar tidak selalu mencerminkan suhu kamar.",
        })
    return impacts


async def get_wellbeing(
    db: Session,
    user: User,
    teduh_client: TeduhClient,
    healthify_client: HealthifyClient,
) -> dict[str, object]:
    async def get_sleep() -> dict[str, Any]:
        return sleep_summary(db, user)

    async def get_weather() -> dict[str, Any]:
        if user.lat is None or user.lon is None:
            return {**NOT_CONFIGURED_RISK}
        return await healthify_client.get_location_risk(user.lat, user.lon)

    sleep, teduh, healthify, weather, aggregate = await asyncio.gather(
        get_sleep(),
        _teduh_personal(db, user, teduh_client),
        _healthify_personal(db, user, healthify_client),
        get_weather(),
        teduh_client.get_aggregate_wellbeing_index(),
    )
    weather_status = weather.get("status")
    if user.lat is None or user.lon is None:
        weather_status = "missing_location"
    weather_data = None if weather_status != "ok" else {
        "riskScore": weather.get("risk_score"),
        "riskLevel": weather.get("risk_level"),
        "humidDays": weather.get("humid_days"),
        "rainyDays": weather.get("rainy_days"),
        "horizonDays": weather.get("horizon_days"),
    }
    return {
        "tidurku": sleep,
        "teduh": teduh,
        "teduhAggregate": aggregate,
        "healthify": healthify,
        "weatherRisk": {"status": weather_status, "data": weather_data},
        "sleepImpacts": build_sleep_impacts(
            sleep,
            {"status": teduh.get("status"), **(teduh.get("data") or {})},
            healthify,
            weather,
        ),
        # Keep prior response keys available during mobile client migration.
        "sleep": sleep,
        "teduhPersonal": (
            {"status": "ok", **(teduh.get("data") or {})}
            if teduh.get("status") == "ok"
            else {
                "status": "not_configured"
                if teduh.get("status") == "not_linked"
                else teduh["status"]
            }
        ),
    }
