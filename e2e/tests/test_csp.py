"""The content security policy, report-only, has nothing to report on the site's pages."""

import re

import pytest
from django.urls import reverse
from playwright.sync_api import Page

from e2e.utils import login_user

RECORD_VIOLATIONS = """
document.addEventListener("securitypolicyviolation", (event) =>
  console.warn(`CSP: ${event.violatedDirective} ${event.blockedURI} ${event.sourceFile}:${event.lineNumber}`),
);
"""


@pytest.fixture
def violations(page: Page) -> list[str]:
    found: list[str] = []
    page.add_init_script(RECORD_VIOLATIONS)
    page.on(
        "console",
        lambda message: (
            found.append(f"{page.url} {message.text}") if message.text.startswith("CSP: ") else None
        ),
    )
    return found


def visit(page: Page, url: str) -> None:
    response = page.goto(url)
    assert response is not None and response.ok, url
    page.wait_for_load_state("networkidle")


@pytest.mark.e2e
def test_public_pages(page: Page, base_url: str, violations: list[str]):
    sitemap = page.request.get(f"{base_url}/sitemap.xml").text()
    paths = re.findall(r"<loc>https?://[^/]+([^<]*)</loc>", sitemap)
    assert len(paths) > 5

    for path in (*paths, reverse("membership"), reverse("register")):
        visit(page, base_url + path)

    assert violations == []


@pytest.mark.e2e
def test_admin_pages(
    page: Page, base_url: str, admin_email: str, admin_password: str, violations: list[str]
):
    login_user(page=page, base_url=base_url, email=admin_email, password=admin_password)
    page.goto(f"{base_url}/admin/pages/search/?q=&content_type=publications.projectpage")
    edit = page.locator("a[href^='/admin/pages/'][href*='/edit/']").first.get_attribute("href")

    for path in (
        "",
        "pages/",
        "images/",
        "users/",
        "settings/core/announcement/",
    ):
        visit(page, f"{base_url}/admin/{path}")
    visit(page, f"{base_url}{edit}")

    assert violations == []
