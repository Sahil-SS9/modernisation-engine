"""Operator trust-root tooling: the grants it produces must satisfy the real verifier."""

import json
import os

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


def test_the_configuration_satisfies_the_real_operator_policy(tmp_path, identity):
    _, _, public_raw = identity
    source = tmp_path / "src"
    store = tmp_path / "store"
    workspace = tmp_path / "ws"
    for directory in (source, store, workspace):
        directory.mkdir()
    os.chmod(workspace, 0o700)
    document = build_operator_config(
        profile="default",
        workspace=workspace,
        public_keys={"operator": public_key_token(public_raw)},
        images=[IMAGE],
    )
    config = tmp_path / "operator.json"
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


def test_a_credential_directory_workspace_is_refused(tmp_path, identity):
    _, _, public_raw = identity
    source = tmp_path / "src"
    store = tmp_path / "store"
    source.mkdir()
    store.mkdir()
    workspace = tmp_path / ".hermes" / "ws"
    workspace.mkdir(parents=True)
    os.chmod(workspace, 0o700)
    document = build_operator_config(
        profile="default",
        workspace=workspace,
        public_keys={"operator": public_key_token(public_raw)},
        images=[IMAGE],
    )
    config = tmp_path / "operator.json"
    config.write_text(json.dumps(document))
    os.chmod(config, 0o600)
    with pytest.raises(ContractError):
        OperatorPolicy(config, "default", store, source)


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
