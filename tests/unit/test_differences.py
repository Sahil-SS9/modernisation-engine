"""Typed contract normalisations and observed comparison disclosure."""

import pytest

from hermes_modernisation.differences import (
    apply_to_case,
    validate_approved,
    validate_entries,
)
from hermes_modernisation.jsonio import ContractError


def contract(*entries):
    return {"normalizations": list(entries)}


def test_typed_operations_apply_to_a_deep_copy():
    value = {"msg": "  hello  ", "n": 1.236, "temporary": True, "nested": {"x": 1}}
    normalised, applied = apply_to_case(
        contract(
            {
                "case_id": "c",
                "operations": [
                    {"op": "trim", "path": "msg"},
                    {"op": "round", "path": "n", "digits": 2},
                    {"op": "drop", "path": "temporary"},
                ],
            }
        ),
        "c",
        value,
    )
    assert normalised == {"msg": "hello", "n": 1.24, "nested": {"x": 1}}
    assert value == {"msg": "  hello  ", "n": 1.236, "temporary": True, "nested": {"x": 1}}
    assert [item["op"] for item in applied] == ["trim", "round", "drop"]


def test_missing_or_wrongly_typed_fields_fail_closed():
    with pytest.raises(ContractError, match="absent"):
        apply_to_case(
            contract({"case_id": "c", "operations": [{"op": "trim", "path": "nope"}]}),
            "c",
            {"msg": "x"},
        )
    with pytest.raises(ContractError, match="string"):
        apply_to_case(
            contract({"case_id": "c", "operations": [{"op": "trim", "path": "n"}]}),
            "c",
            {"n": 1},
        )
    with pytest.raises(ContractError, match="number"):
        apply_to_case(
            contract({"case_id": "c", "operations": [{"op": "round", "path": "n", "digits": 1}]}),
            "c",
            {"n": "1"},
        )


@pytest.mark.parametrize(
    "entry",
    [
        {"case_id": "c", "operations": [{"op": "regex", "path": "x"}]},
        {"case_id": "c", "operations": [{"op": "trim", "path": "*"}]},
        {"case_id": "c", "operations": [{"op": "trim", "path": "x.y.z.q.r"}]},
        {"case_id": "c", "operations": [{"op": "round", "path": "x", "digits": 7}]},
        {
            "case_id": "c",
            "operations": [
                {"op": "trim", "path": "x"},
                {"op": "lowercase", "path": "x"},
            ],
        },
        {
            "case_id": "c",
            "operations": [
                {"op": "trim", "path": "meta.name"},
                {"op": "drop", "path": "meta"},
            ],
        },
        {
            "case_id": "c",
            "operations": [
                {"op": "drop", "path": "meta"},
                {"op": "trim", "path": "meta.name"},
            ],
        },
    ],
)
def test_broad_overlapping_or_unknown_masks_are_refused(entry):
    with pytest.raises(ContractError):
        validate_entries([entry], {"c"})


def test_dropping_a_container_is_refused_so_it_cannot_hide_children():
    with pytest.raises(ContractError, match="scalar"):
        apply_to_case(
            contract(
                {
                    "case_id": "c",
                    "operations": [{"op": "drop", "path": "meta"}],
                }
            ),
            "c",
            {"meta": {"canary": "old"}},
        )


def test_approved_difference_shape_is_bounded():
    validate_approved([{"case_id": "c", "operations": [{"op": "lowercase", "path": "x"}]}])
    with pytest.raises(ContractError, match="Duplicate"):
        validate_approved(
            [
                {"case_id": "c", "operations": [{"op": "trim", "path": "x"}]},
                {"case_id": "c", "operations": [{"op": "trim", "path": "y"}]},
            ]
        )


