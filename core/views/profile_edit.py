from typing import Any, cast

from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse
from django.urls import reverse
from django.views.generic.edit import FormView
from django import forms
from django.utils.translation import gettext_lazy as _
from django.contrib import messages
from core.emails.tasks import send_email_change_notice, send_verification_email

from core.associations import attach_association, set_address
from core.audit import audit
from .auth_mixins import (
    AddressFieldMixin,
    AssociationChoiceField,
    PasswordValidationMixin,
    no_association_field,
)
from ..widgets import (
    DaisyAddressInput,
    DaisyTextInput,
    DaisyPasswordInput,
    DaisyEmailInput,
    DaisyCheckboxInput,
)
from core.models import User


class ProfileUpdateForm(AddressFieldMixin, forms.Form):
    email = forms.EmailField(
        required=True, label="Email", widget=DaisyEmailInput(placeholder="jean.dupont@email.fr")
    )
    email_password = forms.CharField(
        required=False,
        label="Mot de passe actuel",
        widget=DaisyPasswordInput("••••••••"),
        help_text="Nécessaire seulement pour changer d'adresse email.",
    )
    first_name = forms.CharField(
        required=True, label="Prénom", widget=DaisyTextInput(placeholder="Jean")
    )
    last_name = forms.CharField(
        required=True, label="Nom", widget=DaisyTextInput(placeholder="Dupont")
    )
    address = forms.CharField(
        required=False,
        label="Adresse",
        max_length=255,
        widget=DaisyAddressInput(
            placeholder="12 rue Paradis, Marseille", postcode_field="postal_code"
        ),
        help_text="Facultatif. Vous rattache au CIQ de votre quartier.",
    )
    association = AssociationChoiceField(
        label="Comité d'intérêt de quartier (CIQ)",
        empty_label="Le plus proche de mon adresse",
        help_text="Choisi d'après votre adresse ; vous pouvez en choisir un autre.",
    )
    no_association = no_association_field()
    postal_code = forms.CharField(
        required=True,
        label="Code postal",
        max_length=10,
        widget=DaisyTextInput(placeholder="13001"),
    )
    phone_number = forms.CharField(
        required=False,
        label="Téléphone",
        max_length=20,
        widget=DaisyTextInput(placeholder="06 12 34 56 78"),
    )
    newsletter_subscription = forms.BooleanField(
        required=False,
        label="Je souhaite être informé(e) des actualités et des événements par email",
        widget=DaisyCheckboxInput(),
    )

    notify_poll_results = forms.BooleanField(
        required=False,
        label=_("Results of polls I voted in, when they close"),
        widget=DaisyCheckboxInput(),
    )
    notify_project_updates = forms.BooleanField(
        required=False,
        label=_("News of projects I voted on or shared an idea about"),
        widget=DaisyCheckboxInput(),
    )
    notify_event_reminders = forms.BooleanField(
        required=False,
        label=_("A reminder the day before events I am interested in"),
        widget=DaisyCheckboxInput(),
    )

    NOTIFICATION_FIELDS = (
        "notify_poll_results",
        "notify_project_updates",
        "notify_event_reminders",
    )

    def __init__(self, user: User, *args: Any, **kwargs: Any) -> None:
        self.user = user
        super().__init__(*args, **kwargs)
        if self.fields["association"].queryset.exists():  # type: ignore[attr-defined]
            cast(AssociationChoiceField, self.fields["association"]).rank_from(user.location)
        else:
            del self.fields["association"]
            del self.fields["no_association"]

        if not kwargs.get("data"):
            self.initial = {
                "email": user.email,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "address": user.address,
                "association": user.association if user.association_chosen else None,
                "no_association": user.association_chosen and user.association is None,
                "postal_code": user.postal_code,
                "phone_number": user.phone_number,
                "newsletter_subscription": user.newsletter_subscription,
                **{name: getattr(user, name) for name in self.NOTIFICATION_FIELDS},
            }

    def clean_email(self) -> str:
        email = self.cleaned_data.get("email")
        if not email:
            raise forms.ValidationError("Email invalide.")

        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("Cet email est déjà utilisé.")

        return email

    def clean(self) -> dict[str, Any] | None:
        """Changing the address, which can reset the password, takes the current password."""
        cleaned_data = super().clean() or {}
        email = cleaned_data.get("email")
        if email and email != self.user.email:
            password = cleaned_data.get("email_password")
            if not password:
                self.add_error(
                    "email_password",
                    "Saisissez votre mot de passe actuel pour changer d'adresse email.",
                )
            elif not self.user.check_password(password):
                self.add_error("email_password", "Le mot de passe actuel est incorrect.")
        return cleaned_data

    def clean_postal_code(self) -> str:
        postal_code = str(self.cleaned_data.get("postal_code"))
        if not postal_code:
            raise forms.ValidationError("Le code postal est requis.")
        if not postal_code.isdigit():
            raise forms.ValidationError("Le code postal doit contenir uniquement des chiffres.")
        if len(postal_code) != 5:
            raise forms.ValidationError("Le code postal doit contenir exactement 5 chiffres.")
        return postal_code


