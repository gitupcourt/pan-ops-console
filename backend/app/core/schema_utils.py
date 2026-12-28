"""Shared Pydantic schema helpers.

Kept tiny — anything that crosses module boundaries (e.g. a UTC coercion
field validator) lives here so modules don't import each other's schema
files just for utilities.
"""

import ipaddress
import re
from datetime import datetime, timezone


def ensure_utc(dt: datetime | None) -> datetime | None:
    """SQLite drops the timezone on datetimes even when the column is
    declared `DateTime(timezone=True)`. Everything in the DB is *written*
    as UTC, so when we read it back naive we reattach UTC. Without this
    the JSON serializer emits ISO strings with no offset, and the
    browser's `new Date(...)` interprets them as LOCAL time — making
    every chart appear empty because the points land in the future
    relative to `now()`.
    """
    if dt is None or dt.tzinfo is not None:
        return dt
    return dt.replace(tzinfo=timezone.utc)


_DNS_LABEL = re.compile(r"(?!-)[A-Za-z0-9_-]{1,63}(?<!-)")
_HOST_PORT = re.compile(r"(?P<host>\[[0-9A-Fa-f:.]+\]|[^:\[\]]+)(?::(?P<port>[0-9]{1,5}))?")


def validate_host(value: str) -> str:
    """Validate a device / Panorama management address.

    Accepts a DNS name, an IPv4 address, or a bracketed IPv6 address, each
    with an optional ``:port``. Nothing else: the value is used as the
    authority of an ``https://`` URL, so it must be a host and only a host.
    Returns the stripped value; raises ``ValueError`` otherwise.
    """
    if not isinstance(value, str):
        raise ValueError("must be a string")
    v = value.strip()
    if not v or len(v) > 260:
        raise ValueError("must be a hostname or IP address")
    m = _HOST_PORT.fullmatch(v)
    if not m:
        raise ValueError(
            "must be a hostname, IPv4 address, or [IPv6] address, optionally followed by :port"
        )
    host, port = m.group("host"), m.group("port")
    if port is not None and not 1 <= int(port) <= 65535:
        raise ValueError("port must be between 1 and 65535")
    if host.startswith("["):
        try:
            ipaddress.IPv6Address(host[1:-1])
        except ValueError:
            raise ValueError("not a valid IPv6 address") from None
        return v
    if len(host) > 253:
        raise ValueError("hostname is too long")
    labels = host.rstrip(".").split(".")
    if not all(_DNS_LABEL.fullmatch(label) for label in labels):
        raise ValueError(
            "must be a hostname, IPv4 address, or [IPv6] address, optionally followed by :port"
        )
    if labels[-1].isdigit():
        # All-numeric last label means it is meant as an IPv4 literal.
        try:
            ipaddress.IPv4Address(host)
        except ValueError:
            raise ValueError("not a valid IPv4 address") from None
    return v
