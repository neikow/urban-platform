import re

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.middleware.csp import ContentSecurityPolicyMiddleware
from django.utils.csp import CSP


class SiteContentSecurityPolicyMiddleware(ContentSecurityPolicyMiddleware):
    """Django's middleware, with inline scripts allowed in the Wagtail admin only."""

    def process_response(self, request: HttpRequest, response: HttpResponse) -> HttpResponse:
        if request.path.startswith("/admin/") and not hasattr(response, "_csp_ro_config"):
            policy = settings.SECURE_CSP_REPORT_ONLY
            # Wagtail's own templates and scripts write inline scripts without a nonce.
            script_src = [*policy["script-src"], CSP.UNSAFE_INLINE]
            response._csp_ro_config = {**policy, "script-src": script_src}  # type: ignore[attr-defined]
        return super().process_response(request, response)


def content_security_policy(analytics_script_tag: str) -> dict[str, list[str]]:
    """What pages may load, for SECURE_CSP_REPORT_ONLY."""
    # The analytics script sends its data to the server it comes from.
    analytics = re.findall(r"""\bsrc=["']?(https?://[^/"'\s>]+)""", analytics_script_tag)
    return {
        "default-src": [CSP.SELF],
        "script-src": [CSP.SELF, *analytics],
        # Style attributes: blocks (heights, background images), Leaflet, the admin.
        "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],
        "img-src": [CSP.SELF, "data:", "blob:", "www.gravatar.com"],
        "connect-src": [CSP.SELF, *analytics, "https://releases.wagtail.org"],
        # The membership form redirects to the payment page.
        "form-action": [CSP.SELF, "https://*.helloasso.com", "https://*.helloasso-sandbox.com"],
        "base-uri": [CSP.SELF],
        "object-src": [CSP.NONE],
    }
