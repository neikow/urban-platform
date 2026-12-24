from django.utils import timezone
from wagtail.models import Revision

from core.models import User
from legal.models import CodeOfConductConsent, CodeOfConductPage


def has_valid_code_of_conduct_consent(user: User) -> bool:
    # Not only the last one: it may be for a draft, recorded before issue #255 was fixed.
    consents = CodeOfConductConsent.objects.filter(user=user).select_related("policy_revision")
    return any(consent.is_up_to_date() for consent in consents)


def needs_code_of_conduct_consent(user: User) -> bool:
    """True when a code of conduct is published and the user has not accepted its latest version.

    Without a live code of conduct there is nothing to consent to, so participation is not blocked.
    """
    if not CodeOfConductPage.objects.live().exists():
        return False
    return not has_valid_code_of_conduct_consent(user)


def get_published_code_of_conduct_revision() -> Revision:
    code_of_conduct_page: CodeOfConductPage | None = CodeOfConductPage.objects.live().first()
    if code_of_conduct_page is None:
        raise CodeOfConductPage.DoesNotExist("No live CodeOfConductPage found.")

    revision = code_of_conduct_page.published_revision
    if revision is None:
        raise Revision.DoesNotExist("No revisions found for the live CodeOfConductPage.")

    return revision


def create_code_of_conduct_consent_record(
    user: User, consent_ip: str | None = None
) -> CodeOfConductConsent:
    revision = get_published_code_of_conduct_revision()

    consent_record = CodeOfConductConsent.objects.create(
        user=user,
        policy_revision=revision,
        consent_ip=consent_ip,
        consented_at=timezone.now(),
    )

    return consent_record
