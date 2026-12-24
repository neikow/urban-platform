"""Map tooltips show titles and names as text: HTML in them is not interpreted."""

import json
import re

import pytest
from playwright.sync_api import Page, Route, expect

MARKUP = '<img src="x" onerror="window.injected = true"> Projet'


def expect_plain_text(page: Page, tooltip_scope: str) -> None:
    tooltip = page.locator(f"{tooltip_scope} .map-tooltip")
    expect(tooltip).to_have_text(MARKUP)
    expect(tooltip.locator("img")).to_have_count(0)
    assert page.evaluate("window.injected") is None


@pytest.mark.e2e
def test_project_title_is_shown_as_text(page: Page, base_url: str):
    def with_markup(route: Route) -> None:
        response = route.fetch()

        def rename(match: re.Match[str]) -> str:
            projects = json.loads(match.group(2))
            for feature in projects["features"]:
                feature["properties"]["title"] = MARKUP
            # Escaped as Django's json_script does.
            data = json.dumps(projects).replace("<", "\\u003c").replace(">", "\\u003e")
            return match.group(1) + data + match.group(3)

        body, count = re.subn(
            r'(<script id="projects-map-data"[^>]*>)(.*?)(</script>)',
            rename,
            response.text(),
            flags=re.S,
        )
        assert count == 1
        route.fulfill(response=response, body=body)

    page.route(f"{base_url}/actualites/", with_markup)
    page.goto(f"{base_url}/actualites/")

    # The map refits when the boundary loads, moving the markers: `force` skips
    # the check that the marker is stable.
    expect(page.locator("#projects-map .map-boundary").first).to_be_attached()
    page.locator("#projects-map .map-project").first.hover(force=True)

    expect_plain_text(page, "#projects-map")


@pytest.mark.e2e
def test_association_name_is_shown_as_text(page: Page, base_url: str):
    def with_markup(route: Route) -> None:
        response = route.fetch()
        data = response.json()
        for association in data["results"]:
            association["name"] = MARKUP
        route.fulfill(response=response, json=data)

    page.route("**/api/associations/map/", with_markup)
    page.goto(f"{base_url}/auth/register/")
    page.locator("[data-picker-open]").click()

    page.locator("[data-picker-dialog] .map-ciq-seat").first.hover(force=True)

    expect_plain_text(page, "[data-picker-dialog]")
