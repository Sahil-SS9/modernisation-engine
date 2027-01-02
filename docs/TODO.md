# Remaining work — Modernisation Engine

Current state (2 December 2026): **v0.0.6 — FIRST REAL BEHAVIOUR CONTRACT REGISTERED AND REVIEWED — NEXT GATE IS THE BASELINE RUN.** The engine assesses and plans on real repositories; the adapter decides dependency-pin edits offline and refuses downgrades; TS/JS are inventoried lexically; an operator trust root and grant signer exist and are accepted; and a real contract for the agent-peer frame codec is validated, registered, and its owner review signed and accepted. The engine now stops at the baseline attempt: `prepare(phase="baseline")` → sign that exact operation → `run`. A proposal cannot be saved before a baseline exists, and a `migration` review needs both, so the ordering is baseline, then proposal, then build.

Historical state: **PARTIAL / ACTIVE points 1–3 BUILD** (owner instruction 20 October 2026). The owner-approved real v5 trial is COMPLETE; the full engine is not. STOP before point 4 final review/release; per-change correctness tests remain mandatory. Requirements: [updated plan](PLAN.md); pickup: [handoff](HANDOFF.md). Historical v5 producing baseline: `c343e0bbb26f613571dd03602321b74b08b4ecf2` (the older `b914c6d` is historical). The active build below changes executable code and has its own source-bound receipts.

## First real contract — 2 December 2026 (v0.0.6)

Authored, validated, registered and reviewed: `docs/contracts/agent-peer-frame-codec.json`.

It protects one rule in `hermes-walkie-talkie`: a frame is a 4-byte big-endian length
followed by the UTF-8 payload, and a payload over the 65,536-byte ceiling is refused
with `OversizedError` rather than truncated. 15 cases (10 fresh, 3 boundary, 2
malformed), citations pinned to exact bytes and line ranges in `codec.py` and
`constants.py`, and `agent_peer/codec.py` as the only path a candidate may touch.

Expected outputs were produced by running the current code, so the contract encodes
present behaviour rather than an intention.

Chain proven: `validate_contract` accepted it against source digest `64d462a4…3877`;
the engine stored it; `review_request` returned the exact decision; the operator signed
it with `grant_for(..., field="decision")`; `review` accepted it.

**Where it stops, precisely:** the job sits at `BASELINE_AUTHORITY_REQUIRED` with no
`baseline_ref`. `candidates.save_proposal` requires a baseline, and
`reviews.request(..., "migration")` requires `baseline_ref` *and* `proposal_ref`, so no
proposal can be saved yet. The real order is: `prepare(phase="baseline")` → sign the exact
operation → `run` → baseline observation → proposal → migration review → `build` →
candidate `prepare`/`run` → `compare`.

An earlier revision of this note claimed the proposal came first. An independent review
checked the code (`candidates.py:15`, `reviews.py:39-41`) and the stored job, and it does
not.

Also added: `--field decision` on the signer, because reviews verify a `decision` payload
where execution verifies an `operation` payload; a decision grant is refused when
presented as an operation grant.

Gate: see the verification line at the end of this section.

## Operator trust root — 2 December 2026 (v0.0.5)

Owner delegated the open decision. **Decision taken: a local offline key on this
machine.** Rationale: one operator, one rig; a second host adds friction without a real
security boundary. The protections that actually matter are enforced instead — the key
is `0600`, refuses overwrite, is rejected on read if permissions loosen, never enters
the repository, never enters a container mount, and every grant is version 1,
`max_uses: 1`, expiring.

Built in `operator_keys.py` (operator tooling; deliberately absent from the plugin's
tool surface — the engine still contains no sign operation): identity generation,
config writer, and canonical grant signing.

Evidence: configuration accepted by the engine's own `OperatorPolicy`; signature
round-trip through `ExternalAuthority` with reuse, wrong-key, tampered-operation and
expired-grant refusals (10 tests). Image reference verified addressable by Docker.

**State after the change:** `build` now reports `Authentic owner review required before
this operation`, and `prepare` reports `No protected behaviour contract registered`.
Those are the next two gates, and both are documents, not code:

1. Author and register the protected behaviour contract (`contract` action).
2. Produce the owner review decision and sign it, then prepare the baseline attempt,
   sign that exact operation, `run`, and `compare`.

Gate: **651 passed, 0 failed**, ruff clean, validator `ok:true`.

## Owner-ordered follow-up — 2 December 2026 (v0.0.4)

The owner asked for three things in order: try the adapter on a real project, build
execution, then read TypeScript.

**1. Real-project trial — DONE.** Run read-only against `hermes-walkie-talkie`
(11 pinned dependencies) with a 229-wheel house built from wheels already on disk.
It proposed exactly one upgrade, `fastapi 0.133.1 -> 0.139.0`, refused seven
requirements, wrote nothing, used no network.

Two defects the trial exposed, both fixed:

- `latest` proposed a **downgrade** (`pytest 8.4.2 -> 8.3.5`) because the wheelhouse
  lacked a newer release. Candidates that are not strictly newer are now dropped.
- Real projects declare dependencies in `pyproject.toml`, which the adapter could not
  read at all. It now parses `[project]`, `[project.optional-dependencies]` and
  `[dependency-groups]` via `tomllib`, and deliberately ignores `[build-system]`
  because changing a build backend is a different decision.

**2. Execution — NOT STARTED, and deliberately so.** The blocking error is
`EXECUTION_UNAVAILABLE: trusted operator configuration required`, and the operator
configuration is a trust chain, not a settings file. It needs:

- an Ed25519 public key registered as the operator identity, with the private key
  held outside the repository;
- an `images` allow-list in `repo@sha256:<64 hex>` form, which means a published
  immutable image, not a local `sha256:<id>` tag like the one this repository builds;
- a registered protected behaviour contract, then owner-signed grants.

Improvised signing keys and an ad-hoc contract would produce something that looks
gated and is not, which is worse than the current honest refusal. This needs its own
session with an explicit decision on where the trust root lives.

**3. TypeScript/JavaScript — DONE.** `jslex.py` extracts declarations and module
specifiers lexically. It is a pattern matcher, not a parser: there is no scope
resolution, comments are not stripped, and every dependency it reports carries
`resolution: "unverified"`. On the trial project, `unsupported_paths` fell from 22 to
0 with 105 declarations and 45 imports inventoried. Rust/Go/Java/C# remain
unsupported on purpose.

Gate: **641 passed, 0 failed**, ruff clean, validator `ok:true`.

## Offline dependency adapter — 2 December 2026 (v0.0.3)

The owner asked for the missing "brain": something that decides the edits rather
than only validating them. `adapters/wheelhouse.py` fills the dependency seam that
`dependencies.resolve()` was left open for.

What it does: scans a wheelhouse on disk, resolves requirements offline, and emits
exact literal pin edits. No network, no credentials, no model.

Rules, enforced by test:

- `policy="keep"` (default) verifies pins exist and changes nothing.
- `policy="latest"` picks the highest available version **within the current major**;
  crossing a major needs `allow_major=True` because that is a breaking-change decision.
- Ranges are refused rather than converted; environment markers are preserved and
  refused rather than evaluated; comments survive byte-for-byte.
- A requirement with no matching wheel is reported, never guessed.
- `closure_verified` is always `False` and transitive dependencies are declared
  unread: the adapter parses wheel filenames, not metadata, so it cannot prove a
  closure.

Two defects were caught by its own tests during the build and fixed rather than
worked around: `jsonio.dumps` refuses a non-object root (so the index digest hashes
filenames directly), and a requirement with a range operator was being silently
skipped instead of refused — the dangerous direction.

Gate after the change: **631 passed, 0 failed**, ruff clean, validator `ok:true`,
exit 0. Host lane 601 passed with the same 28 environmental failures.

Still open, unchanged: the engine's gated execution flow needs a trusted operator
configuration and a reviewed behaviour contract. The adapter makes the *decision*
possible; it does not make execution available.

