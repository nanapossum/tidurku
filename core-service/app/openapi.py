from typing import Any

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    code: str
    detail: Any


class DetailErrorResponse(BaseModel):
    detail: str


class FederationErrorDetail(BaseModel):
    code: str
    message: str
    details: Any = None


class FederationErrorResponse(BaseModel):
    error: FederationErrorDetail


ERROR_RESPONSES = {
    400: {
        "model": ErrorResponse,
        "description": "Format atau nilai permintaan tidak dapat diproses.",
        "content": {
            "application/json": {
                "example": {
                    "code": "BAD_REQUEST",
                    "detail": "Permintaan tidak valid.",
                }
            }
        },
    },
    401: {
        "model": ErrorResponse,
        "description": "Autentikasi atau API key tidak valid.",
        "content": {
            "application/json": {
                "example": {
                    "code": "NOT_AUTHENTICATED",
                    "detail": "Autentikasi diperlukan.",
                }
            }
        },
    },
    404: {
        "model": ErrorResponse,
        "description": "Sumber daya tidak ditemukan atau data belum mencukupi.",
        "content": {
            "application/json": {
                "example": {
                    "code": "NOT_FOUND",
                    "detail": "Sumber daya tidak ditemukan.",
                }
            }
        },
    },
    409: {
        "model": ErrorResponse,
        "description": "Konflik dengan data yang sudah ada.",
        "content": {
            "application/json": {
                "example": {
                    "code": "CONFLICT",
                    "detail": "Data bertentangan dengan sumber daya yang ada.",
                }
            }
        },
    },
    422: {
        "model": ErrorResponse,
        "description": "Data permintaan tidak valid.",
        "content": {
            "application/json": {
                "example": {
                    "code": "VALIDATION_ERROR",
                    "detail": {
                        "message": "Data yang dikirim tidak valid.",
                        "fields": [
                            {"field": "field", "message": "Nilai tidak valid."}
                        ],
                    },
                }
            }
        },
    },
}


def _federation_response(description: str, code: str, message: str) -> dict[str, Any]:
    return {
        "model": FederationErrorResponse,
        "description": description,
        "content": {
            "application/json": {
                "example": {
                    "error": {
                        "code": code,
                        "message": message,
                        "details": None,
                    }
                }
            }
        },
    }


def _detail_only_response(description: str, detail: str) -> dict[str, Any]:
    return {
        "model": DetailErrorResponse,
        "description": description,
        "content": {
            "application/json": {
                "example": {"detail": detail},
            }
        },
    }


PASSWORD_RESET_ERROR_RESPONSES = {
    400: _detail_only_response(
        "Kode reset tidak valid, kedaluwarsa, atau sudah dipakai.",
        "Kode reset tidak valid atau sudah kedaluwarsa.",
    ),
    401: _detail_only_response(
        "Permintaan tidak terautentikasi (tidak dipakai endpoint reset).",
        "Autentikasi diperlukan.",
    ),
    404: _detail_only_response(
        "Sumber daya tidak ditemukan.",
        "Sumber daya tidak ditemukan.",
    ),
    409: _detail_only_response(
        "Permintaan bertentangan dengan data yang ada.",
        "Data bertentangan dengan sumber daya yang ada.",
    ),
    422: _detail_only_response(
        "Data permintaan tidak valid.",
        "Data yang dikirim tidak valid.",
    ),
    429: _detail_only_response(
        "Terlalu banyak permintaan atau percobaan.",
        "Terlalu banyak permintaan. Coba lagi nanti.",
    ),
    500: _detail_only_response(
        "Terjadi kesalahan internal.",
        "Terjadi kesalahan internal.",
    ),
}


FEDERATION_ERROR_RESPONSES = {
    400: _federation_response(
        "Badan permintaan tidak valid.",
        "INVALID_REQUEST",
        "Permintaan tidak valid.",
    ),
    401: _federation_response(
        "Token jaminan/token masuk tidak valid atau sudah dipakai ulang.",
        "TOKEN_INVALID",
        "Token tidak valid.",
    ),
    403: _federation_response(
        "Pengguna belum menyetujui tautan ke aplikasi tujuan.",
        "NOT_LINKED",
        "Pengguna belum menautkan aplikasi tujuan.",
    ),
    404: _federation_response(
        "Sumber daya federasi tidak ditemukan.",
        "NOT_FOUND",
        "Sumber daya tidak ditemukan.",
    ),
    409: _federation_response(
        "Konflik penautan akun.",
        "LINK_REQUIRES_PASSWORD",
        "Akun lokal memerlukan kata sandi untuk ditautkan.",
    ),
    422: _federation_response(
        "Data permintaan tidak valid.",
        "VALIDATION_ERROR",
        "Data yang dikirim tidak valid.",
    ),
    429: _federation_response(
        "Terlalu banyak percobaan.",
        "RATE_LIMITED",
        "Terlalu banyak percobaan. Coba lagi nanti.",
    ),
    503: _federation_response(
        "JWKS penerbit tidak dapat diambil.",
        "ISSUER_UNAVAILABLE",
        "Kunci publik penerbit sedang tidak tersedia.",
    ),
}
