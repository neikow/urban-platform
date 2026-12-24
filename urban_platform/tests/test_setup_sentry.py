"""What leaves for Sentry: errors, without the visitor's personal data."""

import json
from functools import partial
from unittest.mock import patch

import pytest
import sentry_sdk
from django.urls import reverse
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport

from core.models import User
from urban_platform.tools.setup_sentry import setup_sentry


class RecordingTransport(Transport):
    sent: list[Envelope] = []

    def capture_envelope(self, envelope: Envelope) -> None:
        self.sent.append(envelope)


@pytest.fixture
def sent(monkeypatch):
    monkeypatch.setattr(RecordingTransport, "sent", [])
    init = partial(sentry_sdk.init, transport=RecordingTransport)
    with patch("urban_platform.tools.setup_sentry.sentry_sdk.init", init):
        setup_sentry("https://key@sentry.example/1", "production")
    yield RecordingTransport.sent
    sentry_sdk.init()


@pytest.mark.django_db
def test_errors_carry_no_personal_data(client, sent):
    user = User.objects.create_user(email="marie@example.com", password="Password123")
    client.force_login(user)
    client.raise_request_exception = False

    with patch("core.views.login.LoginForm", side_effect=RuntimeError("broken form")):
        response = client.post(
            f"{reverse('login')}?email=marie@example.com",
            {"modal-email": "marie@example.com", "modal-password": "Password123"},
            headers={"X-Forwarded-For": "8.8.8.8", "X-Real-IP": "8.8.8.8"},
        )

    assert response.status_code == 500
    events = [event for envelope in sent if (event := envelope.get_event())]
    assert [event["exception"]["values"][-1]["value"] for event in events] == ["broken form"]
    payload = json.dumps(events, default=str)
    for private in ("marie", "8.8.8.8", client.cookies["sessionid"].value):
        assert private not in payload


@pytest.mark.parametrize(("value", "rate"), [(None, 0.1), ("", 0.1), ("0", 0.0), ("0.5", 0.5)])
def test_traces_sample_rate(monkeypatch, value, rate):
    monkeypatch.delenv("SENTRY_TRACES_SAMPLE_RATE", raising=False)
    if value is not None:
        monkeypatch.setenv("SENTRY_TRACES_SAMPLE_RATE", value)

    with patch("urban_platform.tools.setup_sentry.sentry_sdk.init") as init:
        setup_sentry("", "production")

    assert init.call_args.kwargs["traces_sample_rate"] == rate
