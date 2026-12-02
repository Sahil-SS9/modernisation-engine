# Current execution / interruption pickup

**Pickup, 2 December 2026 (latest) — v0.0.6: trust root built; two documents left.**

Owner delegated the trust-root decision and it is now taken and implemented: a local
offline key at `~/modernisation-operator` (`0700` dir, `0600` key), a configuration the
engine accepts, and a canonical grant signer. Gate: **651 passed, 0 failed**.

Execution is no longer blocked on infrastructure. It is blocked on two documents:

1. register the protected behaviour contract (`contract` action, then `build`);
2. sign the owner review decision, `prepare` the baseline, sign that exact operation,
   `run`, then `compare`.

Do not invent either document from the engine's own output: the whole point is that the
owner authors them.

---

Done and gated: the adapter now reads `pyproject.toml`, never proposes a downgrade,
and `jslex.py` inventories TypeScript/JavaScript lexically (unsupported files on the
trial project: 22 -> 0). Gate: **641 passed, 0 failed**.

Next, and it needs an owner decision first: **execution**. It is blocked on a trust
chain, not on code — an operator public key, a published immutable image in
`repo@sha256:...` form, a registered behaviour contract, and owner-signed grants.
Decide where the trust root lives (separate operator machine, offline key, or a
local registry with a pinned digest) and the rest can be built against it. Do not
improvise keys to make the error go away.

---

**Earlier, v0.0.3 — offline dependency adapter delivered.**

`adapters/wheelhouse.py` fills the `dependencies.resolve()` seam: offline
resolution from a wheelhouse on disk, same-major upgrades by default, literal
pin-only edits, refusals for ranges and markers, and `closure_verified: False`
because wheel metadata is not read. Gate: 631 passed, 0 failed, validator
`ok:true`. Owner decision recorded: build the adapter (reverses the earlier
"no lockfile lane" decision) because the engine could otherwise only validate
edits it was handed.

Remaining blocker on real use is unchanged and is **not** code: the gated
execution flow needs a trusted operator configuration plus a reviewed behaviour
contract. Nothing enrols the adapter automatically.

---

State: public `build/phase0` carries v0.0.2; the canonical gate passes in the
rebuilt sandbox (608 passed, ruff clean, validator `ok:true`, exit 0 — image
`sha256:c8c75713…`, recipe committed at `docker/gate.Dockerfile`). Independent
review closed **PASS WITH NOTES** after seven rounds; the notes are inherent
limits of a path-based policy, not open defects. Catalogue re-pin is submitted as
`NousResearch/hermes-agent#162965` and waits on upstream maintainers.

A real-project trial (disposable copy of `hermes-walkie-talkie`) established that
the engine **assesses and plans but cannot upgrade**: `plan` returns zero planned
differences, and `build`/`prepare` refuse with `EXECUTION_UNAVAILABLE: trusted
operator configuration required` and `No protected behaviour contract
registered`. No model call was made (the job's model policy is disabled and its
budget zero). Full record in [TODO.md](TODO.md).

**Next action is an owner decision, not an implementation task.** Do not start
building either of these without the owner choosing:

1. Execution availability (trusted operator configuration + contract authoring) —
   the actual blocker on real use.
2. Non-Python parsing — TypeScript/JavaScript currently land in
   `unsupported_paths`.

Owner decisions already made and standing: dependency-resolution/lockfile work is
deferred and stays "won't touch" scope; point 4's held-out release campaign is
still HOLD; no live profile install, deploy or publish beyond the v0.0.2 release
and its catalogue re-pin.

---

Owner instruction, 20 October 2026: work through points 1–3 directly, confirm their acceptance, and STOP before point 4's separate final review/release phase. BUILD and private checkpoint/push are authorised; this is not blanket real-project execution, paid/model egress, INSTALL, DEPLOY or PUBLISH approval.

Pickup update, 20 October 2026 (session local-60f68b8b): `.hermes/environment.json` registers the unchanged approved rootless development gate as the project's official Hermes verify recipe; native `hermes verify` runs all/lint/validate and records a genuine full pass in the evidence ledger (receipts `control/evidence/development-{all-1792538871636503700,lint-1792538872193948258,validate-1792538879311285218}.json` — this closes only repo-local verify recognition, unrelated out-of-tree helpers excluded). Then the BusinessRule v1 candidate header slice landed: strict versioned rule objects, sealed-page read revalidation, legacy boundary and data-only `business-rule-v1` schema through Engine/native CLI/tool/slash; full gate 306/0/0/0, lint, warning-free validator (`business-rule-contract.json` + `business-rule-source-manifest.json`).

