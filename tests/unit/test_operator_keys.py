"""Operator trust-root tooling: the grants it produces must satisfy the real verifier."""

import json
import os
import pathlib
import shutil
import tempfile

import pytest

from hermes_modernisation.approvals import ExternalAuthority
from hermes_modernisation.operator import OperatorPolicy
from hermes_modernisation.operator_keys import (
    build_operator_config,
    generate_identity,
    grant_for,
    public_key_token,
    read_private_key,
    write_private_key,
)
from hermes_modernisation.operations import AuthorityDenied
from hermes_modernisation.jsonio import ContractError

DIGEST = "a" * 64
IMAGE = "registry.local/me/gate@sha256:" + "b" * 64


def operation(**overrides):
    value = {
        "schema_version": 1,
        "job_id": "job-1",
        "attempt_id": "attempt-1",
        "actor": "operator",
        "profile": "default",
        "source_digest": DIGEST,
        "candidate_digest": DIGEST,
        "oracle_digest": DIGEST,
        "environment_digest": DIGEST,
        "image_digest": DIGEST,
        "argv": ["/bin/true"],
        "read_roots": ["/source"],
        "write_roots": ["/tmp", "/work"],
        "network": "none",
        "timeout_seconds": 60,
        "output_limit_bytes": 1024,
    }
    value.update(overrides)
    return value


@pytest.fixture
def clean_root():
    """A temp root that contains no banned path component.

    ``pytest``'s ``tmp_path`` lives under the session ``TMPDIR``, which here contains
    ``.hermes`` — a component ``OperatorPolicy`` refuses. Using it made these tests pass
    or fail depending on the caller's environment, and made the credential test pass for
    the wrong reason.
    """
    root = pathlib.Path(tempfile.mkdtemp(dir="/tmp", prefix="opkeys-"))
    os.chmod(root, 0o700)
    try:
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)


@pytest.fixture
def identity(tmp_path):
    private_raw, public_raw = generate_identity()
    key = tmp_path / "identity.key"
    write_private_key(key, private_raw)
    return key, private_raw, public_raw


def test_a_signed_grant_verifies_against_the_exact_operation(tmp_path, identity):
    key, private_raw, public_raw = identity
    authority = ExternalAuthority(
        {"operator": public_raw}, tmp_path / "claims.sqlite"
    )
    grant = grant_for(operation(), private_raw=read_private_key(key), expires_at=10_000)
    # The verifier is constructed with a clock of our choosing, so a fixed expiry is fine.
    authority._clock = lambda: 9_000
    nonce, _ = authority.verify(grant, operation())
    assert nonce == grant["body"]["nonce"]


def test_a_grant_cannot_be_reused(tmp_path, identity):
    key, _, public_raw = identity
    directory = tmp_path / "private"
    directory.mkdir(mode=0o700)
    os.chmod(directory, 0o700)
    authority = ExternalAuthority({"operator": public_raw}, directory / "claims.sqlite")
    authority._clock = lambda: 9_000
    grant = grant_for(operation(), private_raw=read_private_key(key), expires_at=10_000)
    authority.claim(grant, operation())
    with pytest.raises(AuthorityDenied):
        authority.claim(grant, operation())


def test_a_grant_for_a_different_operation_is_refused(tmp_path, identity):
    key, _, public_raw = identity
    authority = ExternalAuthority({"operator": public_raw}, tmp_path / "claims.sqlite")
    authority._clock = lambda: 9_000
    grant = grant_for(operation(), private_raw=read_private_key(key), expires_at=10_000)
    with pytest.raises(AuthorityDenied):
        authority.verify(grant, operation(timeout_seconds=61))


def test_a_grant_signed_by_another_key_is_refused(tmp_path, identity):
    key, _, _ = identity
    _, other_public = generate_identity()
    authority = ExternalAuthority({"operator": other_public}, tmp_path / "claims.sqlite")
    authority._clock = lambda: 9_000
    grant = grant_for(operation(), private_raw=read_private_key(key), expires_at=10_000)
    with pytest.raises(AuthorityDenied):
        authority.verify(grant, operation())


def test_an_expired_grant_is_refused(tmp_path, identity):
    key, _, public_raw = identity
    authority = ExternalAuthority({"operator": public_raw}, tmp_path / "claims.sqlite")
    authority._clock = lambda: 20_000
    grant = grant_for(operation(), private_raw=read_private_key(key), expires_at=10_000)
    with pytest.raises(AuthorityDenied):
        authority.verify(grant, operation())


def test_the_configuration_satisfies_the_real_operator_policy(clean_root, identity):
    _, _, public_raw = identity
    source = clean_root / "src"
    store = clean_root / "store"
    workspace = clean_root / "ws"
    for directory in (source, store, workspace):
        directory.mkdir()
    os.chmod(workspace, 0o700)
    document = build_operator_config(
        profile="default",
        workspace=workspace,
        public_keys={"operator": public_key_token(public_raw)},
        images=[IMAGE],
    )
    config = clean_root / "operator.json"
    config.write_text(json.dumps(document))
    os.chmod(config, 0o600)
    policy = OperatorPolicy(config, "default", store, source)
    assert policy.images == (IMAGE,)
    assert policy.public_keys["operator"] == public_raw


