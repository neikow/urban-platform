"""Email addresses are unique whatever their case."""

from importlib import import_module
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.db import IntegrityError, connection
from django.urls import reverse

from core.models import User, UserRole
from core.tests.test_user_role_admin import edit_post_data

migration = import_module("core.migrations.0025_unique_email_ignoring_case")


@pytest.fixture
def jean(db) -> User:
    return User.objects.create_user(email="jean@example.com", password="Password123")


def test_the_database_refuses_a_second_account(jean):
    with pytest.raises(IntegrityError):
        User.objects.create_user(email="Jean@example.com", password="Password123")


def test_the_admin_shows_an_error(client, jean):
    admin = User.objects.create_user(
        email="admin@example.com", password="Password123", role=UserRole.ADMIN
    )
    other = User.objects.create_user(email="other@example.com", password="Password123")
    client.force_login(admin)

    response = client.post(
        reverse("wagtailusers_users:edit", args=[other.pk]),
        edit_post_data(other, email="Jean@example.com"),
    )

    assert response.status_code == 200
    assert response.context["form"].errors
    other.refresh_from_db()
    assert other.email == "other@example.com"


def test_the_migration_names_existing_duplicates(jean):
    editor = SimpleNamespace(connection=connection)
    migration.refuse_duplicates(apps, editor)
    with connection.cursor() as cursor:  # rolled back with the test
        cursor.execute("DROP INDEX unique_email_ignoring_case")
    other = User.objects.create_user(email="Jean@example.com", password="Password123")

    with pytest.raises(RuntimeError, match=rf"\[{jean.pk}, {other.pk}\]"):
        migration.refuse_duplicates(apps, editor)
