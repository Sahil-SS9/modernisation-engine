# Independent review and remediation — 2 December 2026

Read-only re-review of points 1–3 plus two focused fixes. This record does not
close point 4 and does not claim release qualification.

## Identity

- Remote default branch `build/phase0` verified at
  `fa35d9667283ec9c5246257a9ee5b076312fef7d` (`git ls-remote`), matching local
  HEAD before review.
- Review and fixes on local branch `review/independent-20261202`, not pushed.
- Fix commits: `ae53874` (dependency manifests), `f9aff79` (tool registration).

## Canonical gate: BLOCKED (prerequisite missing)

The saved recipe (`.hermes/environment.json`) runs three lanes inside the
approved image `modernise-validator-fixed@sha256:726624ad…`. That image is
absent from this machine and the chain cannot be restored locally:

- `docker image inspect` on the pinned digest: `No such image`.
- The whole `modernise-validator-fixed` / `modernise-pr138686` chain is gone
  from the daemon; `docker images -a` has no matching tag and there are no
  build-cache layers.
- Kensei's rootless data root still holds ~20 GB of containerd content but an
  empty image store (64 KB, identity cache only), and the rootless daemon is
  not running (`/run/user/1001/docker.sock` absent).

The gate was therefore attempted, not simulated:
`run-development.py all` exited **125** with
`No such image: modernise-validator-fixed@sha256:726624ad…`
(receipt `control/evidence/development-all-1796222231578435442.json`).

Rebuilding the image would produce a third, unapproved identity from a base
image that is also gone, so it was not attempted. **No test count in this
record is a canonical-gate result.**

The recorded gate on the predecessor code commit `8393603` is the implementer's
own `hermes-verify-license-final-20261021.json` (463 passed, 0 failed, lint and
validator pass). It covers that tree, not this one: later docs/plugin-manifest
commits changed HEAD after it. It is self-produced, bound to an image that no
longer exists, and is **not** independently reproduced here.

## Substitute isolation actually run

Pinned toolchain from `scripts/checks.sh` (pytest 9.1.1, ruff 0.15.10,
cryptography 50.0.1, setuptools 83.0.0) in a fresh venv, host Python 3.14.7:

| Run | Before fixes (`fa35d96`) | After fixes (`5bead12`) |
|---|---|---|
| `pytest tests` | 28 failed, 433 passed, 2 skipped | 28 failed, 578 passed, 2 skipped |
| `pytest tests/unit` | 2 failed, 431 passed, 2 skipped | 2 failed, 576 passed, 2 skipped |
| `ruff check src tests scripts __init__.py` | pass | pass |

The failure set is identical before and after and is entirely environmental:
`tests/host/*` and two schema tests need `/opt/hermes` and `/source`,
`tests/integration/*` need `/reference` and `/benchmark`, and
`tests/platform/test_native_isolation.py` needs the native isolation host. The
two `tests/unit` failures are the documented hard-coded `/source` paths.
The 431/2/2 unit figure reproduces the previous round's recorded claim exactly.

## Findings

