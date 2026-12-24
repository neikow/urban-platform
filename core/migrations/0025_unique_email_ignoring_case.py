from django.db import migrations, models
from django.db.models import Count
from django.db.models.functions import Lower


def refuse_duplicates(apps, schema_editor):
    """Name the accounts to merge or delete by hand: the constraint's own error does not."""
    users = apps.get_model("core", "User").objects.using(schema_editor.connection.alias)
    duplicates = (
        users.order_by()
        .values(folded_email=Lower("email"))
        .annotate(count=Count("pk"))
        .filter(count__gt=1)
        .values("folded_email")
    )
    ids = list(
        users.annotate(folded_email=Lower("email"))
        .filter(folded_email__in=duplicates)
        .order_by("folded_email", "pk")
        .values_list("pk", flat=True)
    )
    if ids:
        raise RuntimeError(
            f"Accounts whose email addresses differ only by case: user ids {ids}. "
            "Keep one account per address, then migrate again."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0024_email_change_event"),
    ]

    operations = [
        migrations.RunPython(refuse_duplicates, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                Lower("email"),
                name="unique_email_ignoring_case",
                violation_error_message="An account with this email address already exists.",
            ),
        ),
    ]
