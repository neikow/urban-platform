"""What remains of an account once it is deleted."""

from datetime import timedelta
from importlib import import_module

import pytest
from django.apps import apps
from django.core.files.base import ContentFile
from django.utils import timezone
from wagtail.users.models import UserProfile

from core.emails.tasks import anonymize_old_email_events
from core.models import City, CityDistrict, CityNeighborhood, EmailEvent, EmailEventType, User
from legal.models import CodeOfConductConsent

ADDRESS = "marie@example.com"


@pytest.fixture
def marie(db, give_code_of_conduct_consent) -> User:
    district = CityDistrict.objects.create(name="7e", city=City.objects.create(name="Marseille"))
    user = User.objects.create_user(
        email=ADDRESS,
        password="Password123",
        postal_code="13007",
        neighborhood=CityNeighborhood.objects.create(name="Endoume", district=district),
    )
    give_code_of_conduct_consent(user)
    CodeOfConductConsent.objects.update(consent_ip="8.8.8.8")
    EmailEvent.objects.create(
        user=user,
        event_type=EmailEventType.VERIFICATION,
        recipient_email=ADDRESS,
        error_message=f"{ADDRESS} refused",
    )
    return user


def assert_forgotten(event: EmailEvent) -> None:
    assert (event.recipient_email, event.error_message) == ("", "")


def test_deleting_the_account(marie):
    marie.soft_delete()

    user = User.objects.with_deleted().get(pk=marie.pk)
    assert user.neighborhood is None
    assert user.postal_code == "13007"
    assert_forgotten(EmailEvent.objects.get())
    assert CodeOfConductConsent.objects.get(user=user).consent_ip is None


def test_the_avatar_is_deleted(marie, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    profile = UserProfile.objects.create(user=marie)
    profile.avatar.save("marie.png", ContentFile(b"image"))

    marie.soft_delete()

    assert not UserProfile.objects.exists()
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]


def test_deleting_the_user_in_the_admin(marie):
    marie.delete()

    assert_forgotten(EmailEvent.objects.get())


def test_old_events_without_a_user_are_anonymized(marie):
    EmailEvent.objects.update(user=None, created_at=timezone.now() - timedelta(days=31))

    assert anonymize_old_email_events() == 1
    assert EmailEvent.objects.get().recipient_email == ""
    assert anonymize_old_email_events() == 0


def test_the_migration_clears_accounts_already_deleted(marie):
    migration = import_module("core.migrations.0026_forget_deleted_accounts")

    migration.forget_deleted_accounts(apps, None)
    assert EmailEvent.objects.get().recipient_email == ADDRESS

    User.objects.filter(pk=marie.pk).update(deleted_at=timezone.now())
    # Migrations get plain managers, without the filter on deleted accounts.
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(User, "objects", User._base_manager)
        migration.forget_deleted_accounts(apps, None)

    assert_forgotten(EmailEvent.objects.get())
    assert CodeOfConductConsent.objects.get().consent_ip is None
    assert User._base_manager.get(pk=marie.pk).neighborhood is None
