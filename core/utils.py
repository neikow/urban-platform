from ipaddress import ip_address

from django.http import HttpRequest


def get_client_ip(request: HttpRequest) -> str | None:
    """The visitor's address, behind our reverse proxies (Caddy, then nginx).

    Each proxy appends the address it was called from to X-Forwarded-For, so the
    end of the list is ours and the beginning may be made up by the client. Our
    proxies call each other over private networks: the visitor is the last
    public address. When all are private (local network), it is the first one.
    """
    addresses = [
        address.strip() for address in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")
    ]
    try:
        for address in reversed(addresses):
            if not ip_address(address).is_private:
                return address
        return addresses[0]
    except ValueError:  # no header, or not written by our proxies
        return request.META.get("REMOTE_ADDR")


def ratelimit_ip(request: HttpRequest) -> str:
    """The address the "ip" rate limits count by (RATELIMIT_IP_META_KEY)."""
    return get_client_ip(request) or request.META["REMOTE_ADDR"]


def parse_id(value: object) -> int | None:
    """A positive id read from outside data, or None for anything else."""
    text = str(value)
    # isdigit() would let "²" through, which int() refuses. 18 digits fit in a database id.
    return int(text) if text.isdecimal() and len(text) <= 18 else None
