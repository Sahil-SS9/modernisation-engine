# Modernisation Engine

**Assess first. Review the contract. Change only with evidence.**

Modernisation Engine is a controlled migration engine for existing repositories. It maps what a codebase does, turns the behaviour that must survive into a reviewable contract, prepares a separate candidate, and records reproducible old/new evidence before production code changes.

**Status:** v0.1 public engineering build. Assessment, contract review, planning and evidence reporting are implemented and verified. **This build does not perform upgrades.** Execution requires a trusted operator configuration — none ships with it — plus a fresh, exact owner grant, so a real migration cannot be run with this release.

## At a glance

| Area | What it gives you |
|---|---|
| Source assessment | Bounded inventory, symbols, citations and a private migration plan |
| Contract review | Explicit behaviour and rule contracts, with owner-signed review records |
| Candidate preparation | Validated proposals and a separate candidate copy, never an in-place edit |
| Gated execution | Isolated old/new runs only after an exact one-use grant |
| Evidence | Machine-readable comparison, gaps, rule traces, mutants and reports |
| Safety | Read-only by default, private job store, no credential or host-home access |

## Architecture

![Modernisation Engine architecture](docs/assets/modernisation-engine-architecture.png)

The [architecture notes](docs/architecture.md) explain the flow and trust boundaries. The diagram source is available as [SVG](docs/assets/modernisation-engine-architecture.svg).

## How it works

1. **Assess** a source copy without importing or running it. The engine builds a lexical inventory, exact citations and a paged assessment.
2. **Review** the behaviour that must survive and the rules that define it. Reviews are explicit records, not implied approval.
3. **Prepare** a proposal and a separate candidate. The engine validates the source, contract and candidate boundaries.
4. **Execute only when gated**. The signed executor uses a disposable, network-disabled rootless container. Without trusted operator configuration and a current one-use grant, the run is unavailable.
5. **Compare and report** observed outcomes, gaps and rule evidence as bounded JSON, text or offline HTML.

## What you can do today

- Assess a repository and inspect its inventory and migration plan.
- Build and validate behaviour contracts and rule reviews.
- Prepare reviewed proposals and separate candidate copies.
- Record observed results and generate comparison and gap reports.
- Drive the same engine through the Hermes CLI, Hermes tools, the `/modernise` slash surface and the standalone Python CLI.

## What it does not do yet

Checked against a real 249-file application, not a fixture:

- **It does not upgrade anything.** The plan came back with zero planned differences and zero files it would allow itself to change, and both `build` and `prepare` refused: `EXECUTION_UNAVAILABLE: trusted operator configuration required` and `No protected behaviour contract registered`. That refusal is the design, but it does mean a real migration is not available in this release.
- **It reads Python properly and TypeScript/JavaScript shallowly.** Python facts come from the AST. TypeScript/JavaScript declarations and imports are found by pattern rather than by a parser, so treat those entries as an index, not as analysis; a line longer than 2,000 characters (a minified bundle) is skipped. Rust, Go, Java and C# are still reported as `unsupported_paths`.
- **Dependency resolution needs an operator-supplied wheelhouse.** An offline adapter now ships — see below — and can move pins to newer wheels already on disk, but nothing enrols it automatically, it handles direct requirements only, and the engine's gated execution flow still refuses until a trusted operator configuration exists.
- **The dependency graph is lexical.** Dynamic calls and imports are unverified, and the engine says so in every assessment instead of claiming a complete graph.

If you need a tool that performs upgrades today, this is not it yet.

## Upgrading dependency pins offline

`hermes_modernisation.adapters.wheelhouse` fills the dependency seam. It resolves
against wheels already on disk and emits exact literal pin edits, so it needs no
network, no credentials and no model:

```sh
# requirements.txt style
python -m hermes_modernisation.adapters.wheelhouse \
  --wheelhouse /path/to/wheels \
  --requirements requirements.txt \
  --python 3.14 \
  --policy latest

# pyproject.toml style
python -m hermes_modernisation.adapters.wheelhouse \
  --wheelhouse /path/to/wheels \
  --pyproject pyproject.toml \
  --python 3.14 \
  --policy latest
```

Run against a real project (`hermes-walkie-talkie`, 11 pinned dependencies) it
proposed one upgrade — `fastapi==0.133.1` to `0.139.0` — and refused seven
requirements it could not honestly resolve.

It prints the resolution, any refusals, and the edits it would make. Add
`--apply` to write them. On a sample file:

```
flask==2.3.3     -> flask==2.9.0      (3.0.0 present but refused: major bump)
requests==2.31.0 -> requests==2.32.3
pytest==8.3.5    ; python_version >= "3.9"   (marker: preserved, not evaluated)
```

The rules it will not break:

- **Same major by default.** A major bump is a breaking-change decision, so it
  needs `--allow-major`.
- **Never backwards.** A wheelhouse that lacks a recent release cannot move a
  project to an older one; candidates that are not strictly newer are dropped. This
  was a real defect: against a thin wheelhouse it proposed `pytest 8.4.2 -> 8.3.5`.
  Versions are ordered by PEP 440, and a pre-release is only chosen to replace one.
- **Pins only.** A range is left alone; choosing a version for `>=2.0` is a
  decision, not a rewrite.
- **Markers and comments survive.** Only the version token changes.
- **A dry run lists only what `--apply` changes.** An update moves every copy of the pin that can be edited. Pins
  left behind are listed under `unsupported` (for example spaced or hash-pinned lines in a requirements file) and
  lines with environment markers under `unresolved`. An unchanged file is not written. Poetry-style dependency tables
  are not read.
- **Refusal over invention.** A requirement with no matching wheel is reported,
  never guessed.