Evidence output contracts update (same session, earlier day): ExecutionReceipt v1, EvidenceComparison v1 and ProofReport v1 are now strict public contracts. Receipts are bound to the separately stored operation/grant/payload on every collect and stored-observation read and refuse unmarked/renamed markers (no downgrade lane); both comparison lanes refuse stronger verdicts/execution/approved differences/unknown fields; the report emits a bounded NOT_PROVEN ProofReport binding `comparison_sha256`; all three data-only schema descriptors are served through Engine/native CLI/tool/slash. RED 10 failures `development-unit-1792542074893303322.json`; full gate 317/0/0/0 `development-all-1792542395761583604.json`, lint `development-lint-1792542420111553753.json`, warning-free validator `development-validate-1792542430349245271.json`; see `evidence/remaining-build-20261020/evidence-contracts.json` + `evidence-output-source-manifest.json`.

BusinessRule owner-review update (same session): a current candidate rule can receive an authenticated signed review binding rule id, canonical rule digest and source digest, with the single assertion `owner-asserted-adequate`; the sealed lexical page is never edited and coverage stays unverified. Requests are data-only; acceptance is exact-signature + one-use claim; trusted listing re-verifies stored rows and recorded claims. No schema migration (purpose discriminator in the reviews table). RED 14 failures `development-unit-1792543143058484847.json`; full gate 331/0/0/0 `development-all-1792543800014549087.json`, lint `development-lint-1792543813670560207.json`, warning-free validator `development-validate-1792543821394955368.json`; see `evidence/remaining-build-20261020/rule-review.json` + `rule-review-source-manifest.json`.

Ownership matrix update (same session): slice 2a is now complete at the recorded boundary — all job states × both phases, all attempt states, the full checkpoint order, all stop outcomes, profile isolation and same-lease/parallel-profile races are exercised; the matrix found and fixed a cross-profile scope bypass in the trusted prepare/claim/checkpoint/stop layer. RED 4 targeted failures `development-unit-1792545355788541874.json`; unit green 368/0/0/0 `development-unit-1792545345285632192.json`, full gate 395/0/0/0 `development-all-1792545425813031281.json`, lint `development-lint-1792545426335927602.json`, warning-free validator `development-validate-1792545445501724542.json`; see `evidence/remaining-build-20261020/state-matrix.json`. Next: point 2's remaining protected-checking/route proofs, then point 3. Executed rule coverage is explicitly 3c and is not claimed. Point 4 remains HOLD.

Point 2 reconciliation (same session, read-only): 2b is complete on executed evidence — the configured rootless journey captured both phases with exact operation bindings, authenticated stored observations, verified cleanup and zero compare/report launches, and the evidence workflow refuses stale/tampered/forged/reordered inputs while keeping imported reports in a separate reported lane (`configured-capture.json`). 2c is proven for the service, standalone CLI, native CLI, registered tool and real registry slash, unsupported-OS refusal and the fixed isolation policy. The final gateway route is now exercised through the real TUI gateway JSON-RPC `command.dispatch` in the pinned host (`tests/host/test_gateway_dispatch.py`): read-only status succeeds, unknown commands refuse, and unconfigured `run` refuses through both the gateway and a raw registry call with `EXECUTION_UNAVAILABLE`. Point 2 is complete at this boundary; point 4 remains HOLD.

Point 3 completion (21 October session): 3a adds an explicitly blocked dependency-resolution port (no adapter/cache enrolled, no process launch) while preserving the existing staging/proposal bindings; 3b adds strict batches/budgets and an injected-callable-only public model adapter with offline fixture proposals reaching saved proposals and build; 3c adds authenticated rule tracing, typed contract-sealed normalisations/differences, response-boundary mutant receipts and report coverage recomputation; 3d exercises the full assess/contract/review/plan/baseline/restart/resume/batches/migration/build/candidate/compare/report journey with signed cancel and uncertain-attempt refusal; 3e reconciles the register and discloses the remaining owner-gated boundaries. Full gate 439/0/0/0, lint clean, warning-free validator. No live model/provider call, real project execution, install, deploy or publish occurred. Point 4 remains HOLD.

## Order and acceptance

1. Save the checkpoint: current TODO/handoff, honest v5 projection, historical controller source/probes, verified hashes, private commit/push readback. Preserve `PLAN.md`'s original-design body byte-for-byte.
2. Complete independent checking and its required safety foundation. Inspect actual service/store/evidence/evaluator/executor/authority paths first. Finish strict contracts, engine-owned candidate binding, durable attempt ownership/fencing/recovery, protected externally observed checks and authentic stored-result acceptance. No arbitrary imported JUnit/hash may become observed proof. Exercise actual public callers and real rootless fixture execution, not mocks alone.
3. Complete the original bounded upgrade workflow: supported candidate creation/upgrade adapters, rule/oracle/difference handling, typed optional proposals with bounded budgets/batches, reliable run/resume/cancel, recomputed reports and matching native interfaces. Use the original M0–M8 requirements and MT01–MT18 to identify implementation obligations; do not quietly narrow them to a single replay recipe or label scaffolded functions complete. Record native/platform/support gaps explicitly.
4. HOLD: independent final implementation audit, broader held-out release/value campaign, owner release decisions and any installation/publication. Development RED/GREEN, negative controls and interface smokes remain mandatory THROUGHOUT points 2–3; this hold is not permission to defer correctness checks.

