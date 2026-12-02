"""Device + shared credential-payload schemas.

`AuthFromUserpass` and `AuthFromApiKey` live here even though Panorama
creation also uses them — both rows store credentials the same way, and
keeping a single definition avoids isinstance() drift between two
identically-shaped classes.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.devices.models.enums import DeviceSource, HARole
from app.core.schema_utils import ensure_utc, validate_host


# ---------- Credential payloads (used inline in Device/Panorama create/update) ----------

class AuthFromUserpass(BaseModel):
    mode: Literal["userpass"] = "userpass"
    username: str
    password: str


class AuthFromApiKey(BaseModel):
    mode: Literal["api_key"] = "api_key"
    api_key: str


# ---------- Devices ----------

class DeviceCreate(BaseModel):
    name: str
    hostname: str
    ip_address: str | None = None
    panorama_id: int | None = None
    verify_tls: bool = True
    proxy_via_panorama: bool = False
    polling_enabled: bool = True
    # Required on create when proxy_via_panorama=false. Optional on PATCH.
    auth: AuthFromUserpass | AuthFromApiKey | None = Field(default=None, discriminator="mode")

    @field_validator("hostname")
    @classmethod
    def _host(cls, v):
        return validate_host(v)

    @field_validator("ip_address")
    @classmethod
    def _ip(cls, v):
        # Used as the connection target when set, so it gets the same check.
        if v is None or not v.strip():
            return None
        return validate_host(v)


class SerialReplace(BaseModel):
    """RMA: re-point an existing device record to a new hardware serial.

    Keeps the record's identity, config, and history; swaps the serial and
    absorbs any device that was auto-imported under the new serial.
    """

    new_serial: str = Field(min_length=1, max_length=64)

    @field_validator("new_serial", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v


class DeviceRead(BaseModel):
    id: int
    name: str
    hostname: str
    ip_address: str | None
    serial: str | None
    model: str | None
    sw_version: str | None
    source: DeviceSource
    panorama_id: int | None
    has_api_key: bool
    verify_tls: bool
    proxy_via_panorama: bool
    polling_enabled: bool
    last_poll_at: datetime | None
    last_poll_error: str | None

    # Connection-state fields. Authoritative for Panorama-imported devices
    # (refreshed each Panorama sync); for direct-added devices these are
    # less meaningful since we don't have an external source to update
    # them (`connected` stays at False, `last_seen_at` reflects only what
    # the future poller-side write decides to do). UI should not show a
    # "disconnected" badge for direct devices on the strength of
    # `connected=False` alone — gate on `source == "panorama"`.
    connected: bool
    last_seen_at: datetime | None
    last_refresh_at: datetime | None
    ha_role: HARole
    ha_state: str | None
    # FK to this device's HA peer (or None for standalone devices).
    # Surfaced to the UI so the inventory page can stitch HA pairs
    # together (selecting one auto-selects both) and the upgrade
    # device picker can avoid showing operators half-pairs that
    # would naturally upgrade together.
    ha_peer_id: int | None

    # Panorama-managed grouping. Both fields are populated during
    # Panorama sync; direct-added devices have them as NULL. Surfaced
    # here so frontend pages (capacity table, upgrade-job device
    # picker) can filter by DG/TS without a separate /panoramas
    # lookup. The capacity aggregates endpoints expose the same
    # values via their own response shape — this is the canonical
    # device-level read.
    device_group: str | None
    template_stack: str | None

    model_config = {"from_attributes": True}

    @field_validator("last_poll_at", "last_seen_at", "last_refresh_at", mode="before")
    @classmethod
    def _utc(cls, v):
        return ensure_utc(v)
