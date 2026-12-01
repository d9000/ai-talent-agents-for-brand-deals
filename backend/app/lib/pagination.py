import base64
import binascii

from app.types.errors import AppError


def encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(str(offset).encode()).decode()


def decode_cursor(cursor: str | None) -> int:
    if cursor is None:
        return 0
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        offset = int(raw)
    except (ValueError, UnicodeDecodeError, binascii.Error) as exc:
        raise AppError(
            status_code=400,
            code="VALIDATION_ERROR",
            title="Invalid cursor",
            detail="The pagination cursor is not valid.",
        ) from exc
    if offset < 0:
        raise AppError(
            status_code=400,
            code="VALIDATION_ERROR",
            title="Invalid cursor",
            detail="The pagination cursor is not valid.",
        )
    return offset
