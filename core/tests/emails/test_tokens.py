import time

import pytest
from django.contrib.auth import get_user_model
from django.core.signing import TimestampSigner
from django.test import override_settings

from core.emails.tokens import (
    VERIFICATION_SALT,
    generate_verification_token,
    verify_verification_token,
    generate_password_reset_token,
    verify_password_reset_token,
)

User = get_user_model()


@pytest.fixture
def reset_user(db):
    return User.objects.create_user(
        email="reset@example.com",
        password="InitialPass123",
        first_name="Reset",
        last_name="User",
    )


@pytest.mark.django_db
class TestVerificationTokens:
    def test_returns_the_user(self, reset_user):
        token = generate_verification_token(reset_user)
        assert verify_verification_token(token) == reset_user

    def test_does_not_show_the_address(self, reset_user):
        assert reset_user.email not in generate_verification_token(reset_user)

    def test_invalid_returns_none(self):
        assert verify_verification_token("invalid-token") is None

    def test_tampered_returns_none(self, reset_user):
        token = generate_verification_token(reset_user)
        assert verify_verification_token(token[:-5] + "xxxxx") is None

    @override_settings(EMAIL_VERIFICATION_TOKEN_EXPIRY=1)
    def test_expired_returns_none(self, reset_user):
        token = generate_verification_token(reset_user)
        time.sleep(2)
        assert verify_verification_token(token) is None

    def test_unknown_user_returns_none(self, reset_user):
        token = generate_verification_token(reset_user)
        reset_user.delete()
        assert verify_verification_token(token) is None

    def test_rejected_once_the_address_changes(self, reset_user):
        token = generate_verification_token(reset_user)
        reset_user.email = "other@example.com"
        reset_user.save()
        assert verify_verification_token(token) is None

    def test_former_format_without_the_address_is_rejected(self, reset_user):
        token = TimestampSigner(salt=VERIFICATION_SALT).sign(str(reset_user.uuid))
        assert verify_verification_token(token) is None


@pytest.mark.django_db
class TestPasswordResetTokens:
    def test_generate_password_reset_token_returns_string(self, reset_user):
        token = generate_password_reset_token(reset_user)
        assert isinstance(token, str)
        assert len(token) > 0

    def test_verify_password_reset_token_returns_user_uuid(self, reset_user):
        token = generate_password_reset_token(reset_user)
        result = verify_password_reset_token(token)
        assert result == reset_user.uuid

    def test_verify_password_reset_token_invalid_returns_none(self):
        result = verify_password_reset_token("invalid-token")
        assert result is None

    def test_verify_password_reset_token_tampered_returns_none(self, reset_user):
        token = generate_password_reset_token(reset_user)
        tampered_token = token[:-5] + "xxxxx"
        result = verify_password_reset_token(tampered_token)
        assert result is None

    @override_settings(PASSWORD_RESET_TOKEN_EXPIRY=1)
    def test_verify_password_reset_token_expired_returns_none(self, reset_user):
        token = generate_password_reset_token(reset_user)
        time.sleep(2)
        result = verify_password_reset_token(token)
        assert result is None

    def test_token_for_unknown_user_returns_none(self, reset_user):
        token = generate_password_reset_token(reset_user)
        reset_user.delete()
        assert verify_password_reset_token(token) is None

    def test_token_is_single_use_after_password_change(self, reset_user):
        token = generate_password_reset_token(reset_user)
        assert verify_password_reset_token(token) == reset_user.uuid

        # Completing the reset (or any password change) must invalidate the token.
        reset_user.set_password("BrandNewPass456")
        reset_user.save(update_fields=["password"])

        assert verify_password_reset_token(token) is None


@pytest.mark.django_db
class TestTokenSeparation:
    def test_verification_token_not_valid_for_password_reset(self, reset_user):
        token = generate_verification_token(reset_user)
        result = verify_password_reset_token(token)
        assert result is None

    def test_password_reset_token_not_valid_for_verification(self, reset_user):
        token = generate_password_reset_token(reset_user)
        result = verify_verification_token(token)
        assert result is None
