from starlette.responses import Response

from app.config import Settings
from app.lib.auth_cookies import (
    PRODUCTION_SESSION_COOKIE,
    SESSION_COOKIE,
    clear_session_cookie,
    session_cookie_name,
    set_session_cookie,
)
from app.lib.auth_tokens import hash_session_token, new_csrf_token, new_session_token


def test_session_and_csrf_tokens_are_unique() -> None:
    first = new_session_token()
    second = new_session_token()

    assert first != second
    assert len(first) >= 40
    assert len(new_csrf_token()) >= 40


def test_session_token_hash_is_stable_and_one_way() -> None:
    token = "example-session-token"

    assert hash_session_token(token) == hash_session_token(token)
    assert len(hash_session_token(token)) == 64
    assert hash_session_token(token) != hash_session_token("different")


def test_session_cookie_name_switches_for_production() -> None:
    development = Settings(_env_file=None, app_env="development")
    production = Settings(_env_file=None, app_env="production")

    assert session_cookie_name(development) == SESSION_COOKIE
    assert session_cookie_name(production) == PRODUCTION_SESSION_COOKIE


def test_set_session_cookie_flags() -> None:
    settings = Settings(_env_file=None, app_env="production", session_absolute_hours=24)
    response = Response()

    set_session_cookie(response, "secret-token", settings)
    header = response.headers["set-cookie"].lower()

    assert f"{PRODUCTION_SESSION_COOKIE.lower()}=secret-token" in header
    assert "httponly" in header
    assert "secure" in header
    assert "samesite=lax" in header
    assert "path=/" in header
    assert "max-age=86400" in header


def test_clear_session_cookie_expires_it() -> None:
    settings = Settings(_env_file=None, app_env="development")
    response = Response()

    clear_session_cookie(response, settings)
    header = response.headers["set-cookie"].lower()

    assert f"{SESSION_COOKIE.lower()}=" in header
    assert "max-age=0" in header
