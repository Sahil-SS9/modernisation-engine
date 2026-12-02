"""Operator-only trust-root tooling: identity, configuration and grant signing.

The plugin/runtime tool surface contains **no** signing operation — it only ever
verifies public keys. This module is the other half: operator-only tooling inside the
package, absent from ``plugin.yaml`` and ``interface.py``, so no model-driven caller can
reach it. It is not a separate trust domain; it is the same codebase, invoked by hand.

Key placement is a rule the operator must follow, not something this module can prove:
the key must live outside the source tree, because the source is mounted into the
sandbox.

Chosen trust root for this deployment (owner decision, 2 December 2026): **a local
offline key on the operator machine**, held outside the repository and outside the
engine's workspace, with the image pinned by digest and every grant single-use and
short-lived.  A second machine buys no real boundary for a single-operator rig; the
protections that matter are that the private key never enters the source tree, never
enters a container mount, and that a grant cannot be replayed.

Layout this tooling expects (none of it inside ``.hermes``/``.ssh``/``.aws``/
``.config``/``.local``, which :class:`OperatorPolicy` refuses):

    /home/<user>/modernisation-operator/
        identity.key        0600, private, never committed, never mounted
        operator.json       public key + allowed images + workspace path
        workspace/          0700, execution scratch, owned by the operator
"""

import base64
import hashlib
import json
import math
import os
import re
import secrets
import stat
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .images import validate_image
from .jsonio import ContractError
from .operations import AuthorityDenied, canonical

_ACTOR = re.compile(r"[a-zA-Z0-9_-]{1,80}")


def generate_identity():
    """Return ``(private_raw, public_raw)`` as 32-byte Ed25519 material."""
    private = Ed25519PrivateKey.generate()
    private_raw = private.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_raw = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return private_raw, public_raw


def public_key_token(public_raw):
    """Encode a public key the way the operator configuration expects it."""
    if len(public_raw) != 32:
        raise ContractError("An Ed25519 public verification key is required")
    return base64.b64encode(public_raw).decode("ascii")


def write_private_key(path, private_raw):
    """Create a key file that cannot be overwritten, followed or world-read."""
    if len(private_raw) != 32:
        raise ContractError("An Ed25519 private key is required")
    path = Path(path)
    if not path.is_absolute():
        raise ContractError("Absolute private key path required")
    parent = path.parent
    if parent.resolve() != parent or not parent.is_dir():
        raise ContractError("Existing unambiguous private directory required")
    info = parent.stat()
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ContractError("Private key directory must be owner-only")
    descriptor = os.open(
        path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600
    )
    try:
        # os.write may write fewer bytes than asked; loop until the key is whole.
        view = memoryview(private_raw)
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                raise ContractError("Private key write did not complete")
            view = view[written:]
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_size != len(private_raw)
        ):
            raise ContractError("Private key file permissions or size are unsafe")
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return path


def read_private_key(path):
    """Read a private key without following links, bounded and owner-only."""
    path = Path(path)
    if not path.is_absolute():
        raise ContractError("Absolute private key path required")
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as error:
        raise ContractError("Private key cannot be opened without following links") from error
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077
            or info.st_size != 32
        ):
            raise ContractError("Unsafe private key file")
        raw = os.read(descriptor, 33)
    finally:
        os.close(descriptor)
    if len(raw) != 32:
        raise ContractError("An Ed25519 private key is required")
    return raw


def build_operator_config(*, profile, workspace, public_keys, images):
    """Build the configuration document the engine validates, without writing it.

    ``public_keys`` maps actor -> base64 token; ``images`` must be immutable
    references (``repo@sha256:<64 hex>``), never a local ``sha256:<id>`` tag.
    """
    if not isinstance(profile, str) or not _ACTOR.fullmatch(profile):
        raise ContractError("Invalid operator profile")
    if type(public_keys) is not dict or not public_keys:
        raise ContractError("Enrolled public owner keys required")
    for actor, token in public_keys.items():
        if not _ACTOR.fullmatch(actor):
            raise ContractError("Invalid operator actor")
        try:
            raw = base64.b64decode(token, validate=True)
        except (ValueError, TypeError) as error:
            raise ContractError("Invalid enrolled public key") from error
        if len(raw) != 32:
            raise ContractError("An Ed25519 public verification key is required")
    if type(images) is not list or not 1 <= len(images) <= 20:
        raise ContractError("Explicit immutable allowed runtime images required")
    for image in images:
        try:
            validate_image(image)
        except ContractError as error:
            raise ContractError(
                "Allowed images must be an immutable repo@sha256:<64 hex> reference"
            ) from error
    return {
        "schema_version": 1,
        "profile": profile,
        "workspace": str(workspace),
        "public_keys": dict(public_keys),
        "images": list(images),
    }