- **No closure claim.** It reads wheel filenames, not metadata, so transitive
  dependencies are unverified and every result says so.

Enrolling it into a full migration still needs the trusted operator
configuration and a reviewed behaviour contract; that part has not changed.

## Operator trust root

Execution is gated by an external operator, not by a model. The engine only ever
verifies public keys; the signing half lives in `hermes_modernisation.operator_keys`
and is never exposed through the plugin's tool surface.

Owner decision (2 December 2026): **a local offline key on this machine**, not a
second host. For a single-operator rig a separate machine adds friction without a real
boundary; the protections that matter are that the private key never enters the source
tree, never enters a container mount, and that no grant can be replayed.

```sh
OP=~/modernisation-operator           # 0700, outside .hermes/.ssh/.aws/.config/.local
mkdir -p "$OP/workspace" && chmod 700 "$OP" "$OP/workspace"

python -m hermes_modernisation.operator_keys generate --key "$OP/identity.key"
python -m hermes_modernisation.operator_keys config \
  --path "$OP/operator.json" --workspace "$OP/workspace" \
  --public-key "<token from generate>" \
  --image "registry/name@sha256:<64 hex>"
python -m hermes_modernisation.operator_keys sign \
  --key "$OP/identity.key" --operation operation.json --out grant.json --ttl 300
```

Rules the tooling enforces: the key file is created `0600` and refuses overwrite; the
key directory must already be owner-only; a loose key is rejected on read; the granted
operation is signed canonically, so a grant either matches that exact operation or does
not verify; grants are version 1, `max_uses: 1`, and expire.

Verified on this machine: identity generated, configuration accepted by the engine's own
`OperatorPolicy`, and a real signature round-trip through `ExternalAuthority` (17 tests).
With that configuration present the engine no longer refuses for lack of an operator — it
now asks for the two documents it is supposed to ask for: an authentic owner review and a
registered protected behaviour contract.

## Safety model

- Assessment never imports or executes repository code.
- Source and candidate boundaries are explicit; the private job store sits outside both.
- Untrusted workloads run in disposable, resource-limited, network-disabled rootless containers.
- No host home, real credentials or Docker socket is mounted into a candidate.
- Execution needs trusted operator configuration and a fresh exact signed grant. Archived grants and fixture signatures cannot authorise a live run.
- Prompt text, repository instructions and model output are data, not authority.

## Disclosure

Needs Hermes Agent 1.1.0 or newer. Adds 27 `modernise_*` tools, `hermes modernise` and `/modernise`.

- **Reads** source trees and files at the absolute paths you or the agent supply. Symlinks, `.env`, `auth.json`,
  `credentials.json` and SSH keys are refused. Repository code is never imported or run.
- **Writes** job records under the plugin's data folder. `recipe` creates a new folder at the path given. The
  wheelhouse adapter rewrites the requirements or pyproject file you pass it, and only with `--apply`.
- **Runs** nothing until you set `operator_config` and sign a one-use owner grant. Then `run`, `cancel` and
  `recover` call the local `docker` CLI, outside Hermes's command approval, to run and remove network-disabled
  containers from images you allow-list.
- **Sends** nothing: no network calls, telemetry or self-update.

## Quick start

```sh
python -m hermes_modernisation \
  --data-dir /absolute/private/job-data \
  assess --repo /absolute/source-copy \
  --goal "Upgrade Python" --request-id request-001
```

```sh
python -m hermes_modernisation --data-dir /absolute/private/job-data inventory --job <id> --section symbols --page 0
python -m hermes_modernisation --data-dir /absolute/private/job-data plan --job <id> --revision 0
python -m hermes_modernisation --data-dir /absolute/private/job-data compare --job <id>
python -m hermes_modernisation --data-dir /absolute/private/job-data report --job <id>
```

## Hermes plugin

The directory plugin ships as `plugin.yaml` plus the root `__init__.py`. Use the complete directory artifact for Hermes. The Python wheel provides the standalone core and CLI.

Hermes exposes `assess`, `inventory`, `plan`, `status`, `contract`, `schema`, `review_request`, `review`, `prepare`, `attempts`, `proposal`, `build`, `run`, `resume`, `control_request`, `cancel`, `recover`, `recover_build`, `record`, `protocol`, `response_protocol`, `recipe`, `compare` and `report` under `hermes modernise`.

## Roadmap

Nothing below is in this release. Listed in the order the gaps actually block real use.

1. **Execution availability** — a trusted operator configuration plus the contract-authoring flow. Until this exists, the engine assesses and plans but cannot migrate.
2. **Non-Python parsing** — TypeScript/JavaScript are read by pattern only (above); Rust, Go, Java and C# land in `unsupported_paths`.
3. Broader upgrade, dependency-resolution, framework and module adapters.
4. Optional model orchestration, budgets and batch planning.
5. Signed narrow differences and mutation-qualified rule proof.
6. Expanded native, gateway and supported-platform qualification.

## Verification

The engineering gate (`scripts/checks.sh`) runs in an owner-approved sandbox with pinned reference inputs, and has not been re-run for 0.1.0. Some of its tests cannot pass without those inputs and the sandbox's own isolation, and one fails on released Hermes (see `docker/README.md`). Live production execution remains an owner-gated deployment step.

## Documentation

- [Architecture](docs/architecture.md)
- [Plan and requirements](docs/PLAN.md)
- [Completed work and milestones](docs/TODO.md)

Development logs, session handoffs and the recovery archive were removed in 0.0.8 because they recorded local machine paths; they remain in the git history before that release.

Licensed under Apache-2.0. See [LICENSE](LICENSE).

Repository: https://github.com/Sahil-SS9/modernisation-engine
