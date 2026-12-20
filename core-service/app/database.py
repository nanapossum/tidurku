from collections.abc import Generator
from datetime import datetime, timezone as datetime_timezone
from typing import Any

from sqlalchemy import DateTime, Engine, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from .config import settings


# SQLite memerlukan konfigurasi khusus untuk koneksi
# yang digunakan oleh FastAPI.
connect_args = {}

if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}


engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
)


def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
    finally:
        cursor.close()


def configure_sqlite_engine(target_engine: Engine) -> None:
    if (
        target_engine.dialect.name == "sqlite"
        and not event.contains(target_engine, "connect", _set_sqlite_pragmas)
    ):
        event.listen(target_engine, "connect", _set_sqlite_pragmas)


configure_sqlite_engine(engine)


class Base(DeclarativeBase):
    pass


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class UTCDateTime(TypeDecorator[datetime]):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(
        self, value: datetime | None, _dialect: Any
    ) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=datetime_timezone.utc)
        return value.astimezone(datetime_timezone.utc)

    def process_result_value(
        self, value: datetime | None, _dialect: Any
    ) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=datetime_timezone.utc)
        return value.astimezone(datetime_timezone.utc)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _add_missing_nullable_columns(target_engine: Engine) -> None:
    """Tambahkan kolom nullable baru pada database lama tanpa Alembic.

    ``create_all`` tidak mengubah tabel yang sudah ada, sehingga kolom seperti
    ``users.lat``/``users.lon``/``users.teduh_user_id`` perlu ditambahkan
    manual. Kolom nullable ditambahkan seperti biasa; kolom consent non-null
    memakai server default agar baris lama tetap valid saat migrasi SQLite.
    """
    inspector = inspect(target_engine)
    existing_tables = set(inspector.get_table_names())
    with target_engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            existing_columns = {
                column["name"] for column in inspector.get_columns(table.name)
            }
            for column in table.columns:
                if column.name in existing_columns or not column.nullable:
                    continue
                column_type = column.type.compile(dialect=target_engine.dialect)
                connection.execute(
                    text(
                        f'ALTER TABLE "{table.name}" '
                        f'ADD COLUMN "{column.name}" {column_type}'
                    )
                )

    # SQLite requires a server-side default when adding a NOT NULL column to
    # a populated table. Existing accounts retain their data and start with
    # sharing enabled as specified by the model default.
    if "users" in existing_tables:
        user_columns = {column["name"] for column in inspect(target_engine).get_columns("users")}
        if "share_sleep_data" not in user_columns:
            with target_engine.begin() as connection:
                connection.execute(text(
                    'ALTER TABLE "users" ADD COLUMN "share_sleep_data" BOOLEAN NOT NULL DEFAULT 1'
                ))


def init_db(target_engine: Engine = engine) -> None:
    # Impor di dalam fungsi menghindari siklus impor: model membutuhkan Base
    # dari modul ini, sedangkan init_db harus mengenali seluruh tabel.
    from . import models_registry  # noqa: F401

    Base.metadata.create_all(bind=target_engine)
    _add_missing_nullable_columns(target_engine)


def check_database_connection() -> bool:
    """Memastikan database dapat menerima query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
