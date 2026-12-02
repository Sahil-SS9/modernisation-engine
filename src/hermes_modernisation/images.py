"""One image-reference rule for every place an image reaches Docker.

The previous pattern, ``[a-z0-9./_-]+@sha256:<64 hex>``, accepted strings that Docker
does not read as images: ``-v@sha256:...`` becomes an option token in ``docker run``
and swallows the following argument, and ``/etc/passwd@sha256:...`` or
``../../evil@sha256:...`` are not repository references at all. It also rejected a
legitimate registry port such as ``registry.local:5000/repo@sha256:...``.

This module is the single definition. Anything that builds a Docker command line or
records an allowed image must call it.
"""

import re

from .jsonio import ContractError

_COMPONENT = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*")
_REGISTRY = re.compile(r"[a-z0-9][a-z0-9.-]*(?::[0-9]{1,5})?")
_DIGEST = re.compile(r"[a-f0-9]{64}")


def validate_image(value):
    """Return the reference, or raise when it is not a safe immutable image."""
    if type(value) is not str or not 1 <= len(value) <= 400:
        raise ContractError("Immutable image reference required")
    if value[0] in "-/":
        raise ContractError("Image reference must not begin with '-' or '/'")
    name, separator, digest = value.rpartition("@sha256:")
    if not separator or not _DIGEST.fullmatch(digest):
        raise ContractError("Image must be pinned as repo@sha256:<64 hex>")
    parts = name.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ContractError("Image reference has an empty or relative component")
    # A leading component carrying a dot, a port or 'localhost' is a registry.
    if len(parts) > 1 and ("." in parts[0] or ":" in parts[0] or parts[0] == "localhost"):
        if not _REGISTRY.fullmatch(parts[0]):
            raise ContractError("Invalid registry component")
        parts = parts[1:]
    if not parts or not all(_COMPONENT.fullmatch(part) for part in parts):
        raise ContractError("Invalid repository component")
    return value
