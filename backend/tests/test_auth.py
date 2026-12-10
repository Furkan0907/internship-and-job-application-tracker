import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from auth import AuthError, TokenValidator

TENANT = "11111111-1111-1111-1111-111111111111"
CLIENT_ID = "22222222-2222-2222-2222-222222222222"
ISSUER = f"https://login.microsoftonline.com/{TENANT}/v2.0"

SIGNING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJwks:
    """Stands in for PyJWKClient: always returns our test public key."""

    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=SIGNING_KEY.public_key())


def make_token(key=SIGNING_KEY, **overrides):
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": CLIENT_ID,
        "oid": "user-oid-1",
        "scp": "access_as_user",
        "iat": now,
        "nbf": now,
        "exp": now + 3600,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test"})


@pytest.fixture
def validator():
    return TokenValidator(TENANT, CLIENT_ID, jwks_client=FakeJwks())


def test_valid_token_returns_user_id(validator):
    assert validator.user_id(f"Bearer {make_token()}") == "user-oid-1"


def test_audience_may_be_the_app_id_uri(validator):
    assert validator.user_id(f"Bearer {make_token(aud=f'api://{CLIENT_ID}')}") == "user-oid-1"


@pytest.mark.parametrize("header", [None, "", "Bearer", "Basic abc", "Bearer not-a-jwt"])
def test_missing_or_malformed_header_is_rejected(validator, header):
    with pytest.raises(AuthError):
        validator.user_id(header)


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": int(time.time()) - 600},  # expired
        {"nbf": int(time.time()) + 600},  # not valid yet
        {"aud": "33333333-3333-3333-3333-333333333333"},  # token for another API
        {"iss": f"https://sts.windows.net/{TENANT}/"},  # v1 token
        {"iss": "https://login.microsoftonline.com/other-tenant/v2.0"},
        {"scp": "User.Read"},  # scope missing
        {"scp": None},
        {"oid": None},
        {"exp": None},
    ],
)
def test_invalid_claims_are_rejected(validator, overrides):
    with pytest.raises(AuthError):
        validator.user_id(f"Bearer {make_token(**overrides)}")


def test_token_signed_by_another_key_is_rejected(validator):
    with pytest.raises(AuthError):
        validator.user_id(f"Bearer {make_token(key=OTHER_KEY)}")


def test_scope_among_several_is_accepted(validator):
    token = make_token(scp="openid access_as_user profile")
    assert validator.user_id(f"Bearer {token}") == "user-oid-1"


def test_unsigned_token_is_rejected(validator):
    token = jwt.encode(
        {"iss": ISSUER, "aud": CLIENT_ID, "oid": "x", "scp": "access_as_user",
         "exp": int(time.time()) + 60},
        key=None, algorithm="none",
    )
    with pytest.raises(AuthError):
        validator.user_id(f"Bearer {token}")
