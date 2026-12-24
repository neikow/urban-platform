from django.db import migrations


def forget_deleted_accounts(apps, schema_editor):
    """Clear what User.soft_delete used to leave behind (issue #264)."""
    deleted = apps.get_model("core", "User").objects.filter(deleted_at__isnull=False)
    deleted.update(neighborhood=None)
    EmailEvent = apps.get_model("core", "EmailEvent")
    for events in (
        EmailEvent.objects.filter(user__in=deleted),
        EmailEvent.objects.filter(user__isnull=True),
    ):
        events.update(recipient_email="", error_message="")
    apps.get_model("legal", "CodeOfConductConsent").objects.filter(user__in=deleted).update(
        consent_ip=None
    )


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0025_unique_email_ignoring_case"),
        ("legal", "0009_update_cookies_policy_content"),
    ]

    operations = [migrations.RunPython(forget_deleted_accounts, migrations.RunPython.noop)]
