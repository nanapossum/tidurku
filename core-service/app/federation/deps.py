from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from ..database import get_db
from ..errors import FederationError
from ..identity.deps import bearer_scheme
from ..identity.models import User
from ..security import decode_access_token


def get_federation_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None:
        raise FederationError(
            401,
            "TOKEN_INVALID",
            "Autentikasi pengguna diperlukan.",
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError as error:
        raise FederationError(
            401,
            "TOKEN_INVALID",
            "Token masuk tidak valid atau kedaluwarsa.",
        ) from error
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise FederationError(401, "TOKEN_INVALID", "Token masuk tidak valid.")
    user = db.get(User, subject)
    if user is None:
        raise FederationError(401, "TOKEN_INVALID", "Token masuk tidak valid.")
    return user
