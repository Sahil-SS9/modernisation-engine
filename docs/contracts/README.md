# Behaviour contracts

A behaviour contract is the owner's written statement of what must not change. The
engine refuses to execute anything without one, and it cannot author it: a tool that
declares its own success criteria is checking nothing.

## `agent-peer-frame-codec.json`

The first real contract. It protects one rule in `hermes-walkie-talkie`:

> A frame is a four-byte big-endian byte length followed by the UTF-8 payload. A payload
> longer than the ceiling is refused with `OversizedError`; it is never truncated and
> never silently shortened.

- **Scope** `agent-peer-frame-codec`, track `uplift`
- **Allowed to change** `agent_peer/codec.py` — nothing else
- **15 cases**: 10 fresh inputs; three boundary cases (empty, exactly 65,536 bytes, and
  65,535 bytes — an empty payload alone cannot tell `>` from `>=`); two malformed cases
  (one byte over the ceiling, and a multibyte payload that is under the ceiling in
  characters but over it in UTF-8 bytes)
- **2 citations**: `encode_frame` and `MAX_FRAME_BYTES`, pinned to exact bytes and line
  ranges. Editing those lines after registration invalidates the contract; a *candidate*
  editing `codec.py` is the whole point and is compared against the recorded behaviour
  rather than refused

Expected outputs were derived by running the *current* code, not written by hand. That is
the point: the contract records what the code does now, so a later change can be proven
not to alter it.

Validated by the engine's own `validate_contract` against source digest
`64d462a4…3877`, registered on the trial job (revision 3), and its owner review signed
and accepted.

The extra boundary cases are not decoration. Against the earlier 12-case version, two
one-line mutations both passed every case: raising at `len(body) >= MAX_FRAME_BYTES`, and
comparing `len(text)` (characters) with the byte ceiling. With the 15-case version each
mutation is caught by a named case.

## What a contract needs

| Field | Requirement |
|---|---|
| `runtimes` | baseline and candidate, each an image pinned as `repo@sha256:<64 hex>` plus a literal argv |
| `allowed_paths` | 1–100 paths the candidate may touch; test and oracle paths are refused |
| `rules` | 1–100 rules, each citing real files with sha256 and line ranges |
| `cases` | 12–500, at least 10 distinct `fresh` inputs plus `boundary` and `malformed` |
| `planned_differences` | must be `[]`; only typed normalisations are supported |

The runtime argv must speak the `json-batch-v1` protocol: read
`{"schema_version":1,"cases":[{"id","input"}]}` on stdin, write
`{"schema_version":1,"results":[{"id","output"}]}` on stdout, in request order. The
harness can be supplied inline with `python -c`, which is how this contract avoids
modifying the target repository.

## Where the chain currently stops

Proven end to end: contract validated → registered (revision 3) → owner review signed and
accepted.

The next gate is **the baseline run**, not a proposal. `reviews.request(..., "migration")`
requires a `baseline_ref` and `proposal_ref` together, and `candidates.save_proposal`
requires `job["baseline_ref"]` with state `BASELINED` or `PLAN_REVIEW_REQUIRED`. The trial
job is at `BASELINE_AUTHORITY_REQUIRED` with no baseline, so the order is:

1. `prepare` with `phase="baseline"` → returns the exact operation;
2. sign that operation with `grant_for(..., field="operation")`;
3. `run` → baseline observation recorded;
4. author a proposal → migration review → `build` → candidate `prepare`/`run` → `compare`.

With model orchestration disabled, step 4 needs a deterministic adapter or the owner.
