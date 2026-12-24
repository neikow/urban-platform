from unittest.mock import patch, MagicMock

import pytest
from django.utils import timezone
from wagtail.models import Revision

from core.models import User
from legal.models import CodeOfConductConsent, CodeOfConductPage
from legal.utils import (
    create_code_of_conduct_consent_record,
    get_published_code_of_conduct_revision,
    has_valid_code_of_conduct_consent,
    needs_code_of_conduct_consent,
)


@pytest.fixture
def user(db) -> User:
    return User.objects.create_user(email="resident@example.com", password="Password123")


@pytest.fixture
def page(db) -> CodeOfConductPage:
    page = CodeOfConductPage.objects.live().get()
    return publish(page, "<p>Published</p>")


def save_draft(page: CodeOfConductPage, content: str) -> Revision:
    page.content = content
    return page.save_revision()


def publish(page: CodeOfConductPage, content: str) -> CodeOfConductPage:
    save_draft(page, content).publish()
    return CodeOfConductPage.objects.get(pk=page.pk)


class TestConsentValidity:
    def test_without_consent(self, user, page):
        assert not has_valid_code_of_conduct_consent(user)
        assert needs_code_of_conduct_consent(user)

    def test_a_draft_keeps_consents_valid(self, user, page):
        create_code_of_conduct_consent_record(user)

        save_draft(page, "<p>Draft</p>")

        assert not needs_code_of_conduct_consent(user)

    def test_publishing_asks_for_a_new_consent(self, user, page):
        create_code_of_conduct_consent_record(user)

        publish(page, "<p>New version</p>")

        assert needs_code_of_conduct_consent(user)

    def test_consent_is_recorded_against_the_published_text(self, user, page):
        save_draft(page, "<p>Draft</p>")

        consent = create_code_of_conduct_consent_record(user)

        assert consent.policy_revision == page.live_revision
        assert not needs_code_of_conduct_consent(user)

    def test_a_later_consent_to_a_draft_does_not_hide_the_valid_one(self, user, page):
        create_code_of_conduct_consent_record(user)
        CodeOfConductConsent.objects.create(
            user=user, policy_revision=save_draft(page, "<p>Draft</p>")
        )

        assert not needs_code_of_conduct_consent(user)


class TestPublishedRevision:
    def test_page_that_was_never_published(self, db):
        page = CodeOfConductPage.objects.live().get()
        assert page.live_revision is None

        with pytest.raises(Revision.DoesNotExist):
            get_published_code_of_conduct_revision()

        revision = page.save_revision()
        assert get_published_code_of_conduct_revision() == revision


class TestCreateCodeOfConductConsentRecord:
    @patch("legal.utils.timezone")
    @patch("legal.utils.get_published_code_of_conduct_revision")
    @patch("legal.utils.CodeOfConductConsent")
    def test_creates_consent_record(self, mock_consent_model, mock_get_revision, mock_timezone):
        mock_user = MagicMock()
        mock_revision = MagicMock()
        mock_now = timezone.now()
        mock_consent_record = MagicMock()

        mock_get_revision.return_value = mock_revision
        mock_timezone.now.return_value = mock_now
        mock_consent_model.objects.create.return_value = mock_consent_record

        result = create_code_of_conduct_consent_record(mock_user, consent_ip="192.168.1.1")

        assert result == mock_consent_record
        mock_consent_model.objects.create.assert_called_once_with(
            user=mock_user,
            policy_revision=mock_revision,
            consent_ip="192.168.1.1",
            consented_at=mock_now,
        )

    @patch("legal.utils.timezone")
    @patch("legal.utils.get_published_code_of_conduct_revision")
    @patch("legal.utils.CodeOfConductConsent")
    def test_creates_consent_record_without_ip(
        self, mock_consent_model, mock_get_revision, mock_timezone
    ):
        mock_user = MagicMock()
        mock_revision = MagicMock()
        mock_now = timezone.now()

        mock_get_revision.return_value = mock_revision
        mock_timezone.now.return_value = mock_now

        create_code_of_conduct_consent_record(mock_user)

        mock_consent_model.objects.create.assert_called_once_with(
            user=mock_user, policy_revision=mock_revision, consent_ip=None, consented_at=mock_now
        )
