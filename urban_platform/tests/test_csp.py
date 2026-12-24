import pytest

from urban_platform.tools.csp import content_security_policy


@pytest.mark.django_db
def test_pages_report_violations_without_blocking(client):
    response = client.get("/")

    assert "default-src 'self'" in response["Content-Security-Policy-Report-Only"]
    assert "Content-Security-Policy" not in response


@pytest.mark.django_db
def test_inline_scripts_are_expected_in_the_admin_only(client):
    def script_src(path: str) -> str:
        policy = client.get(path)["Content-Security-Policy-Report-Only"]
        return next(part for part in policy.split("; ") if part.startswith("script-src "))

    assert script_src("/admin/login/") == "script-src 'self' 'unsafe-inline'"
    assert script_src("/") == "script-src 'self'"


@pytest.mark.parametrize(
    "tag",
    [
        '<script src="https://stats.example.com/script.js" data-website-id="1" defer></script>',
        "<script defer src='https://stats.example.com'></script>",
    ],
)
def test_the_analytics_server_is_allowed(tag):
    policy = content_security_policy(tag)

    assert "https://stats.example.com" in policy["script-src"]
    assert "https://stats.example.com" in policy["connect-src"]


def test_without_analytics():
    assert content_security_policy("")["script-src"] == ["'self'"]