class PasswordChangeForm(PasswordValidationMixin, forms.Form):
    current_password = forms.CharField(
        required=True,
        label="Mot de passe actuel",
        widget=DaisyPasswordInput("••••••••"),
    )
    new_password = forms.CharField(
        required=True,
        label="Nouveau mot de passe",
        widget=DaisyPasswordInput("••••••••"),
    )
    confirm_password = forms.CharField(
        required=True,
        label="Confirmer le nouveau mot de passe",
        widget=DaisyPasswordInput("••••••••"),
        help_text="Minimum 8 caractères, 1 majuscule et 1 chiffre",
    )

    def __init__(self, user: User, *args: Any, **kwargs: Any) -> None:
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self) -> str:
        current_password = self.cleaned_data.get("current_password")
        if not current_password:
            raise forms.ValidationError("Le mot de passe actuel est requis.")

        if not self.user.check_password(current_password):
            raise forms.ValidationError("Le mot de passe actuel est incorrect.")

        return current_password

    def clean_new_password(self) -> str:
        new_password = self.cleaned_data.get("new_password")
        if not new_password:
            raise forms.ValidationError("Le nouveau mot de passe est requis.")
        self.validate_password_strength(new_password, user=self.user)
        return new_password

    def clean(self) -> dict[str, Any] | None:
        cleaned_data = super().clean()
        if not cleaned_data:
            return None

        new_password = cleaned_data.get("new_password")
        confirm_password = cleaned_data.get("confirm_password")

        if new_password and confirm_password and new_password != confirm_password:
            raise forms.ValidationError("Les nouveaux mots de passe ne correspondent pas.")

        return cleaned_data


class ProfileEditView(LoginRequiredMixin, FormView):
    template_name = "core/profile_edit.html"
    form_class = ProfileUpdateForm

    def get_form_kwargs(self) -> dict[str, Any]:
        kwargs = super().get_form_kwargs()
        kwargs["user"] = cast(User, self.request.user)
        return kwargs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["password_form"] = PasswordChangeForm(user=cast(User, self.request.user))
        return context

    def form_valid(self, form: ProfileUpdateForm) -> HttpResponse:
        user = cast(User, self.request.user)

        email_changed = form.cleaned_data["email"] != user.email
        old_email = user.email
        was_verified = user.is_verified

        user.email = form.cleaned_data["email"]
        user.first_name = form.cleaned_data["first_name"]
        user.last_name = form.cleaned_data["last_name"]
        user.postal_code = form.cleaned_data["postal_code"]
        address = form.cleaned_data.get("address", "")
        choice = form.cleaned_data.get("association")
        declined = form.cleaned_data.get("no_association", False)
        # Unchanged but not located this time (service down): keep the known location.
        if address != user.address or form.address_location:
            set_address(user, address, form.address_location, choice, declined)
        else:
            attach_association(user, choice, declined)
        user.phone_number = form.cleaned_data.get("phone_number", "")
        user.set_newsletter_subscription(form.cleaned_data.get("newsletter_subscription", False))
        for name in ProfileUpdateForm.NOTIFICATION_FIELDS:
            setattr(user, name, form.cleaned_data.get(name, False))

        if email_changed:
            user.is_verified = False
            messages.warning(
                self.request,
                "Votre email a été modifié. Vous devrez le vérifier à nouveau.",
            )

        user.save()
        if email_changed:
            # Once saved: the task reads the new address from the database.
            send_verification_email.delay(user.pk)  # type: ignore[attr-defined]
            audit(user, "core.auth.email_change", user=user, old=old_email, new=user.email)
            # Only to an address known to be theirs.
            if was_verified:
                send_email_change_notice.delay(user.pk, old_email)  # type: ignore[attr-defined]

        messages.success(self.request, "Votre profil a été mis à jour avec succès.")
        return super().form_valid(form)

    def get_success_url(self) -> str:
        return reverse("me")


class PasswordChangeView(LoginRequiredMixin, FormView):
    template_name = "core/profile_edit.html"
    form_class = PasswordChangeForm

    def get_form_kwargs(self) -> dict[str, Any]:
        kwargs = super().get_form_kwargs()
        kwargs["user"] = cast(User, self.request.user)
        return kwargs

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["form"] = ProfileUpdateForm(user=cast(User, self.request.user))
        context["password_form"] = self.get_form()
        return context

    def form_valid(self, form: PasswordChangeForm) -> HttpResponse:
        user = cast(User, self.request.user)
        user.set_password(form.cleaned_data["new_password"])
        user.save()
        update_session_auth_hash(self.request, user)
        audit(user, "core.auth.password_change", user=user)

        messages.success(
            self.request,
            "Votre mot de passe a été modifié avec succès.",
        )
        return super().form_valid(form)

    def get_success_url(self) -> str:
        return reverse("profile_edit")