1. **R2-P1 residual — dependency manifests (FIXED across `ae53874`, `61ccacb`,
   `10a5231`).**
   The named case was closed by `ae53874`, but independent review showed a name
   list cannot close the *class*. `61ccacb` replaced the name list with family
   matching: requirements/constraints in any prefix-separator style (`.txt`/`.in`),
   conda environment declarations, the `.lock` / `.lockfile` / `*lock.json`
   suffix families, and explicit declaration manifests (`Package.swift`,
   `conanfile.txt`, `vcpkg.json`, `Podfile`, `pubspec.yaml`, `mix.exs`,
   `packages.config`, `Directory.Packages.props`, `stack.yaml`,
   `cabal.project.freeze`, `libs.versions.toml`, `npm-shrinkwrap.json`).
   A second review round then found that `61ccacb` both under- and over-matched:
   `Package.resolved`, `Cartfile.resolved`, `Manifest.toml`, `build.sbt`,
   `ivy.xml` and `dev-environment.yml` still passed, while the conda pattern
   wrongly refused `environmental.yml` because it matched any name beginning
   with "environment". `10a5231` adds a `.resolved` family, a prefix form for
   environment files, four declaration names, and a required separator so
   `environmental.yml`, `environments.yml`, `environment.md`,
   `environmental.py` and `conda_utils.py` stay permitted. Both lanes share
   `forbidden_edit`, so they close together.
   `requirements/prod.txt.bak` remains allowed deliberately: pip does not read
   it, so it is not a manifest.
   **Structurally strengthened in `2406765`, corrected in `841d4a2`.** Three
   review rounds each found more names, because a deny-list cannot cover a
   class. The policy is now default-deny: a path is editable only when it is a
   reviewed kind of source file. `Project.toml`, `Manifest.toml`, `build.sbt`,
   `ivy.xml`, `packages.config` and `Cartfile` are refused for not being
   editable rather than trusted for being unlisted.
   A fourth review round showed that turning the list around does not finish the
   job on its own, in both directions, and `841d4a2` corrects both:
   - build and dependency declarations that use an allowlisted extension were
     still editable — `CMakeLists.txt`, `meson_options.txt`, Bundler's
     `gems.rb`, versioned `Package@swift-5.9.swift`, sbt `project/*.scala`, and
     every tool config written as a module (`*.config.mjs`/`.cjs`/`.js`/`.ts`);
   - the first allowlist wrongly refused ordinary source in many languages
     (Zig, Nim, OCaml, Clojure, F#, CUDA, Cython, Solidity, Fortran, Groovy, VB,
     assembly, `.mts`/`.cts`, and the template families).
   A fifth round found four more declarations written as source — `build.zig`,
   `build.clj`, `project.clj` (Leiningen), `xmake.lua` — plus Go's vendored
   manifest `vendor/modules.txt`, all closed in `11f102e`. It also caught a
   false positive from round four: the blanket `*.config.*` pattern refused
   application modules such as Angular's `app.config.ts`. That pattern is
   replaced by an explicit tuple of conventional tool-config prefixes, so
   refusing a build config no longer refuses application source.
   A sixth round found both round-five path patterns unanchored: because they
   were searched across the whole path, `src/mypackage.swift` matched
   `package.swift` and `myproject/Build.scala` matched `project/`, so ordinary
   source was refused. `5bead12` requires a path boundary for both.
   Deliberate consequence: proposals cannot edit configuration or data formats
   (`.json`, `.toml`, `.yaml`, `.xml`, `.ini`, `.cfg`). Sanctioned metadata
   edits belong to the reviewed recipe lane and its preimage checks.
   Residual limits, stated rather than hidden. Path policy cannot prove
   completeness, because some ecosystems declare their dependency set inside
   source files; those are handled by bounded path patterns, so a novel one can
   still pass. Plain `.txt` dependency lists act as manifests only when a
   command references them with `-r`, which a path cannot reveal. Extensionless
   scripts stay refused, since that is where `Makefile`, `Dockerfile` and
   `Gemfile` live. Homoglyph names (`requırements.txt`) are accepted, but pip
   matches the literal name, so they are not functional manifests.
   The load-bearing defence against a dependency change is therefore layered:
   this fence, the recipe lane's exact-once preimage checks, and verifying the
   candidate in the sandbox rather than trusting that the edit set looked
   correct.
2. **R2-P2 verified (no change).** An ordinary `src/requirements.py` is not
   rejected. Verified independently against the real policy function, together
   with `requirements.py`, `app/requirements_engine.py`,
   `src/requirements_test.py`, `src/requirements/__init__.py` and
   `src/requirements/models.py`.
3. **Tool registration was fail-open (FIXED, `f9aff79`).** Commit `ebc019a`
   replaced a fail-closed collision refusal with a silent skip. Upstream
   `PluginContext.register_tool` returns `None` when the tool was **not**
   registered (shadow refusal, or a registration that did not take effect), so a
   collision silently loaded a partial surface while `plugin.yaml` still
   advertised every tool. The refusal is restored and every handle created
   before it is released. The optional CLI/slash loop keeps tolerating `None`,
   because `register_command` legitimately skips a surface reserved by a
   built-in command; `register_cli_command` never returns `None`.

Each change was witnessed RED before GREEN. `ae53874`: 20 dependency parameters
across both lanes plus 1 registration case failed on the pre-fix tree.
`61ccacb`: 23 separator/declaration variants still passed after `ae53874`.
`10a5231`: 6 residual manifests plus the 2 `environmental.yml` false positives
failed after `61ccacb`. All 115 changed-area tests pass on the final tree.
`f9aff79`: the registration test fails against the `ebc019a` adapter and passes
after the fix.

## Live-host validator caveat

`hermes plugins validate` on the live Hermes (`v0.23.5`, unpatched) now reports
`capability probe: register() raised` for this plugin. Cause: the live
validator's recording stub returns `None` from `register_tool`, which is the
same value a real host uses to signal a refused registration. The approved
validator in `control/validator-fix/plugin_validate.py` returns a
`RecordingRegistration` handle instead — that is the carried validator repair —
and the strict adapter passed validate `ok: true` under it at the gated commit
`8393603`. A real `PluginContext.register_tool` returns real handles, so
ordinary loads on an unpatched host are unaffected. What changes is the failure
mode: a real tool collision now aborts the whole load instead of loading a
partial surface. That is the intended fail-closed behaviour and matches the
gated commit.

## Not proven

Real-project upgrade, live provider/model calls, fresh dependency resolution,
install, deploy, publication and point 4 independent release review remain
unproven and unchanged by this round. The canonical gate could not be executed.
