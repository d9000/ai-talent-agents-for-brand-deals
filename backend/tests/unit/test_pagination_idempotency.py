import pytest

from app.lib.idempotency import request_hash
from app.lib.pagination import decode_cursor, encode_cursor
from app.types.errors import AppError


def test_cursor_round_trip() -> None:
    assert decode_cursor(None) == 0
    assert decode_cursor(encode_cursor(0)) == 0
    assert decode_cursor(encode_cursor(125)) == 125


@pytest.mark.parametrize("cursor", ["!!!", "not-base64", "LTE="])
def test_invalid_cursor_is_rejected(cursor: str) -> None:
    with pytest.raises(AppError) as caught:
        decode_cursor(cursor)

    assert caught.value.code == "VALIDATION_ERROR"
    assert caught.value.status_code == 400


def test_request_hash_is_order_independent_and_payload_sensitive() -> None:
    first = {"brand_name": "Hidra", "message": "hello", "creator_id": "lucia"}
    second = {"creator_id": "lucia", "message": "hello", "brand_name": "Hidra"}

    assert request_hash(first) == request_hash(second)
    assert request_hash(first) != request_hash({**first, "message": "different"})