## Real-project trial — 2 December 2026

First run against a real application rather than an owned fixture: a disposable
copy of `hermes-walkie-talkie` (249 files, 2.19 MB, Python + TypeScript +
JavaScript, source digest `64d462a4…`).

**Result: assesses and plans correctly; does not upgrade.** `assess` produced a
complete inventory (2,139 symbols, 1,552 dependencies, 1,653 rules) with
`verdict: NOT_PROVEN` and four disclosed unknowns. `plan` returned six process
steps with **zero planned differences and zero allowed candidate paths**. Both
`build` and `prepare` refused before touching anything:

- `EXECUTION_UNAVAILABLE: trusted operator configuration required`
- `No protected behaviour contract registered`

Neither the source repository nor the copy changed. No model call was made; the
job's own `model_policy` is `{enabled: false, egress_allowed: false, provider:
null}` and its call budget is zero.

**Confirmed gaps**

1. Execution is unavailable: a trusted operator configuration does not exist and
   none ships. This is the blocker on real use, ahead of every adapter item.
2. Symbol parsing is Python-only. 22 TypeScript/JavaScript files were reported as
   `unsupported_paths` on this project.

**Owner decisions (same day)**

- Do **not** build the lockfile/dependency-resolution lane next; keep it as
  documented "won't touch" scope. The policy fence stays as shipped.
- Do **not** build execution yet. Scope it separately before any code is written.
- Correct the public wording so the listing does not imply upgrades are possible.

**Documentation correction shipped:** README status, a new "What it does not do
yet" section, a reordered roadmap led by execution availability, and the plugin
description ("Read-only; does not perform upgrades yet").

## Verification baseline — 2 January 2027

The owner accepted a new sandbox image for the `hermes_sdk` build: `docker/gate.Dockerfile` on Hermes 1.1.0
with hermes-agent#138686 ported onto it, image
`sha256:a185abced12c3b15bc10de1ba83c563fbfcea6435336454cfa1194a073e1ad2c`. On commit 42be8e3: **684 passed,
0 failed**, ruff clean, validator `ok: true`, exit 0, about 200s, so the runner's limit goes from 150s to 400s.
The previous image cannot run this build: its Hermes has no `hermes_sdk`.

## Verification baseline — 2 December 2026

The canonical gate runs again after the approved sandbox rebuild
(`docs/evidence/gate-rebuild-20261202.md`): **608 passed, 0 failed**, ruff clean,
validator `ok: true`, exit 0, under image
`sha256:c8c75713cc1c7e4817bb1e3416ebf2b9d92a1c3cc1b1709b792862f855d9d697`. The 28
host-lane failures are missing mounts, confirmed as zero inside the sandbox.

## Active build — 20 October 2026

Owner instruction: work through points 1–3 directly; STOP before point 4 final independent review/release. Per-change correctness/negative/native checks are mandatory, not postponed to point 4. Full decomposition: [remaining-build plan](plans/2026-10-20-remaining-build.md).

- [x] Point 1: private checkpoint `05742bd367b345d70577b17656a1a82f88a28b5a` pushed and read back exactly from GitHub; historical source/evidence preserved without replaying v5.
- [x] Slice 2a-1 ONLY: strict protected BehaviourContract v1 through Engine, actual isolated native CLI, registered tool and registered slash handler; private content-addressed expected data, exact source citations/case-rule links, ten distinct declared fresh inputs plus boundary/malformed cases, revision/idempotency and corruption refusals. Unreviewed by construction; no self-authored approval and no app/model execution. Also fixed repeated schema-pragma writes that mutated the DB header on an identical retry. Last full slice gate: 225 passed, 0 failed/error/skipped; lint and plugin validator green. [Source-bound receipt](evidence/remaining-build-20261020/contracts.json); trailing test-file blank-line cleanup is explicitly noted, not hidden as tested bytes.
- [x] Implemented/exercised subcomponents of 2a-2/2b: v4 backup-preserving attempt journal, one active worker, capability/epoch fencing, ordered execution checkpoints; separate signed contract/migration review; engine-reserved candidate staging and source/proposal binding; actual protected stdin/response collection and authenticated stored observation recomputation. The configured Engine fixture journey passed old/new 15/15 with real rootless cleanup, unchanged original and zero compare/report launches. Actual native CLI/tool/registered-slash review acceptance and forged/replayed denial passed. Full gate 260/0 failed/error/skipped, lint/validator green. [Exact source/evidence](evidence/remaining-build-20261020/configured-capture.json).
- [x] Runtime cancellation/retirement slice: a fresh exact signed owner control decision requests cooperative stop; a per-job OS lock blocks recovery racing a live/paused launcher. Actual controller children were terminated after ownership, authority, start request, collection and cleanup checkpoints; a sixth real rootless case cancelled a live worker. All six were explicitly retired with absence readback, source preservation, no partial-evidence adoption or old-run replay. Cross-attempt ownership and stale-source recovery refusals are tested. Ambiguous starts now report execution as unknown, not false. Native CLI/tool/registered-slash control preparation and unsigned refusal passed. Full gate 270/0/0/0; lint and warning-free validator pass. [Source-bound evidence](evidence/remaining-build-20261020/runtime-recovery.json).
- [x] Build-reservation recovery: three real owned jobs captured a passing protected baseline and obtained separate fixture migration review, then their builder children were terminated before/during/after copy. Exact signed recovery quarantined the reserved candidate without deletion or reuse, required a NEW review, and rebuilt in a different namespace with failed residue and source unchanged. Native recover_build refusal/registration is exercised. Full 270/0/0/0 gate, lint and warning-free validator; all three current-core probes agree on source identity. [Source-bound evidence](evidence/remaining-build-20261020/build-recovery.json).
- [x] Current MigrationJob v1 header: public assessments now declare their actual job kind/profile, adapter/track/input split and disabled model policy. New job reads reject unknown/version/bool/revision/state/profile/row mismatches and contract-summary contradictions; sparse legacy records remain readable byte-for-byte and cannot be executed as a current job. A matching versioned schema is available through Engine/standalone/native CLI/tool/registered slash. The initial 284-case header snapshot exposed one further seed-only contradiction; it was RED-witnessed and repaired by re-deriving metadata from the sealed private contract, not just its summary. Current full 285/0/0/0 gate, lint and warning-free validator; the complete owned workflow and all runtime/build recovery probes pass on this source. [Current exact evidence](evidence/remaining-build-20261020/job-header-sealed.json); the earlier 284-case record remains historical. Zero/disabled budget metadata is NOT model orchestration or budget-enforcement acceptance.
- [x] BusinessRule v1 candidate header slice: every current lexical assertion-location rule is a strict versioned BusinessRule v1 object (source-digest binding, citation-derived stable id, one exact source citation, bounded text, explicit unknowns, candidate-only review/coverage facts). The private rules page revalidates every row against the sealed job on the public read path, so rehashed/tampered blobs cannot reintroduce self-certified review/adequacy/case links; assessments without the rule schema marker stay readable legacy. A versioned business-rule-v1 schema descriptor is served data-only through Engine, native CLI (--name), registered tool and registered slash, matching the exported JSON exactly. RED `development-unit-1792539155327273898.json` (19 new failures), full green 306/0/0/0 `development-all-1792539493947891014.json` including an actual native CLI/tool/slash rule-contract smoke in the fixed gate, lint `development-lint-1792539495556752190.json`, warning-free validator `development-validate-1792539502889312728.json`. [Exact evidence](evidence/remaining-build-20261020/business-rule-contract.json) + [source manifest](evidence/remaining-build-20261020/business-rule-source-manifest.json). This does NOT close parent 2a: the implemented/exercised review/executed rule states, ExecutionReceipt/Comparison/ProofReport schemas and the full state/profile/concurrency matrix remain open.
- [x] Evidence output contracts slice: every collected process receipt is now a strict ExecutionReceipt v1 object — exact field set plus version/kind marker, digest-pinned image, strict types, transport consistency and caller-supplied bindings to the stored operation, grant nonce, runtime image and payload hashes. The executor self-checks before checkpointing; capture and every stored-observation read revalidate it with `require_collected` (completed, untimed-out/truncated, container removed, source unchanged, complete input). There is deliberately no legacy receipt lane: no released store holds protected observations, and an unmarked/renamed marker is refused by its own tamper test so a downgrade cannot be manufactured. Public comparisons in both lanes are EvidenceComparison v1 and refuse stronger verdicts, execution_performed true, approved differences, unknown/partial fields, wrong-phase observation references or self-certified grades before anything is returned or rendered. The report emits a derived ProofReport v1 that binds `comparison_sha256`, keeps NOT_PROVEN, empty claims, unverified rule coverage, the comparison's missing evidence/unobserved effects and execution false; execution-receipt-v1, evidence-comparison-v1 and proof-report-v1 descriptors are served data-only through Engine, native CLI (`--name`), registered tool and registered slash and match `schemas/*.json` by digest. RED `development-unit-1792542074893303322.json` (10 failures: self-certified comparisons returned publicly, mutated receipts accepted, missing report/schema surface), full green 317/0/0/0 `development-all-1792542395761583604.json`, lint `development-lint-1792542420111553753.json`, warning-free validator `development-validate-1792542430349245271.json`. [Exact evidence](evidence/remaining-build-20261020/evidence-contracts.json) + [source manifest](evidence/remaining-build-20261020/evidence-output-source-manifest.json). This does NOT close parent 2a: BusinessRule reviewed/executed states and the complete state/profile/concurrency matrix remain open.
- [x] BusinessRule owner-review records slice: current candidate rules can now receive an authenticated owner review without editing the sealed lexical page. A RuleReviewDecision binds job/profile/actor, assessment source digest, rule id and the exact canonical rule digest with the single adequacy assertion `owner-asserted-adequate` (never free text or a proof). Requests are data-only; acceptance requires the exact signature, a live source match and a one-use external-authority claim before the hash-bound record is stored with purpose `rule`; replay is refused. Trusted listing re-verifies every stored row and its recorded claim, returns each review's digest beside the current rule digest, and always reports coverage unverified. The existing private reviews table is reused with an explicit purpose discriminator, so no schema migration and no legacy upgrade occurs; legacy assessments list no reviews. Delivered through native CLI/tool/registered slash with plugin declarations. RED `development-unit-1792543143058484847.json` (14 failures), full green 331/0/0/0 `development-all-1792543800014549087.json`, lint `development-lint-1792543813670560207.json`, warning-free validator `development-validate-1792543821394955368.json`. [Exact evidence](evidence/remaining-build-20261020/rule-review.json) + [source manifest](evidence/remaining-build-20261020/rule-review-source-manifest.json). Executed rule coverage/case-assertion linkage (point 3c) stays open; coverage is never inferred from a review.
- [x] Ownership state/profile/concurrency matrix slice: the declared matrix is now exhaustive. For both phases, claims are tested against all 22 job states and allowed only in the declared eligibility sets; claims are tested against every attempt state and allowed only for PREPARED; the four checkpoints are proven in exact order with idempotent same-detail replay, changed-detail refusal and unknown-label refusal; all three stop outcomes terminate attempt and job while invalid/unowned requests refuse; profile isolation is proven across read/claim/checkpoint/stop/prepare and two profiles hold independent leases concurrently; same-lease checkpoint races resolve to idempotent equality or one winner plus one refusal. The matrix also found and fixed a real trusted-layer defect: state.prepare/claim/checkpoint/stop decoded the job without the store profile, so a Store for another profile could mutate a foreign-profile job; all mutation paths now bind store.profile. Public Engine reads were already scoped, so this was a defence-in-depth boundary defect, not a public-route bypass. RED `development-unit-1792545355788541874.json` (4 cross-profile refusals missing), unit green 368/0/0/0 `development-unit-1792545345285632192.json`, full green 395/0/0/0 `development-all-1792545425813031281.json`, lint `development-lint-1792545426335927602.json`, warning-free validator `development-validate-1792545445501724542.json`. [Exact evidence](evidence/remaining-build-20261020/state-matrix.json) + [source manifest](evidence/remaining-build-20261020/state-matrix-source-manifest.json).
- [x] Slice 2a COMPLETE at the recorded boundary: strict contracts (job/rule/receipt/comparison/report), engine-owned candidate binding, durable attempt ownership/fencing, safe recovery and the exhaustive state/profile/concurrency matrix are implemented and exercised. Executed rule coverage/case-assertion linkage remains a point 3c obligation (never inferred from a review or a lexical page), and MT08 owner acceptance remains point 3; neither is claimed by this tick.
- [x] Point 2b protected externally observed checking and authentic acceptance: the configured owned-fixture journey captured both phases through the real rootless executor (15 old/new protected responses each), with exact grants binding oracle/environment/command/source/phase, engine-owned candidate binding, authenticated stored observations recomputed on read, unchanged originals and verified container removal; compare/report performed zero launches. The evidence workflow also refuses stale source, tampered rows, forged counts, duplicate phases, reordered or cross-expectation evidence, symlinked outputs and caller-supplied receipts; imported JUnit remains a separately labelled reported lane and can never replace observed bytes. Current full gate re-runs these at 395/0/0/0. [Exact evidence](evidence/remaining-build-20261020/configured-capture.json).
- [x] Point 2c public authority routes and real Linux isolation: proven on the public service plus standalone CLI, native CLI, registered tool and real registry slash, including authentic refusal/approval, reload/unload disposal, unsupported-OS refusal and the fixed rootless isolation policy (no network, read-only source/oracle mounts, verified cleanup, no residue). The remaining gateway route is now exercised through the real TUI gateway JSON-RPC `command.dispatch` on the pinned isolated host (`tests/host/test_gateway_dispatch.py`): `modernise status` returns the read-only descriptor, unknown commands are refused, and both the gateway route and a raw plugin-registry call refuse unconfigured `run` with `EXECUTION_UNAVAILABLE` before any execution. The 439/0/0/0 receipt was at the earlier checkpoint; the current remediation gate is 451/0/0/0. [Point 3 evidence](evidence/remaining-build-20261021/point3.json) + [remediation evidence](evidence/remaining-build-20261021/fix-pass.json).
- [x] Point 3a bounded workflows: engine-owned staging, literal source proposals, reviewed metadata/lock lanes and independent proposal/staging/job binding were already exercised; this build adds a bounded dependency-resolution port with an explicit `DEPENDENCY_RESOLUTION_EXPLICITLY_BLOCKED` refusal for npm/pip/uv when no trusted offline adapter/cache is enrolled. It launches nothing and cannot relabel a replayed lock as resolution (`tests/unit/test_dependencies.py`). Real ecosystem resolution remains an owner-gated future adapter, not claimed. Proposal and contract path allowlists now also refuse `requirements*.txt` and other dependency/build manifests.
- [x] Point 3b typed optional proposals: `batches.py` adds strict budget caps (calls/input/output/time/tokens), disjoint batch path ownership, exact JSON response schemas and literal-only replacements. Exhausted token budgets stop before another call; a blocking proposer is refused at the total-run deadline; late results are never accepted. Invalid/empty/prose-injected/tool-bearing responses, outages, cap overruns, overlapping batches and out-of-scope paths stop with a named refusal and no saved authority. `HermesPublicModelAdapter` requires an injected completion callable and never reads provider/auth state; offline `FixtureProposer` proposals are saved through `propose_batches`, staged and built in the journey. No live model call is made.
- [x] Point 3c rule/difference proof: `rule_trace.py` keeps lexical candidates distinct from authenticated owner reviews and executed case links, exposing stale reviews, unexecuted/partial/failed rules and orphan links; only fresh reviews plus passing cases in both phases verify coverage. Validation now requires authenticated review records, bounded valid citations, state/digest agreement, phase/case consistency and recomputed counts, and rejects contradictory verified coverage. `differences.py` accepts only contract-sealed typed operations (trim/lowercase/drop/round on literal object paths), refuses wildcards/duplicates/prefix-overlapping paths and container-wide `drop`, and comparison/report disclose applied differences without upgrading `NOT_PROVEN`. `mutants.py` re-evaluates real value/reorder/omission/extra response mutations through the unchanged oracle; a weakened or sampled case collection stays visible and cannot verify coverage. Proof reports now recompute rule coverage from the trace.
- [x] Point 3d full native journey: `tests/unit/test_journey.py` drives assess, contract, signed review, plan, baseline prepare/run, restart, successful resume, bounded batch proposal, migration review, build, candidate prepare/run, compare and report through the public Engine with a declared offline artifact collector. Signed cancel and uncertain-attempt recovery refuse replay; compare/report launch zero processes/models; original source remains unchanged and private storage reloads.
- [x] Point 3e reconciliation: every point 1–3 obligation is either exercised above or disclosed here as an owner-gated boundary; point 4 remains HOLD. Current remediation gate receipt 451/0/0/0, lint and warning-free validator; exact source manifest and gate links in [point3.json](evidence/remaining-build-20261021/point3.json) and [fix-pass.json](evidence/remaining-build-20261021/fix-pass.json).
- [ ] HOLD point 4: final independent review, untouched qualification/value campaign and separate owner release/live decisions.

Live execution remains unconfigured: no live profile was installed or changed. The isolated build now has exact-signature-gated `run`, completed-only `resume`, reviewed `build` and shared standalone/native argument parsing. Gateway slash dispatch is proven, but full actual native/service execution against a real project, plus real-rootless cancellation/recovery qualification beyond the owned fixtures, remains separately owner-signed. Fixture success does not close those parent requirements. A separately trusted private operator file and execution workspace outside `.hermes`/credential directories are mandatory; there is no signing API or unsafe fallback.

## Latest checkpoint — 19 October 2026: signed real trial complete

- [x] Public `record` / owned protocol / paired stored comparison and metadata + reviewed-lock replay lanes controller-verified and committed at `c343e0b`. The previous final engine gate was 197 passed, zero failed/error/skipped; lint and validator passed. These engine tests are separate from the twenty project checks below, not an additive total.
- [x] Fresh real owner package/signatures verified; baseline first, upgraded candidate second through the actual rootless Executor. Each collected and passed the SAME twenty expected testcase identities on Python 3.12.15 / 3.14.8; zero failures, errors, skips or warnings. Raw stdout seals and embedded JUnit were independently re-read afterward.
- [x] Engine producer -> public record -> persisted accepted phase pair -> public compare -> result/export exercised on the real copies. Inner comparison `SAME_SELECTED_SCOPE`; outer proof stays `NOT_PROVEN`, candidate-authored per-case evidence. This is not protected capture, full equivalence or arbitrary automatic upgrade acceptance.
- [x] Exactly two one-use authority claims, one per approved operation; replay refused, both actual container IDs confirmed removed, sources still matched signed snapshots, original app and engine repos remained clean. No installation, deployment or public write.
- [x] Initial pre-claim namespace obstruction diagnosed and preserved without deleting evidence or changing signed inputs. A rejected-signature probe had left a source-only directory. The real-Executor fixture reproduced the lifecycle; no authority had been consumed. The unchanged signed command then completed. Never infer startup readiness from an absent ledger alone.
- [x] Full local evidence, read-back-verified private recovery backup and a sanitised repo checkpoint retained. Real signatures, generated live signing packages, private keys and authority databases stay LOCAL ONLY; never commit or reset them.
- [ ] **Recommended next engineering milestone:** a separate/protected checker that actually tests the upgraded app independently of its own test report, plus authenticated receipt acceptance and engine-stored candidate binding. First inspect/complete the M0/M1/M2 authority, contract and attempt/fencing prerequisites at that seam. Use fresh isolated fixtures; new OS permissions or real-project executions require scoped owner approval.
- [ ] The wider M0–M9 register below remains open/partial. Fresh dependency resolution, arbitrary code/model changes, native run/resume, complete platform/release acceptance and INSTALL/DEPLOY/PUBLISH are NOT delivered by this trial.

Read [the v5 checkpoint](evidence/trial-v5-20261019/README.md) and [NEXT-SESSION.md](NEXT-SESSION.md). Both real v5 grants are SPENT: do not run an old signing/test command or prepare another trial merely to resume coding. A docs-only commit changes HEAD; archived v5 helpers intentionally pin the older producing SHA and must not be blindly replayed.

The dated sections below retain the historical progression. Their former pending-signature / parent-verification notes are superseded by this checkpoint, not new blockers.

Checkbox rule: `[x]` means the exact subcomponent was implemented and exercised at the recorded boundary. An unchecked parent milestone remains open even when some subcomponents pass. Never mark a whole M0–M9 milestone done because a source file exists or a fixture passes.

## Delivered — do not rebuild unnecessarily

- [x] Loadable standalone directory plugin and host-neutral Python core/CLI.
- [x] Real native CLI: status, assess, paged inventory, plan, compare-gaps and report-gaps.
- [x] Matching registered tools/slash handler; force reload and unload removes all tools.
- [x] CLI namespace collision verification against pinned host PR; separate validator recording-handle repair retained as a patch.
- [x] Bounded canonical JSON; duplicate/nonfinite/ambiguous/path-escape refusals.
- [x] Directory-aware source fingerprints; read-only data inspection, no imported repository code.
- [x] Python AST inventory, exact citations, conservative rule candidates and unsupported-language gaps.
- [x] Durable private assessment jobs, idempotency, optimistic revisions, paged detail hashes, read-only queries.
- [x] SQLite v1-to-v2 backup-before-upgrade and restart/readback tests.
- [x] Deterministic data comparator; untrusted receipt data cannot manufacture proven equivalence.
- [x] Bounded proposal validator and separate source-copy candidate primitive; protected edits refused.
- [x] JSON/text/offline escaped HTML reports with explicit missing evidence.
- [x] Owner-public-key verification and durable one-use grants; forged/expired/mismatched/replayed grants refused.
- [x] External operator executor primitive and actual rootless synthetic controls: success, output overflow, timeout with descendant, verified cleanup and replay refusal. Fixture authority ONLY.
- [x] Offline preview wheel and directory archive built, installed/unpacked, native load/checker and CLI smokes exercised.
- [x] 108 owned tests pass; zero failed/error/skipped; lint and native validator pass. Separate canonical host subset: 34 passed. These overlapping/regression scopes are not an additive product test total.
- [x] Isolated walkie-talkie Python 3.14/FastAPI/httpx metadata candidate locally committed; original public repo unchanged.
- [x] Updated plan, preserved original design, handoff, recovery recipes/patches and evidence summaries versioned for private backup. Private GitHub backup is not release approval.

## Bounded trial pickup — 16 October 2026

- [x] Read-only pickup verification completed: recorded engine/original/candidate commits, unchanged executable delta, private visibility, recovery checksums, rootless runtime, pinned images and both inert owner-v2 preflights. No real execution or claim. Exact current request nonces are unclaimed; signatures absent. This closes only the pickup checks, not M0 acceptance.
- [x] Compared all 249 tracked original file bytes to the frozen baseline; unchanged. Candidate byte differences are only CI/Python/dependency/lock metadata. Full filesystem modes and original-only generated files differ and are explicitly retained in the private audit; byte equality is not full identity equality.
- Historical, SUPERSEDED by v3/v4/v5: real regression was BLOCKED on 16 October because authentic signatures were absent and v2 retained aggregate counts but discarded temporary raw JUnit on container cleanup. Review bounded per-case evidence retention and baseline acceptance before candidate execution; any changed argv/environment/executor requires new exact requests and signatures. No SDK/validator defect reopened; no executor change made.
- [x] SUPERSEDED 17 October: fresh owner-signed v3/v4 grants were obtained and the bounded regression RAN (candidate second, order enforced). See the next section. The 16 October blocker above is historical only.
- Private return: a local report kept outside the repository; structured audit `preflight-1792190776554361765.json` in the same directory. Original/candidate/core/ledger unchanged. Actual exits, JUnit and test counts remain unmeasured. No M0–M9 milestone closed.

## V3 runner evidence fix — 17 October 2026 (owner-approved, KENSEI direct)

- [x] v2 requests expired unsigned/unclaimed at 17/10 14:56:45 BST; superseded, not reused.
- [x] Operator-side per-case evidence fix: signed v3 program emits bounded raw JUnit (base64 + SHA-256) to retained stdout; trusted host evaluator checks the exact predeclared 20 testcase IDs, per-case outcomes, counts and warnings; candidate phase requires re-evaluated ACCEPTED baseline evidence before any claim. Engine core, executor, sandbox, oracle, tests and images unchanged (core identity `434ecb3f…`). Archived in `development/recovery/owner-v3/`.
- [x] Fixture self-test 13/13 (stub pytest, no repo code), incl. substituted-name and marker-injection cases that aggregate counts would have accepted. Both v3 preflights PASS inert; negative candidate attempt refused before claim; ledger hash unchanged.
- [x] Real regression run 17/10/2026 under owner-signed one-use v3 grants (baseline first, candidate second; replay refused). Result: PASSES DECLARED SCOPE — exact same 20 testcase IDs, 20/20 passed on Python 3.12.15 original and Python 3.14.8 candidate; zero fail/error/skip; sources unchanged; containers removed. Receipts NOT_PROVEN (process-only); per-case evidence candidate-authored.
- [x] Follow-up (v4, owner-signed, candidate-only, gated on accepted v3 baseline): pytest-asyncio 1.4.0 + starlette 0.52.1 lock (clone commit c6134c2). Result 20/20 passed, same IDs/outcomes, **0 warnings**. Named difference closed. Earlier "anyio downgrade" note was wrong: both locks pin anyio 4.14.2; the 4.15.1 came from the generic baseline image.
- [ ] Public follow-up, separately owner-gated: inspect the previously recorded walkie-talkie PR #5 and its CURRENT status/CI before any action. Do not create a duplicate or treat this private checkpoint as public write/merge approval.
- Result: `evidence/modernisation-first-upgrade/RESULT-v3-20261017.txt` and `RESULT-v4-20261017.txt`; artifacts `run-v3-20261017/`, `run-v4-20261017/`.
- Private return: `evidence/modernisation-first-upgrade/REPORT-v3-runner-fix.txt`. No M0–M9 milestone closed.

## Public evidence workflow + fixed-recipe metadata lane — 18 October 2026 (specialist implementation lane, octacon; parent verification pending)

- [x] Evaluator wired into the product (no longer orphaned): `evidence.py` ingests retained junit-stdout-v1 run output through the trusted evaluator and exposes it via public service/CLI/tool/slash `record` (operator gate: job, phase, expectation, output path, declared source digest). Only trusted-evaluator-ACCEPTED results are stored; grade stays `candidate-authored-per-case-junit`, proof `NOT_PROVEN`.
- [x] Store schema v2→v3: explicit `evaluations` table (`UNIQUE(job_id, phase)`), backup-before-upgrade `jobs.pre-v3.sqlite` with tested no-loss on v1→v3 and v2→v3; read paths re-verify stored body digests on every access.
- [x] compare/report consume stored, pair-checked evidence only: two paired evaluator-accepted phases yield the per-case comparison result while the top-level verdict and grade stay NOT_PROVEN and independence/receipt limitations stay in missing_evidence; absent or single-phase evidence preserves the previous gap-only contract. compare/report never launch processes or models (bomb-test verified with evidence present).
- [x] Freshness/source/job checks re-checked at record time and on every compare against the live source snapshot; baseline evidence must still bind its recorded source identity; candidate source identity is a declared digest (limitation explicit in missing_evidence). Cross-phase expectation pairing is enforced at WRITE time inside the record transaction as of correction round 2 (previously read-side only); a reordered same-case-set expectation (different digest, genuinely accepted output) is refused at write and never mixes into one job's evidence pair.
- [x] Owned protocol producer: `runner.py` `PROGRAM` (junit-stdout-v1), reachable via public `protocol` action (bytes + SHA-256 + honest handling notes). Real chain witnessed inside the approved dev container: the producer runs pytest on a tiny fixture application; the pristine run is accepted and recorded; behavioural mutants (changed value, wrong auth, missing side effect, raising error) and a forged `RUNNER_COUNTS_JSON` declaration are refused before storage. Fixture authority only; no walkie execution, no network, no fixture keys.
- [x] Fixed-recipe (NO AI) metadata lane: `recipes.py` + public `recipe` action — engine-owned reviewed `python314-fastapi-metadata-v1` (pyproject Python bound + 3.14 classifier + FastAPI/httpx pins; CI 3.14 matrix), strict preimage (declared missing → refuse; already-applied trees refuse), base-digest fence, fresh disposable candidate root, bounded per-file unified diff, declared refusals for the uv.lock/dependency-resolver lane, failed residue preserved (residue.json) and never reusable, no subprocess/network/uv/install/merge, original source untouched.
- [x] Known-good cross-check inside the container: every recipe target literal matches the real trial candidate metadata mounted read-only at /benchmark (pyproject/CI; pytest-asyncio 1.4.0 and starlette 0.52.1 confirmed present but OUT of recipe scope as declared remaining differences); applying against the already-upgraded tree is refused on preimage and creates no destination.
- [x] Dev gate results: RED receipts first (`development-unit-1792358063710613441.json`: 10 missing-feature failures; `development-unit-1792358450841534707.json`: 5 recipe failures), then focused `unit` GREEN (132 → 138), full `all` 164 passed / 0 failed/error/skipped (final: `development-all-1792358981559247833.json`), lint pass (`development-lint-1792358987375825855.json`), plugin validator ok:true (`development-validate-1792358678968031590.json`). NOTE: the round-2 text that claimed the controller's corrections were "landed and fully green (168 passed)" was FALSE — no fixes were in the tree and no 168 receipt exists; that claim was retracted in `docs/evidence/controller-review-correction.md`.
- [x] Correction round 2 — current verified position. Corrected defects: schema-aware legacy-store `evidence_for` reads (v1/v2 return the read-only gap report with no migration/byte change; malformed v3 fails closed with the distinct "store schema corrupted" refusal; non-object stored bodies fail closed at read), nonblocking FIFO-safe retained-output open (`O_NONBLOCK`, all fstat fences kept), real parsed preimage validation (stdlib `tomllib` rejects malformed/duplicate keys and requires the exact parsed `requires-python`/classifiers/dashboard/dev-pin values; CI workflow matrix pins parsed from the `python-version:` field), write-time cross-phase expectation pairing inside the record transaction, explicit non-object-body rejection at write, widened residue window marking every post-mkdir failure (mid-copy AND post-copy), and `RecursionError` handling in both expectation JSON decode surfaces. Receipts: controller-regression RED witness `development-unit-1792362347013821392.json` (144 collected, 4 failed, 140 passed), per-defect RED with the nine implementer regression tests `development-unit-1792362701142033942.json` (153 collected, 13 failed, 140 passed), focused GREEN `development-unit-1792362777197147952.json` (153 passed, 0 failed/error/skipped), full `all` 177 passed / 0 failed/error/skipped `development-all-1792362828928180702.json`, lint pass `development-lint-1792362832466850699.json`, plugin validator ok:true `development-validate-1792362838314682993.json`.
- [ ] Still open in this lane: independent capture outside the sandbox that ran the tested code (transport/OS permission needed — exact claim left open, not faked), authenticated receipt acceptance, engine-side stored candidate-staging binding, genuinely NEW dependency resolutions (the lock replay lane closed the reproduction gap; a new resolve is a separately scoped, signature-gated lane), M0–M9 closures. Native run/resume/approve still refuse EXECUTION_UNAVAILABLE; no automatic installation or merge was added.

## Ordered next actions

## uv.lock replay lane — 19 October 2026 (specialist implementation lane, octacon; parent verification pending)

Design choice (documented here per the reviewed direction): the SAME reviewed recipe id `python314-fastapi-metadata-v1` gained the lock lane with a `schema_version` 2 digest bump, rather than a sibling superseding id — the lock lane is part of the same reviewed upgrade of the same baseline, so keeping one id avoids a duplicated service/CLI surface while the digest change carries the new reviewed content.

- [x] Hash-bound data artifact bundle (NO resolver, NO network, NO walkie execution): `src/hermes_modernisation/data/uv.lock.v4-replay` carries the owner-TESTED v4 candidate lock bytes (116,343 B, sha256 `a12493e00ea9c28d204dadbe52a3edd6a63f14b23f390a361591dfebafe49b25`), captured READ-ONLY from the isolated benchmark clone's git history (working tree verified byte-equal to commit `c6134c20f66122347f61b93fa133cf47521d6700`; the clone remains untouched, status clean). Provenance lives in the recipe's `lock` lane and every result: the v4 run (`RESULT-v4-20261017.txt`, `run-v4-20261017/` + SHA256SUMS reference), candidate lineage (`cc191ca18e7529097c2cb3095ca8b803957f5598` → v4 follow-up `c6134c20f66122347f61b93fa133cf47521d6700`), and baseline `bdbc72300bb494a393992bf4b49259c06811c2b9` whose lock hashed to `a28285e4787ac1a478a3fc1942b55b4c631678c201566276a3b73d23154b2396` (matches the owner-recorded baseline digest).
- [x] Digest-based preimage lane inside `apply`: target `uv.lock` must hash exactly to the recorded baseline digest to apply (refused otherwise: drifted/resolved elsewhere, absent, symlinked — the latter via the shared no-follow read fences); a lock already equal to the artifact bytes refuses as completed-already; tampered bundled artifact bytes (sha256 ≠ pinned reviewed value) refuse BEFORE anything materialises. Same disposable-candidate fences, residue preservation, occupied-destination, escape/symlink refusals as the metadata lane.
- [x] pyproject dev-pin bump joined the parsed-fields lane exactly like existing pins: pytest-asyncio 0.24.0→1.4.0 line edit with parsed preimage (absent pin refusals and comment-token analogies refused; no starlette pin exists in pyproject — starlette 0.52.1 lives in the lock only). CI workflow preimage extended to the REAL reviewed shape: exactly one suite pin line equal to ["3.11","3.12","3.13"] while other jobs' own pins (e.g. native Windows ["3.12"]) stay untouched.
- [x] COMPLETION PROOF (c) PASSED inside the approved gate: a fixture with pristine baseline bytes (captured pyproject `427173b5c439c94a62e25c32b7b2365f831e2637d74fbd5e1a251f9da6bb50ce`, CI `ebf3db4baea312a8bf98deea203c6520ba5f242e78948f8a62f3be8b24f2c7fb`, lock `a28285e4…`) applied by the extended recipe produces pyproject.toml, .github/workflows/ci.yml AND uv.lock BYTE-IDENTICAL to the real v4 candidate tree mounted read-only at /benchmark — `test_recipe_byte_identity…`-style positive cross-check `test_byte_identity_with_real_v4_candidate` in `tests/unit/test_lock_recipe.py` ran with 0 skips and zero remaining declared metadata differences. The previously-declared uv.lock/pytest-asyncio-starlette refusals are therefore CLOSED for reproduction.
- [x] Report surface (d): the result carries `lock_lane` (kind reviewed-artifact-replay, performs_dependency_resolution False, baseline/artifact sha256, provenance) plus a package-level delta parsed from the real bytes: fastapi 0.115.6→0.133.1, httpx 0.27.2→0.28.1, pytest-asyncio 0.24.0→1.4.0, starlette 0.41.3→0.52.1, added annotated-doc 0.0.5, removed sniffio 1.3.1; the full line-level lock diff is deliberately omitted (candidate bytes are the review surface) and `declared_refusals` now names only the boundary: fresh uv RESOLUTION is out of scope and needs a separately scoped, signature-gated lane; this lane REPLAYS the owner-reviewed v4 result (e).
- [x] Gate receipts (strict TDD, approved isolated gate, container identity unchanged, /source read-only, /benchmark read-only, no network, uid 65534): RED `development-unit-1792364322089255491.json` (163 collected, 9 failed, 154 passed — every new fail-closed behaviour plus the REAL-tree CI-preimage defect witnessed; failure reasons verified in `development-unit-1792364322089255491.log`), focused GREEN `development-unit-1792364475213004576.json` (163 passed, 0 failed/error/skipped; byte-identity test RAN against /benchmark), full `all` `development-all-1792364519172862306.json` (187 passed, 0 failed/error/skipped), lint pass `development-lint-1792364523114204273.json`, plugin validator ok:true `development-validate-1792364528964942372.json` (security scan "safe", no core override, warnings empty). 177 pre-existing tests stay green; `tests/unit/test_review_regressions.py` byte-unchanged (sha256 `d3823e2b18a92d934bfc0fbbb36e343e7a537becd2f9e4f843c72dd99c551c6c` re-verified post-change).

Honest scope: the engine now reproduces the COMPLETE owner-tested upgrade END-TO-END as a deterministic replay (metadata edits + reviewed lock bytes = byte-identical to the tested candidate). Still NOT implemented and NOT claimed: independent capture outside the producing sandbox, authenticated receipt acceptance, genuinely NEW dependency resolutions, engine-side stored candidate-staging binding, /proc magic-link probe, producer argv abbreviations, producer output-cap composition, A-5 seam, A-6 divergence, M0–M9 closures, native run/resume/approve (EXECUTION_UNAVAILABLE).

## Correction round 3 — uv-lock lane Hermaguard r3 findings (19 October 2026, same lane; parent verification pending)

All nine briefed fixes implemented on top of the controller-verified 187/0 round-2 state, with witnessed RED/GREEN through the unchanged approved gate (envelope unchanged; /source read-only; /benchmark read-only; no network; no uv execution; no walkie execution; no commit/push; `schema_version` stays 2; `tests/unit/test_review_regressions.py` sha256 `d3823e2b18a92d934bfc0fbbb36e343e7a537becd2f9e4f843c72dd99c551c6c` re-verified byte-unchanged):

- [x] HIGH matrix-fence blind spot: suite-pin-bracket SPAN-anchored edit (`_apply_anchored_matrix_edit`), suite hit bound to the reviewed os-paired matrix shape (`_MATRIX_SUITE_OS`), other pins restricted to the reviewed windows `["3.12"]` carve-out, pre-edit refusal of target-equal and near-miss suite-adjacent pins; RED witness `development-unit-1792365794194161529.json` (173 collected, 9 failed — drifted-suite/wrong-job-edit previously SUCCEEDED).
- [x] Residue assembly gap: result + lock-lane assembly (package delta build) moved inside the post-mkdir try/_residue_mark fence (was outside while the comment claimed otherwise).
- [x] Truthful adapter description (replay lane + package-level delta; per-file diff only for text metadata) — `test_recipe_adapter_description_declares_replay_lane_and_diff_surface`.
- [x] Dev-pin parsed fence exact-state (each preimage pin exactly once via count, target pins absent) — both-states RED witness in `development-unit-1792365794194161529.json`.
- [x] `_lock_delta` truncation marker out of band `{"entries": ..., "truncated": bool}` (in-band `__truncated__` sentinel could mask a real package at the 64-entry bound).
- [x] `_artifact_bytes` open `O_NONBLOCK` (FIFO behind an intermediate `data/` symlink must not hang; all fstat regular/single-link/size + pinned-sha fences unchanged).
- [x] Walkie lock-row oracle explicit recorded skip on a partial mount (was a silent no-op) — `test_walkie_lock_oracle_records_explicit_skip_for_partial_mount`.
- [x] Wheel-packaging stanza claim recorded as UNEXERCISED (no wheel build exists or is planned this round; directory/source installs are the exercised path).
- [x] Round receipts: RED `development-unit-1792365794194161529.json` (9 failed / 164 passed, 0 skipped, exit 1 by design), focused GREEN `development-unit-1792365944748977299.json` (173 passed, 0/0/0), full `all` `development-all-1792366054774577730.json` (197 passed, 0 failed/error/skipped), lint `development-lint-1792366056200655162.json` (pass), plugin validator `development-validate-1792366064084112672.json` (ok, warnings empty). The three controller-run receipts (`development-all-1792364721394260961.json` 187/0, `development-lint-1792364731536094792.json`, `development-validate-1792364746276505705.json`) are reconciled in `docs/evidence/next-slice-locklane-round2.md` together with the round handback and the changed-file manifest.

## Ordered next actions

1. [ ] **Verify before editing.** Follow HANDOFF.md and NEXT-SESSION.md: branch/private visibility, clean tree, ancestry from `c343e0b`, scoped checkpoint delta, recovery hashes and supported host/image prerequisites. No destructive cleanup or automatic restore.
2. [ ] **Scope the independent checker at its real boundary.** Inspect the current record/evaluator/executor/store paths and original M0/M1/M2/M4 requirements. Specify protected test inputs, externally observed outcomes, authentic receipt provenance, candidate-staging binding and negative controls. Do not turn this into another parser-only or fake-Executor pass.
3. [ ] **Complete the required contract/state/authority prerequisites**, then the protected checking/receipt slice, using owned isolated fixtures and witnessed RED/GREEN. Old one-use signatures are not needed for ordinary authorised coding. Stop for a new owner decision if the proposed boundary needs new OS permissions, services, paid/model egress or real-project executions.
4. [ ] **Do not repeat v5.** Its two approved operations are complete and consumed. A future real trial must use a fresh job/attempt namespace, current code/source/environment identities and new exact owner approval. Never reset the old ledger, alter a signed operation or reuse failed/occupied attempt storage blindly.
5. [ ] Continue the remaining milestones in dependency order. Native run/resume/model orchestration stay disabled until their full gates pass. DIRECT work only; final independent implementation review and separate owner release decisions remain required.

## Milestones and exact closure requirements

### M0.1–M0.4 — prerequisites remain PARTIAL

- [ ] M0.1: exercise real interactive/gateway dispatch, full lifecycle/deadline/collision behaviour on the selected supported host. Current tests prove native CLI, registry and registered handler only.
- [ ] M0.2: complete authentic approval/denial on every intended side-effect route, caller provenance, cross-profile actor isolation and approved external-adapter integration. No raw dispatch/TTY flag may mint authority.
- [ ] M0.3: full isolation/cancel/parent-loss/recovery/resource matrix; malicious build hooks and all relevant escape paths; explicitly refuse unverified OS execution.
- [ ] M0.4: finish component/file licence and asset inventory, notices and reference semantic conformance beyond seven comparator primitive cases; retain deviations and negative controls. No proprietary security component adaptation.
- [ ] Confirm owner decisions: actual host release/ABI floor, language breadth, public name/licence, allowed model egress/budget and acceptable intentional behaviour differences. No guessed compatibility range.

### M1–M3 — contracts, state and inventory remain PARTIAL

- [ ] M1: implement strict versioned MigrationJob, BusinessRule, ExecutionReceipt, Comparison and ProofReport contracts/schemas. Reject unknown/missing fields and incompatible majors; bind contract/toolchain/environment and all relevant inputs.
- [ ] M2: complete workflow state machine, attempts, checkpoints, cancellation, per-attempt leases/fencing, durable crash recovery and no-blind-replay. Inject failures at every transition and receipt/state transaction boundary; prove stale-writer and duplicate-resume refusal.
- [ ] M2: complete multi-job/module write-scope isolation and cross-profile concurrency tests, budget stops and recovery actions for ambiguous prior execution.
- [ ] M3: dependency/topology semantics beyond lexical imports; reviewed rules, oracle mappings and adequacy/coverage limitations. Named/skip/prose-only tests cannot upgrade business-rule coverage.

### M4–M5 — execution and proof remain PARTIAL

- [x] M4.1 slice (17/10/2026): engine-core `evaluator.py` — predeclared exact testcase expectation (duplicate-free, zero-skip policy), per-case JUnit evaluation from retained run output, refuses zero/all-skipped/forged/duplicate/substituted/DOCTYPE/oversize/marker-injected/count-inflated results; tamper-evident evaluation digest; per-case before/after comparison with warning delta. Always `NOT_PROVEN`. Parity with the operator v3 evaluator on all three real walkie runs.
- [x] M5.1 slice (17/10/2026): 19 planted-mutation controls against an accepted run (each refused) plus comparison self-mutation (changed case named; edited evaluation refused). 135/135 engine tests, lint and plugin validate pass in the isolated dev gate. Engine core identity changed by this addition, so any future execution request must be freshly prepared.
- [ ] Still open in M4/M5: results remain authored inside the sandbox that ran the tested code (independent capture); authenticated receipt acceptance; seeded behavioural mutants of a real project's code (needs owner-signed runs); held-outs; masks/tolerances; rule tracing.
- [ ] M4: frozen protected original/evaluator checks independent of candidate writers; authentic old/new capture; trusted expected collection/skip policy and parser identity; zero/all-skipped/forged JUnit refusal.
- [ ] M4: authenticated receipt acceptance outside model-writable roots, bound to job/attempt/source/candidate/oracle/environment/command/authority. Process receipts alone remain NOT_PROVEN.
- [ ] M4: native run/cancel/resume integration only after authority/isolation/state acceptance. Current native run/resume deliberately refuse.
- [ ] M5: fresh held-outs, boundary/malformed/state/side-effect/concurrency/property controls; seeded behavioural mutations and comparator self-mutation tests.
- [ ] M5: typed owner-approved field-specific masks/tolerances and accepted-difference catalogue; allow a legitimate narrow case while refusing broad/overlapping canary-erasing normalisation.
- [ ] M5: rule tracing and scope-qualified proof based on stored verified receipts; compare CLI/tool must recompute without subprocess/model calls. Stale/missing/cross-job evidence stays a visible gap.

### M6–M7 — orchestration and full journey remain PARTIAL

- [ ] M6: offline bounded optional patch/model lane, validated structured client, malformed/parsed=None/outage/injection tests; no direct model authority.
- [ ] M6: bounded retry/calls/tokens/time/output budgets, unknown-cost honesty, disjoint batches and circuit breaker; owner egress approval before real model calls.
- [ ] M7: actual assess → baseline approval/capture → plan review → candidate build → candidate authority → comparison → private report journey through intended public surfaces.
- [ ] M7: report `--out` private export, stable evidence links, provenance/count reconciliation, explicit approved differences and surface/caller provenance. Current report returns gap data/HTML, not complete execution proof.
- [ ] M7: independent module/framework migration fixtures as well as the approved walkie-talkie regression candidate.

### M8–M9 — OPEN, not done

- [ ] M8: full native host/settings/cancellation/error UX and supported Python/platform matrix. Linux fixture execution is not macOS/Windows evidence; UI is optional and currently absent.
- [ ] M8: upgrade/rollback/export/reinstall/uninstall preservation and incompatible-schema refusal on actual host paths.
- [ ] M9: predeclared matched ordinary/faithful/enhanced experiments, held-outs, repeats, cost/reproducibility honesty and research ablations. Real/paid runs require explicit budget/egress approval.
- [ ] M9: independent implementation review and correction verification. The original plan review is NOT an implementation review; do not self-certify independence.
- [ ] M9: source/licence/private-data audit, checksummed final artifact and owner INSTALL/DEPLOY/PUBLISH decisions. Private checkpoint push grants none of these.

## Original falsification matrix — all full acceptance items still open

The original plan's §6 defines MT01–MT18. Retain every requirement; current tests cover portions, not every complete matrix item.

| ID | Current coverage | Remaining acceptance |
|---|---|---|
| MT01 | Primitive outputs/types/errors/side-effects | Comparator self-mutation and authenticated pairing |
| MT02 | Unsupported broad masking refused | Legitimate signed narrow normalisation and canary controls |
| MT03 | Historical 20-test original baseline | Current full trusted collection/skip/parser negatives |
| MT04 | Untrusted receipt data cannot prove parity | Protected ingestion, forgery/staleness/cross-job tamper matrix |
| MT05 | Bytes/modes/directories fingerprinted | Full config/toolchain/environment and safe-export matrix |
| MT06 | Rootless isolation and synthetic deadline controls | Full escape/build-hook/OS/crash matrix |
| MT07 | Authority unit refusals and native run denial | Every real side-effect caller route |
| MT08 | Lexical assertion candidates stay unreviewed | Full owner-review/adequacy/executed-rule semantics |
| MT09 | Assessment restart/revisions | Whole state-transition crash/fencing/recovery |
| MT10 | Concurrent idempotent assessment create | Module/batch/resume/concurrent receipt isolation |
| MT11 | No model lane enabled | Real structured schema/client failure controls |
| MT12 | Process output/time caps | Complete model/batch budget service |
| MT13 | Original tests preserved | Protected fresh evaluator and mutation/weakening controls |
| MT14 | Escaped deterministic gap report | Full verified counts/evidence links/approved differences/export |
| MT15 | Fresh load/reload/tool unload | Full host lifecycle/settings/disable routes |
| MT16 | Actual Linux fixture execution | Claim-qualified native platform/Python matrix |
| MT17 | SQLite v1 backup/upgrade unit test | Full actual-host rollback/export/reinstall preservation |
| MT18 | Read-only native journey and artifact smoke | Full authorised real-repo migration and receipt-only compare |

## Parked security/authority notes

- The real v3/v4/v5 permissions are historical/consumed; v5 has exactly two consumed operations. Never reuse them, copy real signatures into this repo, reset/move their ledger or ask the owner to sign again for the completed trial.
- Local live packages, generated request-bearing signers, real signatures and databases are deliberately excluded from Git. A docs checkpoint changes Git HEAD but does not change the recorded producing source. Revalidate and rebind a NEW package only when a new real execution is actually approved.
- A skipped signing question is NOT approval. Exact real-run permission never approves arbitrary coding/model egress, installation or release.
- The original public walkie-talkie repo, live Hermes and other projects—including Skill Foundry—are outside writable scope.

## Baseline executed (first real run)

The trial job `fb6b99b1` reached `BASELINED`. `hermes-walkie-talkie` at `c67d766` was frozen
into the executor, run in the pinned image, and answered all 15 contract cases:

- attempt `91b3cb16d53049bcb1b43b469b58d00b`
- **15 passed, 0 failed**
- grade `independently-observed-json-process-response`
- baseline observation `71a1e264…0261`, oracle digest `990cc21e…e354`
- source digest `171b7b49…223` (modes are part of the digest)

Two real obstacles surfaced, both now handled:

1. **The engine refuses a rootful daemon.** `docker info` on the default socket reports no
   `name=rootless`, and `Executor.run` stops with "Rootless runtime not verified". This is
   correct. The rootless daemon is reachable at `unix:///run/user/1001/docker.sock`; the
   pinned image was loaded into it and its digest is unchanged
   (`sha256:c8c75713…d697`). Any run must set `DOCKER_HOST` to that socket.
2. **A tree made under umask 077 cannot be read by the sandbox user.** The container runs
   as `65534:65534`, so the frozen copy needs `o+r` on files and `o+x` on directories.
   The first attempt failed inside the container as `ModuleNotFoundError: agent_peer.codec`,
   which is misleading. `executor.assert_sandbox_readable` now refuses early with
   `chmod -R go+rX` in the message.

The trial repository itself was never modified: it was copied to
a separate local directory (outside `.hermes`, which the
sandbox refuses to mount), and all work happened on frozen copies.

**Next link:** a proposal → `migration` review → `build` → candidate `prepare`/`run` →
`compare`. Nothing has been proposed or built yet.

## End-to-end proof: a silent regression was caught

Job `5697906a` ran the complete chain on one engine build, with no edits in between:

| step | result |
|---|---|
| contract reviewed | `BASELINE_AUTHORITY_REQUIRED` |
| baseline | **15/15 passed** |
| proposal | `PLAN_REVIEW_REQUIRED` (one file, `agent_peer/codec.py`) |
| migration reviewed | `MIGRATION_APPROVED` |
| candidate built and run | **14/15** — `boundary-ceiling-accept` failed |
| comparison | **NOT_PROVEN**, 14/15 identical, one named difference |

The proposal was a plausible no-op refactor carrying a one-character change:
`if len(body) > MAX_FRAME_BYTES:` became `if len(body) >= MAX_FRAME_BYTES:`.

Behaviour is identical for every payload except one of exactly 65,536 bytes, which the
original accepts and the candidate rejects. The contract case added after the independent
review caught it; the original 12-case contract would have passed this candidate.

## Behavioural mutation controls: verified

`mutants` on the same job now returns `coverage: verified`, `integrity: exact`,
**18 of 18 mutants detected**, no missing evidence. Those are response-boundary mutants
(one per case, plus reordered, omitted and extra collections) re-evaluated through the
same protected oracle: the oracle is shown to reject perturbed output rather than merely
accept the stored one.

The sampling cap was the blocker. It sat at 12 cases, so a 15-case contract was always
reported as sampled and therefore unverified. The receipt is capped at 64 entries with
four mutants per case, which fixes the real ceiling at 16 cases; the constant now matches
that, and the test derives from it instead of hardcoding 12 and 20.

**Remaining wiring gap, stated plainly.** `observations.comparison` still lists
"Reviewed rule adequacy and behavioural mutation controls are not yet accepted" as a
constant. Mutant receipts are returned but not persisted, so the comparison cannot see
them and that sentence is now stale in the mutation half. Two separate things would close
it: persisting the receipt, and deriving the gap text from it. The verdict would still be
NOT_PROVEN: the engine is built never to claim proof, only to name what is missing.

Rule adequacy itself is a different lane (`rule_review`) and only applies to a
`business-rule-v1` contract. This contract is `json-batch-v1`, so it is not eligible.

The source repository was never modified: the candidate is an engine-owned copy under the
operator workspace.

## Real trial: a genuine refactor, no false alarm

The chain above used a deliberate regression. The complement matters as much: does it
stay quiet when the change is real and correct?

Job `5a6f845da32e4fa1a5d4b08b37f41f25` carried a real tidy-up of `agent_peer/codec.py` — the size check extracted
into `_frame_body()` and `encode_frame()` rewritten to call it. Nothing about behaviour
changed.

- baseline **15/15**, candidate **15/15**
- comparison: **15 of 15 cases identical**, verdict `NOT_PROVEN`
- mutation controls: **verified**, 18 of 18 detected
- `missing_evidence`: `['Reviewed rule adequacy is not yet accepted']`

The single remaining line is the rule-adequacy lane, which only applies to a
`business-rule-v1` contract; this one is `json-batch-v1`. Nothing else is outstanding, and
the verdict is still NOT_PROVEN because the engine never claims proof.

## Where things live now

- store: `~/modernisation-operator/data`
- receipts, candidates, oracles: `~/modernisation-operator/workspace`
- private key and operator config: `~/modernisation-operator/` (key mode 0600)
- evidence bundle for both trials: `~/modernisation-operator/evidence/20261202-real-trial/`
- trial source copy the contract is bound to: `~/projects/modernisation-trial/walkie-talkie`

The 249 MB image tarball and the duplicate trial copy under `.hermes` were removed; the
pinned image still exists in both Docker daemons and can be re-saved at any time.