def test_observed_comparison_discloses_only_contract_sealed_differences(tmp_path, monkeypatch):
    from test_behaviour_contract import contract_fixture
    from hermes_modernisation import observations
    from hermes_modernisation.baseline import evaluate_response, wire_id
    from hermes_modernisation.jsonio import dumps

    engine, job, contract = contract_fixture(tmp_path)
    contract["normalizations"] = [
        {"case_id": "malformed", "operations": [{"op": "trim", "path": "error"}]}
    ]
    engine.invoke("contract", {"job": job["job_id"], "revision": 0, "contract": contract})
    job = engine.invoke("status", {"job": job["job_id"]})

    def raw(attempt, changed):
        results = []
        for case in contract["cases"]:
            output = case["expected"]
            if changed and case["id"] == "malformed":
                output = {"error": " invalid "}
            results.append({"id": wire_id(attempt, case["id"]), "output": output})
        return dumps({"schema_version": 1, "results": results})

    baseline = evaluate_response(contract, "baseline_attempt", raw("baseline_attempt", False))
    candidate = evaluate_response(contract, "candidate_attempt", raw("candidate_attempt", True))
    assert baseline["failed"] == 0 and candidate["failed"] == 0
    evaluations = {"baseline_attempt": baseline, "candidate_attempt": candidate}
    monkeypatch.setattr(
        observations,
        "read_one",
        lambda store, job, ref, policy: evaluations[ref["attempt_id"]],
    )
    reference = {
        "schema_version": 1,
        "kind": "ObservationReference",
        "sha256": "c" * 64,
        "oracle_digest": job["behaviour_contract"]["digest"],
        "source_digest": job["assessment"]["source_digest"],
        "grade": "independently-observed-json-process-response",
    }
    job["baseline_ref"] = {
        **reference,
        "attempt_id": "baseline_attempt",
        "phase": "baseline",
        "passed": baseline["passed"],
        "failed": baseline["failed"],
    }
    job["candidate_observation_ref"] = {
        **reference,
        "attempt_id": "candidate_attempt",
        "phase": "candidate",
        "passed": candidate["passed"],
        "failed": candidate["failed"],
    }
    comparison = observations.comparison(engine.store, job, None)
    assert comparison["approved_differences"] == [
        {
            "case_id": "malformed",
            "operations": [{"op": "trim", "path": "error"}],
        }
    ]
    assert next(row for row in comparison["cases"] if row["id"] == "malformed")["same_output"] is True
    from hermes_modernisation.evidence_contracts import validate_comparison

    validate_comparison(comparison)


def _comparison_stub(tmp_path):
    """Minimal job/store for exercising the gap text without a full engine."""
    from types import SimpleNamespace

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("x = 1\n")
    from hermes_modernisation.identity import snapshot

    job = {
        "job_id": "j",
        "goal": "g",
        "repo": str(repo),
        "assessment": {"source_digest": snapshot(repo)["digest"]},
        "baseline_ref": {"attempt_id": "baseline_attempt", "phase": "baseline"},
        "candidate_observation_ref": {"attempt_id": "candidate_attempt", "phase": "candidate"},
    }
    contract = {"cases": [{"id": "c", "kind": "fresh", "input": {}, "expected": {}, "rule_ids": ["r"]}],
                "normalizations": [], "rules": [{"id": "r", "case_ids": ["c"]}], "scope": "s"}
    evaluation = {"cases": [{"id": "c", "input_digest": "i", "output": {"v": 1},
                             "matches_expected": True, "rule_ids": ["r"]}],
                  "passed": 1, "failed": 0}
    store = SimpleNamespace(contract_for=lambda job_id: contract)
    return job, store, evaluation


def test_mutation_gap_disappears_only_when_coverage_is_verified(tmp_path, monkeypatch):
    from hermes_modernisation import observations, mutants

    job, store, evaluation = _comparison_stub(tmp_path)
    monkeypatch.setattr(observations, "read_one", lambda *args: evaluation)

    monkeypatch.setattr(mutants, "build", lambda *args: {
        "coverage": "verified", "detected": 4, "total": 4, "missing_evidence": []})
    clean = observations.comparison(store, job, None)
    assert not any("mutation" in gap for gap in clean["missing_evidence"])

    monkeypatch.setattr(mutants, "build", lambda *args: {
        "coverage": "unverified", "detected": 3, "total": 4,
        "missing_evidence": ["One or more behavioural mutants were not detected"]})
    dirty = observations.comparison(store, job, None)
    gap = next(gap for gap in dirty["missing_evidence"] if "mutation" in gap)
    assert "One or more behavioural mutants were not detected" in gap
