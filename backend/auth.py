"""Validation of Microsoft Entra ID access tokens (v2) sent by the front end."""

import jwt

REQUIRED_SCOPE = "access_as_user"


class AuthError(Exception):
    """The request has no valid token. Maps to HTTP 401."""


class TokenValidator:
    def __init__(self, tenant_id: str, client_id: str, jwks_client=None, leeway: int = 60):
        self.issuer = f"https://login.microsoftonline.com/{tenant_id}/v2.0"
        # v2 tokens carry the client id as audience; accept the App ID URI form as well.
        self.audiences = [client_id, f"api://{client_id}"]
        self.leeway = leeway
        # PyJWKClient caches the signing keys, so Entra is not called on every request.
        self.jwks = jwks_client or jwt.PyJWKClient(
            f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys",
            cache_keys=True,
            lifespan=3600,
        )

    def user_id(self, authorization_header: str | None) -> str:
        """Validate the bearer token and return the user's Entra object id (oid)."""
        if not authorization_header:
            raise AuthError("Missing Authorization header")
        scheme, _, token = authorization_header.partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise AuthError("Expected a Bearer token")

        try:
            signing_key = self.jwks.get_signing_key_from_jwt(token.strip()).key
            claims = jwt.decode(
                token.strip(),
                signing_key,
                algorithms=["RS256"],
                audience=self.audiences,
                issuer=self.issuer,
                leeway=self.leeway,
                options={"require": ["exp", "iss", "aud"]},
            )
        except jwt.PyJWTError as exc:
            raise AuthError(f"Invalid token: {type(exc).__name__}") from exc

        if REQUIRED_SCOPE not in str(claims.get("scp", "")).split():
            raise AuthError("Token is missing the required scope")
        oid = claims.get("oid")
        if not oid:
            raise AuthError("Token has no oid claim")
        return oid
