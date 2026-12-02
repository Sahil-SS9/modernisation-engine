"""Operator-only trust-root tooling: identity, configuration and grant signing.

The engine deliberately contains **no** signing operation — it only ever verifies
public keys.  This module is the other half, and it is operator tooling, not part of
the plugin's tool surface: it is never exposed through ``interface.py`` and cannot be
reached by a model-driven caller.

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
import json
import os
import re
import secrets
import stat
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .jsonio import ContractError
from .operations import canonical

_IMAGE = re.compile(r"[a-z0-9./_-]+@sha256:[a-f0-9]{64}")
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
    """Create a private key file that cannot be overwritten, followed or world-read."""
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
        os.write(descriptor, private_raw)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    written = path.stat()
    if stat.S_IMODE(written.st_mode) != 0o600 or written.st_uid != os.geteuid():
        raise ContractError("Private key file permissions are unsafe")
    return path


def read_private_key(path):
    """Read a private key without following links or accepting loose permissions."""
    path = Path(path)
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_uid != os.geteuid()
        or stat.S_IMODE(info.st_mode) & 0o077
    ):
        raise ContractError("Unsafe private key file")
    raw = path.read_bytes()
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
        if type(image) is not str or not _IMAGE.fullmatch(image):
            raise ContractError(
                "Allowed images must be repo@sha256:<64 hex>; a local image id is not addressable"
            )
    return {
        "schema_version": 1,
        "profile": profile,
        "workspace": str(workspace),
        "public_keys": dict(public_keys),
        "images": list(images),
    }


def grant_for(operation, *, private_raw, nonce=None, expires_at, max_uses=1):
    """Sign one exact operation into a single-use grant.

    The body is canonicalised exactly as the verifier canonicalises it, so a grant
    produced here either verifies against that operation or does not exist.
    """
    if type(operation) is not dict:
        raise ContractError("Operation required")
    nonce = secrets.token_urlsafe(16) if nonce is None else nonce
    if not isinstance(nonce, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,128}", nonce):
        raise ContractError("Invalid grant nonce")
    if type(expires_at) not in (int, float):
        raise ContractError("Grant expiry required")
    if type(max_uses) is not int or max_uses != 1:
        raise ContractError("Only version 1 one-use grants are supported")
    body = {
        "schema_version": 1,
        "operation": operation,
        "nonce": nonce,
        "expires_at": expires_at,
        "max_uses": max_uses,
    }
    key = Ed25519PrivateKey.from_private_bytes(private_raw)
    signature = key.sign(canonical(body))
    return {"body": body, "signature": base64.b64encode(signature).decode("ascii")}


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

    args = parser.parse_args(argv)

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
        args.path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
        os.chmod(args.path, 0o600)
        print(json.dumps({"written": str(args.path), "profile": args.profile}))
        return 0

    import time

    operation = json.loads(args.operation.read_text())
    now = time.time() if args.now is None else args.now
    grant = grant_for(
        operation, private_raw=read_private_key(args.key), expires_at=now + args.ttl
    )
    args.out.write_text(json.dumps(grant, indent=2, sort_keys=True) + "\n")
    os.chmod(args.out, 0o600)
    print(json.dumps({"grant": str(args.out), "nonce": grant["body"]["nonce"], "expires_at": grant["body"]["expires_at"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
