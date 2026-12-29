"""Helper functions."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .const import (
    ACCESS_LEVEL_READ_ONLY,
    CONF_ACCESS_LEVEL,
    DEFAULT_ACCESS_LEVEL,
    DISCOVERED_ID_PREFIX,
    TO_REDACT,
)

REDACTED = "**REDACTED**"
SIZE_DIGITS = 4


# ---------------------------
#   format_attribute
# ---------------------------
def format_attribute(attr: str) -> str:
    """Format attribute."""
    attr = attr.replace("_", " ")
    attr = attr.replace("-", " ")
    attr = attr.capitalize()
    attr = attr.replace("zfs", "ZFS")
    attr = attr.replace(" gib", " GiB")
    attr = attr.replace("Cpu ", "CPU ")
    attr = attr.replace("Vcpu ", "vCPU ")
    attr = attr.replace("Vmware ", "VMware ")
    attr = attr.replace("Ip4 ", "IP4 ")
    attr = attr.replace("Ip6 ", "IP6 ")
    return attr


# ---------------------------
#   round_size
# ---------------------------
def round_size(size: int) -> int:
    """Return a size in bytes with its first four digits, and zeros after them."""
    return round(size, SIZE_DIGITS - len(str(size)))


# ---------------------------
#   is_read_only
# ---------------------------
def is_read_only(entry_options: Mapping[str, Any]) -> bool:
    """Return whether a config entry's options select the read-only access level.

    Every entry has the option, since the migration to version 2. If it were lost,
    this must not grant more than a new entry gets.
    """
    level = entry_options.get(CONF_ACCESS_LEVEL, DEFAULT_ACCESS_LEVEL)
    return bool(level == ACCESS_LEVEL_READ_ONLY)


# ---------------------------
#   is_system_id
# ---------------------------
def is_system_id(unique_id: str | None) -> bool:
    """Return whether the unique id of a set up entry is the id of its system."""
    return unique_id is not None and not unique_id.startswith(DISCOVERED_ID_PREFIX)


# ---------------------------
#   _redact_value
# ---------------------------
def _redact_value(key: Any, value: Any) -> Any:
    """Return what may be logged of a value, going by the name of its field."""
    name = str(key).lower()
    if name in TO_REDACT and value is not None:
        return REDACTED

    # A disk's identifier is its kind in braces, then often the serial number. Other
    # fields have this name too, such as the interface of a graph, and stay readable.
    if name == "identifier" and str(value).startswith("{serial"):
        return f"{str(value).split('}')[0]}}}{REDACTED}"

    return redact_secrets(value)


# ---------------------------
#   redact_secrets
# ---------------------------
def redact_secrets(data: Any) -> Any:
    """Return a copy of what TrueNAS sent, or is sent, that is safe to share."""
    if isinstance(data, Mapping):
        return {key: _redact_value(key, value) for key, value in data.items()}

    if isinstance(data, (list, tuple)):
        return [redact_secrets(item) for item in data]

    return data
