import pytest
from django.test import RequestFactory
from core.utils import get_client_ip


@pytest.fixture
def request_factory():
    return RequestFactory()


def test_get_client_ip_x_forwarded_for(request_factory: RequestFactory) -> None:
    request = request_factory.get("/", HTTP_X_FORWARDED_FOR="192.168.1.1")
    assert get_client_ip(request) == "192.168.1.1"


def test_get_client_ip_x_forwarded_for_multiple(request_factory: RequestFactory) -> None:
    request = request_factory.get("/", HTTP_X_FORWARDED_FOR="192.168.1.1,172.18.0.1")
    assert get_client_ip(request) == "192.168.1.1"


def test_get_client_ip_remote_addr(request_factory: RequestFactory) -> None:
    request = request_factory.get("/", REMOTE_ADDR="localhost")
    assert get_client_ip(request) == "localhost"


@pytest.mark.parametrize(
    ("forwarded_for", "expected"),
    [
        # Caddy, then nginx, which appends Caddy's address.
        ("8.8.8.8, 172.18.0.2", "8.8.8.8"),
        ("2001:4860:4860::8888, 172.18.0.2", "2001:4860:4860::8888"),
        # Made up by the client, should a proxy ever pass it on.
        ("1.1.1.1, 8.8.8.8, 172.18.0.2", "8.8.8.8"),
        ("10.0.0.1, 8.8.8.8, 172.18.0.2", "8.8.8.8"),
        ("nonsense, 8.8.8.8, 172.18.0.2", "8.8.8.8"),
        # Not a list of addresses: the peer's address.
        ("nonsense", "172.18.0.5"),
        ("", "172.18.0.5"),
    ],
)
def test_get_client_ip_behind_proxies(
    request_factory: RequestFactory, forwarded_for: str, expected: str
) -> None:
    request = request_factory.get("/", HTTP_X_FORWARDED_FOR=forwarded_for, REMOTE_ADDR="172.18.0.5")
    assert get_client_ip(request) == expected
