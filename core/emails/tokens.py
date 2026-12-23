from typing import TYPE_CHECKING
from uuid import UUID

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.utils.crypto import constant_time_compare, salted_hmac

if TYPE_CHECKING:
    from core.models import User

VERIFICATION_SALT = "email-verification"
PASSWORD_RESET_SALT = "password-reset"  # nosec B105
_PASSWORD_MARKER_SALT = "core.emails.tokens.password-reset-marker"  # nosec B105
_EMAIL_MARKER_SALT = "core.emails.tokens.verification-marker"


def _email_marker(user: "User") -> str:
    """A fingerprint of the address the link is sent to, without showing it in the URL."""
    return salted_hmac(_EMAIL_MARKER_SALT, user.email).hexdigest()[:32]


def generate_verification_token(user: "User") -> str:
    signer = TimestampSigner(salt=VERIFICATION_SALT)
    return signer.sign(f"{user.uuid}:{_email_marker(user)}")


def verify_verification_token(token: str) -> "User | None":
    """The user whose current address the token was sent to, or None.

    A link proves access to the address it was sent to, and to no other: once
    the account's address changes, it is rejected.
    """
    signer = TimestampSigner(salt=VERIFICATION_SALT)
    max_age = getattr(settings, "EMAIL_VERIFICATION_TOKEN_EXPIRY", 86400)
    try:
        value = signer.unsign(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None

    user_uuid_str, _separator, marker = value.partition(":")
    try:
        user_uuid = UUID(user_uuid_str)
    except ValueError:
        return None

    user = get_user_model().objects.filter(uuid=user_uuid).first()
    if user is None or not constant_time_compare(marker, _email_marker(user)):
        return None
    return user


def _password_marker(user: "User") -> str:
    """A short, non-reversible fingerprint of the user's current password hash.

    Embedding it in the reset token makes the token effectively single-use:
    once the password changes — including by completing the reset itself — the
    marker no longer matches and the old token is rejected. This mirrors what
    Django's built-in ``PasswordResetTokenGenerator`` achieves.
    """
    return salted_hmac(_PASSWORD_MARKER_SALT, user.password).hexdigest()[:32]


def generate_password_reset_token(user: "User") -> str:
    signer = TimestampSigner(salt=PASSWORD_RESET_SALT)
    return signer.sign(f"{user.uuid}:{_password_marker(user)}")


def verify_password_reset_token(token: str) -> UUID | None:
    signer = TimestampSigner(salt=PASSWORD_RESET_SALT)
    max_age = getattr(settings, "PASSWORD_RESET_TOKEN_EXPIRY", 3600)
    try:
        value = signer.unsign(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None

    user_uuid_str, separator, marker = value.partition(":")
    if not separator or not marker:
        return None
    try:
        user_uuid = UUID(user_uuid_str)
    except ValueError:
        return None

    user_model = get_user_model()
    user = user_model.objects.filter(uuid=user_uuid).first()
    if user is None:
        return None
    # Reject the token if the password has changed since it was issued.
    if not constant_time_compare(marker, _password_marker(user)):
        return None
    return user_uuid
