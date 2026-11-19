import pytest

from app.core.security import create_admin_token, decode_access_token, verify_admin_credentials
from app.core.config import get_settings

settings = get_settings()


def test_admin_credentials():
    assert verify_admin_credentials(settings.admin_email, settings.admin_password)
    assert not verify_admin_credentials(settings.admin_email, "wrong")
    assert not verify_admin_credentials("other@x.com", settings.admin_password)


def test_admin_jwt_roundtrip():
    token = create_admin_token()
    payload = decode_access_token(token)
    assert payload["role"] == "admin"
    assert payload["sub"] == "admin"


def test_jwt_invalid():
    with pytest.raises(ValueError):
        decode_access_token("invalid.token.value")