def test_a_local_image_id_is_refused_because_it_is_not_addressable():
    with pytest.raises(ContractError):
        build_operator_config(
            profile="default",
            workspace="/tmp",
            public_keys={"operator": public_key_token(b"\x01" * 32)},
            # a local `sha256:<id>` tag would pass a naive check but cannot be pulled
            images=["sha256:" + "c" * 64],
        )


def test_a_credential_directory_workspace_is_refused(clean_root, identity):
    _, _, public_raw = identity
    source = clean_root / "src"
    store = clean_root / "store"
    source.mkdir()
    store.mkdir()
    workspace = clean_root / ".hermes" / "ws"
    workspace.mkdir(parents=True)
    os.chmod(workspace, 0o700)
    document = build_operator_config(
        profile="default",
        workspace=workspace,
        public_keys={"operator": public_key_token(public_raw)},
        images=[IMAGE],
    )
    config = clean_root / "operator.json"
    config.write_text(json.dumps(document))
    os.chmod(config, 0o600)
    # Assert the exact reason, so this cannot pass because of an unrelated rejection.
    with pytest.raises(ContractError) as refused:
        OperatorPolicy(config, "default", store, source)
    assert "credential/configuration directory" in str(refused.value)


def test_the_private_key_is_owner_only_and_cannot_be_overwritten(tmp_path, identity):
    key, private_raw, _ = identity
    assert os.stat(key).st_mode & 0o777 == 0o600
    assert read_private_key(key) == private_raw
    with pytest.raises(FileExistsError):
        write_private_key(key, private_raw)


def test_a_loose_private_key_is_refused(tmp_path, identity):
    key, _, _ = identity
    os.chmod(key, 0o644)
    with pytest.raises(ContractError):
        read_private_key(key)


def decision():
    return {
        "schema_version": 1,
        "kind": "ReviewDecision",
        "job_id": "job-1",
        "profile": "default",
        "actor": "operator",
        "purpose": "contract",
        "source_digest": DIGEST,
        "oracle_digest": DIGEST,
        "proposal_digest": None,
        "allowed_paths": ["agent_peer/codec.py"],
    }


def test_a_decision_grant_verifies_through_the_review_path(tmp_path, identity):
    key, _, public_raw = identity
    authority = ExternalAuthority({"operator": public_raw}, tmp_path / "claims.sqlite")
    authority._clock = lambda: 9_000
    grant = grant_for(
        decision(), private_raw=read_private_key(key), expires_at=10_000, field="decision"
    )
    nonce, _ = authority.verify_review(grant, decision())
    assert nonce == grant["body"]["nonce"]


def test_a_decision_grant_is_not_accepted_as_an_operation_grant(tmp_path, identity):
    """The payload field is part of the body shape; it cannot be swapped silently."""
    key, _, public_raw = identity
    authority = ExternalAuthority({"operator": public_raw}, tmp_path / "claims.sqlite")
    authority._clock = lambda: 9_000
    grant = grant_for(
        decision(), private_raw=read_private_key(key), expires_at=10_000, field="decision"
    )
    with pytest.raises(AuthorityDenied):
        authority.verify(grant, operation())


def test_an_unknown_grant_field_is_refused(identity):
    key, _, _ = identity
    with pytest.raises(ContractError):
        grant_for(operation(), private_raw=read_private_key(key), expires_at=10_000, field="approval")


def test_docker_option_tokens_are_refused_as_images():
    """`-v@sha256:...` is parsed by Docker as a flag, not an image."""
    for hostile in ("-v@sha256:" + "d" * 64, "--privileged@sha256:" + "d" * 64,
                    "/etc/passwd@sha256:" + "d" * 64, "../../evil@sha256:" + "d" * 64):
        with pytest.raises(ContractError):
            build_operator_config(
                profile="default",
                workspace="/tmp",
                public_keys={"operator": public_key_token(b"\x01" * 32)},
                images=[hostile],
            )


def test_a_registry_with_a_port_is_accepted():
    document = build_operator_config(
        profile="default",
        workspace="/tmp",
        public_keys={"operator": public_key_token(b"\x01" * 32)},
        images=["registry.local:5000/team/gate@sha256:" + "e" * 64],
    )
    assert document["images"] == ["registry.local:5000/team/gate@sha256:" + "e" * 64]


def test_a_symlinked_key_is_refused(tmp_path, identity):
    key, _, _ = identity
    link = tmp_path / "linked.key"
    link.symlink_to(key)
    with pytest.raises(ContractError):
        read_private_key(link)


def test_the_plugin_surface_does_not_expose_signing():
    """The claim is about the tool surface, so check the surface itself."""
    import inspect

    from hermes_modernisation import interface

    source = inspect.getsource(interface)
    assert "operator_keys" not in source
    assert "grant_for" not in source
