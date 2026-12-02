# Verification sandbox rebuild — 2 December 2026

## Why

The canonical gate could not run. `hermes verify --json .` failed before any test
executed:

```
docker: Error response from daemon: No such image:
modernise-validator-fixed@sha256:726624ad344fc297a2668087295db20d3671f755d4199adc4f9409928ba5c782
```

The approved image, its parent chain and the rootless daemon were all gone from
this machine. The image had been hand-built on 21 October 2026 and existed only
as a local artefact, so losing the machine state lost the gate. That is the
defect this addresses: a gate whose defining input cannot be reconstructed is not
a reproducible gate.

## What was added

`docker/gate.Dockerfile` builds the sandbox from pinned inputs:

- base image `python@sha256:48b13b003dda20b16f9442b8475aa05fe21bf6579a8c881db92ffb4d8fd20f83`
- `uv==0.11.28`, then `uv sync --locked --group dev --group test` against the
  host lockfile, which is what pins pytest 9.1.1, ruff 0.15.10, cryptography
  50.0.1 and setuptools 83.0.0 — the versions `scripts/checks.sh` asserts
- the Hermes host tree (#138686, commit `4539b09a`) supplied as a named build
  context, kept out of this repository because it is 255 MB and belongs to the
  host project
- the repaired validator, committed at `docker/validator/plugin_validate.py`
  (sha256 `e46d7c0d71f3c67260a439dcecabab4e351c24cf81e5d4a4721284034d50e65a`)

## Built identity

```
sha256:c8c75713cc1c7e4817bb1e3416ebf2b9d92a1c3cc1b1709b792862f855d9d697
```

1,075,397,087 bytes. This is a **new** identity: it is not the digest the owner
approved on 21 October 2026, and a green result under it is evidence about this
image, not about that one. Owner sign-off is required before it is treated as the
canonical sandbox.

## Result

The gate run under this image, with the runner's exact sandbox flags
(`--network=none`, `--read-only`, `--cap-drop=ALL`,
`--no-new-privileges`, `--pids-limit=64`, `--memory=512m`, `--cpus=1`,
`--user=65534:65534`):

| Phase | Result |
|---|---|
| `pytest tests --strict-markers` | **608 passed, 0 failed** |
| `ruff check --no-cache src tests scripts __init__.py` | All checks passed |
| `hermes plugins validate /source --json` | `ok: true` |
| exit | 0 |

This also settles the host-lane question. The host substitute lane reported 578
passed with 28 failures; the same commit inside the sandbox reports 608 passed
and zero failures. The 28 were missing `/source`, `/reference`, `/benchmark` and
`/opt/hermes` mounts, as stated, and not defects.

## One trap worth recording

The first gate run under the new image failed 7 tests with `Permission denied`
on `/source/.ruff_cache/...`. The cause was a local `ruff` cache directory in the
working tree, untracked and gitignored, which `tests/host/test_loader.py` tries to
copy. A clean checkout does not contain it. Remove `.ruff_cache` before gating;
the sandbox is read-only and runs as `nobody`, so unreadable local caches surface
as test failures rather than being ignored.

## Reproducibility limits

- `uv sync --locked` needs network at build time. The gate itself is offline.
- The base image must remain available upstream. If it is removed, the chain has
  to be re-pinned deliberately.
- The Hermes tree is referenced by provenance, not committed here.
