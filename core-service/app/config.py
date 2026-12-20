from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=False,
    )

    service_name: str = "tidurku"
    database_url: str = "sqlite:////data/tidurku.db"
    jwt_secret: str
    jwt_expire_minutes: int = 120
    api_keys: str = ""
    timezone: str = "Asia/Jakarta"
    jwt_algorithm: str = "HS256"
    aggregate_min_users: int = 5
    healthify_base_url: str = "https://healthify.stei.site/api"
    healthify_api_key: str = ""
    teduh_base_url: str = "https://teduh.stei.site/api"
    teduh_api_key: str = ""

    # Federasi akun bersama (EdDSA/Ed25519).
    federation_ed25519_private_key: str = ""
    federation_key_id: str = ""
    federation_previous_jwks: str = ""
    federation_key_file: str = "/data/federation_ed25519.pem"
    federation_token_ttl_seconds: int = 120
    federation_jwks_ttl_seconds: int = 600
    federation_jti_ttl_seconds: int = 300

    # Verifikasi email.
    environment: str = "development"
    node_env: str = ""
    frontend_base_url: str = "https://nomtan.stei.fun"
    resend_api_key: str = ""
    email_from: str = "TidurKu <no-reply@tidurku.id>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True

    @property
    def is_production(self) -> bool:
        production_names = {"production", "prod"}
        return (
            self.environment.strip().lower() in production_names
            or self.node_env.strip().lower() in production_names
        )

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("JWT_SECRET wajib diisi.")
        if len(value) < 32:
            raise ValueError("JWT_SECRET harus memiliki minimal 32 karakter.")
        if "GANTI" in value.upper():
            raise ValueError("JWT_SECRET tidak boleh mengandung kata GANTI.")
        return value


settings = Settings()


FEDERATION_ISSUERS = ("teduh", "healthify")


def issuer_base_url(issuer: str) -> str:
    """Alamat dasar API penerbit federasi (tanpa slash akhir)."""
    if issuer == "teduh":
        return settings.teduh_base_url.rstrip("/")
    if issuer == "healthify":
        return settings.healthify_base_url.rstrip("/")
    raise ValueError(f"Penerbit federasi tidak dikenal: {issuer}")


def parse_api_keys() -> dict[str, str]:
    """Parse API_KEYS dalam format nama:key,nama2:key2."""
    parsed: dict[str, str] = {}
    for entry in settings.api_keys.split(","):
        entry = entry.strip()
        if not entry:
            continue
        name, separator, key = entry.partition(":")
        name, key = name.strip(), key.strip()
        if not separator or not name or not key:
            raise ValueError("API_KEYS harus memakai format nama:key.")
        parsed[name] = key
    return parsed