def grant_for(operation, *, private_raw, nonce=None, expires_at, max_uses=1, field="operation"):
    """Sign one exact operation or review decision into a single-use grant.

    The signature binds the exact canonical body. That is all it proves: the verifier
    independently revalidates the payload, so a malformed payload produces a grant that
    exists but can never be accepted. The payload is therefore validated here first.
    """
    if type(operation) is not dict:
        raise ContractError("Operation required")
    if field not in {"operation", "decision"}:
        raise ContractError("Unsupported grant payload field")
    if len(private_raw) != 32:
        raise ContractError("An Ed25519 private key is required")
    nonce = secrets.token_urlsafe(16) if nonce is None else nonce
    if not isinstance(nonce, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,128}", nonce):
        raise ContractError("Invalid grant nonce")
    if type(expires_at) not in (int, float) or not math.isfinite(expires_at):
        raise ContractError("Grant expiry must be a finite number")
    if type(max_uses) is not int or max_uses != 1:
        raise ContractError("Only version 1 one-use grants are supported")
    body = {
        "schema_version": 1,
        field: operation,
        "nonce": nonce,
        "expires_at": expires_at,
        "max_uses": max_uses,
    }
    # Validate exactly as the verifier will, so a broken payload fails here instead.
    try:
        if field == "operation":
            from .operations import validate_operation as validate_payload
        else:
            from .reviews import validate_decision as validate_payload
        validate_payload(operation)
        key = Ed25519PrivateKey.from_private_bytes(private_raw)
        signature = key.sign(canonical(body))
    except AuthorityDenied as error:
        raise ContractError(str(error)) from error
    return {"body": body, "signature": base64.b64encode(signature).decode("ascii")}


def write_private_file(path, text):
    """Write an owner-only file without following links or leaking a world-readable window.

    ``Path.write_text`` truncates by path, follows symlinks and creates with
    ``0666 & ~umask`` before any later chmod, which is a real exposure for a bearer
    token such as a signed grant.
    """
    path = Path(path)
    if not path.is_absolute():
        raise ContractError("Absolute output path required")
    parent = path.parent
    if parent.resolve() != parent or not parent.is_dir():
        raise ContractError("Existing unambiguous private directory required")
    info = parent.stat()
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ContractError("Output directory must be owner-only")
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
        os.ftruncate(descriptor, 0)
        view = memoryview(text.encode("utf-8"))
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                raise ContractError("Private file write did not complete")
            view = view[written:]
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise ContractError("Private file permissions are unsafe")
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return path


def read_text_bounded(path, limit=1048576):
    """Read a text file without following links, refusing anything oversized."""
    path = Path(path)
    if not path.is_absolute():
        raise ContractError("Absolute input path required")
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as error:
        raise ContractError("Input cannot be opened without following links") from error
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ContractError("Input is not a bounded regular file")
        raw = os.read(descriptor, limit + 1)
    finally:
        os.close(descriptor)
    if len(raw) > limit:
        raise ContractError("Input exceeds the permitted budget")
    return raw.decode("utf-8")


def main(argv=None):
    """Operator command line: generate an identity, write a config, sign a grant."""
    import argparse

    parser = argparse.ArgumentParser(description="Operator trust-root tooling")
    sub = parser.add_subparsers(dest="command", required=True)

    generate = sub.add_parser("generate", help="create a private key and print its public token")
    generate.add_argument("--key", required=True, type=Path)
    generate.add_argument("--actor", default="operator")

    config = sub.add_parser("config", help="write a validated operator configuration")
    config.add_argument("--path", required=True, type=Path)
    config.add_argument("--profile", default="default")
    config.add_argument("--workspace", required=True, type=Path)
    config.add_argument("--actor", default="operator")
    config.add_argument("--public-key", required=True)
    config.add_argument("--image", action="append", required=True)

    sign = sub.add_parser("sign", help="sign a prepared operation into a grant")
    sign.add_argument("--key", required=True, type=Path)
    sign.add_argument("--operation", required=True, type=Path)
    sign.add_argument("--out", required=True, type=Path)
    sign.add_argument("--ttl", type=int, default=300)
    sign.add_argument("--now", type=float, default=None)
    sign.add_argument("--field", choices=("operation", "decision"), default="operation")

    args = parser.parse_args(argv)
    try:
        return _run(args)
    except (ContractError, OSError, ValueError) as error:
        print(json.dumps({"error": "REFUSED", "message": str(error), "execution_performed": False}))
        return 2


def _run(args):
    if args.command == "generate":
        private_raw, public_raw = generate_identity()
        write_private_key(args.key, private_raw)
        print(json.dumps({"actor": args.actor, "public_key": public_key_token(public_raw), "key": str(args.key)}))
        return 0

    if args.command == "config":
        document = build_operator_config(
            profile=args.profile,
            workspace=args.workspace,
            public_keys={args.actor: args.public_key},
            images=args.image,
        )
        from .operator import private_directory

        private_directory(args.workspace)
        write_private_file(args.path, json.dumps(document, indent=2, sort_keys=True) + "\n")
        print(json.dumps({"written": str(args.path), "profile": args.profile}))
        return 0

    import time

    operation = json.loads(read_text_bounded(args.operation))
    now = time.time() if args.now is None else args.now
    grant = grant_for(
        operation,
        private_raw=read_private_key(args.key),
        expires_at=now + args.ttl,
        field=args.field,
    )
    write_private_file(args.out, json.dumps(grant, indent=2, sort_keys=True) + "\n")
    # Print what was bound, so the operator can compare it with what they reviewed.
    bound = hashlib.sha256(canonical(grant["body"])).hexdigest()
    print(json.dumps({
        "grant": str(args.out),
        "nonce": grant["body"]["nonce"],
        "expires_at": grant["body"]["expires_at"],
        "bound_payload_sha256": bound,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
