"""Format validation for device / Panorama management addresses, and for
OIDC issuers seeded from the environment."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.schema_utils import validate_host


@pytest.mark.parametrize(
    "value",
    [
        "fw-01",
        "fw-01.example.com",
        "fw_lab.internal",
        "pano1.local.",
        "10.0.0.1",
        "10.0.0.1:4443",
        "fw-01.example.com:8443",
        "[2001:db8::1]",
        "[2001:db8::1]:4443",
        "x",
    ],
)
def test_validate_host_accepts(value):
    assert validate_host(value) == value


def test_validate_host_strips_whitespace():
    assert validate_host("  fw-01.example.com \n") == "fw-01.example.com"


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "https://fw-01.example.com",
        "fw-01.example.com/api",
        "fw-01.example.com:8443/other",
        "fw-01.example.com?x=1",
        "fw-01.example.com#frag",
        "user@fw-01.example.com",
        "fw 01.example.com",
        "fw-01.example.com\tx",
        "fw-01\n.example.com",
        "-fw.example.com",
        "fw-.example.com",
        "fw..example.com",
        "10.0.0.256",
        "10.0.0",
        "10.0.0.1:0",
        "10.0.0.1:70000",
        "10.0.0.1:",
        "2001:db8::1",
        "[2001:db8::zz]",
        "[10.0.0.1",
        "a" * 64 + ".example.com",
    ],
)
def test_validate_host_rejects(value):
    with pytest.raises(ValueError):
        validate_host(value)


def test_device_create_validates_hostname_and_ip_address():
    from app.core.devices.schemas import DeviceCreate

    ok = DeviceCreate(name="fw", hostname=" fw-01.example.com ", ip_address="10.0.0.1")
    assert ok.hostname == "fw-01.example.com"
    assert DeviceCreate(name="fw", hostname="fw-01", ip_address="").ip_address is None
    assert DeviceCreate(name="fw", hostname="fw-01").ip_address is None

    with pytest.raises(ValidationError):
        DeviceCreate(name="fw", hostname="fw-01.example.com/other")
    with pytest.raises(ValidationError):
        DeviceCreate(name="fw", hostname="fw-01", ip_address="10.0.0.1/other?x=")


def test_panorama_create_validates_hostname():
    from app.core.panorama.schemas import PanoramaCreate

    assert PanoramaCreate(name="p", hostname="pano1.local").hostname == "pano1.local"
    with pytest.raises(ValidationError):
        PanoramaCreate(name="p", hostname="pano1.local:443/other")


@pytest.mark.parametrize("module", ["app.core.command_proxy.pan_client", "app.core.panorama.services.client"])
def test_keygen_rejects_malformed_host_before_any_request(module, monkeypatch):
    import importlib

    import httpx

    def _no_network(*a, **kw):  # pragma: no cover - must never run
        raise AssertionError("a request was attempted")

    monkeypatch.setattr(httpx, "Client", _no_network)
    keygen = importlib.import_module(module).keygen
    with pytest.raises(ValueError):
        keygen("fw-01.example.com:8443/other?x=", "u", "p")


def test_env_oidc_provider_issuer_is_validated(monkeypatch):
    from app.core.auth.services.oidc import _load_env_providers

    for name, issuer in (
        ("GOOD", "https://login.example.com/tenant/v2.0"),
        ("PLAIN", "http://login.example.com"),
        ("LOCAL", "https://127.0.0.1"),
    ):
        monkeypatch.setenv(f"OIDC_PROVIDER_{name}_ISSUER", issuer)
        monkeypatch.setenv(f"OIDC_PROVIDER_{name}_CLIENT_ID", "id")
        monkeypatch.setenv(f"OIDC_PROVIDER_{name}_CLIENT_SECRET", "s")

    found = _load_env_providers()
    assert "good" in found
    assert found["good"].issuer == "https://login.example.com/tenant/v2.0"
    assert "plain" not in found
    assert "local" not in found