Only tick a parent point when ALL its named acceptance is proved. The repository TODO is the durable source of truth; session task tracking is a convenience, not a second acceptance authority. Ordinary implementation can proceed using owned isolated fixtures. New host privileges/services, provider/model cost/egress or real-project runs require an exact additional decision. If an unresolved owner choice is genuinely needed, ask once rather than assuming it or declaring completion.

## Existing completed trial

Read `evidence/trial-v5-20261019/README.md`. Producing executable commit is `c343e0bbb26f613571dd03602321b74b08b4ecf2`; full engine gate at that producing state was 197 passed with zero failures/errors/skips, plus lint and validator. These are not twenty real-app checks added to the engine total. Both v5 grants are consumed. Do not run archived preparers/signers/trials or reset their ledgers. The metadata/lock lane reproduces one reviewed upgrade; it does not freshly resolve dependencies.

## Read-only pickup and safety

Read `HANDOFF.md`, `TODO.md`, original `PLAN.md`, compatibility/threat/provenance records and current implementation plan. Check current branch, status, exact local/remote HEAD and private visibility. Compare from the producing commit; after new feature commits, inspect and verify the documented production delta instead of expecting docs-only changes. Verify recovery hashes and required pinned runtime images. Do not restore/reset unrelated dirt, remove failed evidence, modify live Hermes or touch other projects. Skill Foundry's pin/work is unrelated.

Existing approved fixed gate: `/home/kensei/projects/modernisation-benchmarks/control/run-development.py` using the pinned rootless image, read-only source/reference/benchmark mounts, no network and resource caps. Never substitute host pytest/live Hermes for this gate. Save real RED/GREEN receipts and exact collection counts. Use direct implementation, no workers/agent CLIs.

## Current continuation checkpoint

`evidence/remaining-build-20261020/configured-capture.json` binds the implemented source/test bytes to the 260/0/0/0 full gate, lint and validator. The public configured Engine fixture journey actually captured old/new JSON responses (15 each), retained and reverified authenticated observations, reserved/built its own candidate and recomputed compare/report without launches. Native review CLI/tool/registered-slash and standalone parsing are exercised; this is NOT a real owner-approved project trial. Outer proof remains NOT_PROVEN pending adequacy/mutation acceptance.

Runtime cancellation/retirement is now exercised through six actual owned rootless cases; see `evidence/remaining-build-20261020/runtime-recovery.json` (270/0/0/0 full gate, lint and warning-free validator). Build-reservation quarantine/review/rebuild is now exercised at three actual crash seams; see `evidence/remaining-build-20261020/build-recovery.json`. Strict current MigrationJob headers and schema descriptors are now exercised on the native CLI/tool/registered slash; current source-bound gate is 285/0/0/0 at `evidence/remaining-build-20261020/job-header-sealed.json`. BusinessRule v1 candidates, authenticated owner-review records, the ExecutionReceipt/EvidenceComparison/ProofReport v1 output contracts and the exhaustive ownership state/profile/concurrency matrix are now landed (395/0/0/0 at `evidence/remaining-build-20261020/state-matrix.json`; 331/0/0/0 at `rule-review.json`; 317/0/0/0 at `evidence-contracts.json`). Slice 2a is complete. The current build closes point 2c and all point 3 rows at the owned-fixture boundary: gateway dispatch, batching, rule/difference/mutant proof and the full native journey are exercised at 439/0/0/0 (`evidence/remaining-build-20261021/point3.json`). Real dependency resolution remains explicitly blocked without an enrolled offline adapter; no live model/provider call, real project execution, installation/configuration or real-owner/private-key operation occurred. Point 4 remains HOLD.

## Running the engine here

    export DOCKER_HOST=unix:///run/user/1001/docker.sock   # rootless daemon; the default socket is refused
    # the pinned image must exist in that daemon:
    docker save modernisation-engine-gate:local -o /tmp/gate.tar
    DOCKER_HOST=$DOCKER_HOST docker load -i /tmp/gate.tar

The source tree must be readable by uid 65534 (`chmod -R go+rX`); otherwise execution stops
with a clear precondition error rather than a container-side ModuleNotFoundError.

Evidence for the regression trial and the real refactor trial lives in
`~/modernisation-operator/evidence/20261202-real-trial/`.
