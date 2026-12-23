from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from django.utils.translation import gettext as _

import core.models
from core.emails.tokens import generate_verification_token

User: type[core.models.User] = get_user_model()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="verify_view@example.com",
        password="testpass123",
        first_name="Verify",
        last_name="View",
        is_verified=False,
    )


@pytest.fixture
def client():
    return Client()


@pytest.mark.django_db
class TestEmailVerifyView:
    def test_valid_token_verifies_user(self, client, user):
        token = generate_verification_token(user)

        response = client.get(reverse("email_verify", kwargs={"token": token}))

        assert response.status_code == 302
        assert response.url == reverse("email_verify_success")

        user.refresh_from_db()
        assert user.is_verified is True

    def test_invalid_token_redirects_to_error(self, client, user):
        response = client.get(reverse("email_verify", kwargs={"token": "invalid-token"}))

        assert response.status_code == 302
        assert response.url == reverse("email_verify_error")

        user.refresh_from_db()
        assert user.is_verified is False

    def test_already_verified_user_still_succeeds(self, client, user):
        user.is_verified = True
        user.save()

        token = generate_verification_token(user)
        response = client.get(reverse("email_verify", kwargs={"token": token}))

        assert response.status_code == 302
        assert response.url == reverse("email_verify_success")

    def test_link_sent_to_the_former_address_does_not_verify_the_new_one(self, client, user):
        token = generate_verification_token(user)
        client.force_login(user)
        with patch("core.views.profile_edit.send_verification_email"):
            client.post(
                reverse("profile_edit"),
                {
                    "email": "someone.else@example.com",
                    "first_name": "Verify",
                    "last_name": "View",
                    "postal_code": "13007",
                    # Asked for when the address changes.
                    "email_password": "testpass123",
                },
            )
        user.refresh_from_db()
        assert user.email == "someone.else@example.com"

        response = client.get(reverse("email_verify", kwargs={"token": token}))

        assert response.url == reverse("email_verify_error")
        user.refresh_from_db()
        assert user.is_verified is False

    def test_nonexistent_user_redirects_to_error(self, client, user):
        token = generate_verification_token(user)
        user.delete()
        response = client.get(reverse("email_verify", kwargs={"token": token}))

        assert response.status_code == 302
        assert response.url == reverse("email_verify_error")


@pytest.mark.django_db
class TestEmailVerifySuccessView:
    def test_renders_success_page(self, client):
        response = client.get(reverse("email_verify_success"))

        assert response.status_code == 200
        assert (
            _("Your email address has been verified successfully.").lower()
            in response.content.decode().lower()
        )


@pytest.mark.django_db
class TestEmailVerifyErrorView:
    def test_renders_error_page(self, client):
        response = client.get(reverse("email_verify_error"))

        assert response.status_code == 200
        assert (
            _("The verification link is invalid or has expired.").lower()
            in response.content.decode().lower()
        )
