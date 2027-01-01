# Verification sandbox

The repository gate is `scripts/checks.sh`, and it refuses to run outside the
approved sandbox:

```
BLOCKED: run inside the approved disposable sandbox at /source
```

That refusal is deliberate. It is why this directory exists: to define the
sandbox as a build recipe instead of a hand-built image that can disappear from
one machine and leave the gate unrunnable.

## What the image must provide

`scripts/checks.sh` runs five things: a working-directory and mount check, a
pinned-toolchain assertion, the test suite, ruff, and
`hermes plugins validate /source --json`. So the image needs:

| Requirement | Why |
|---|---|
| Python with `pytest 9.1.1`, `ruff 0.15.10`, `cryptography 50.0.1`, `setuptools 83.0.0` | the gate asserts these exact versions and fails closed otherwise |
| a Hermes 1.1.0+ host tree at `/opt/hermes` | the plugin uses the Python plugin SDK (`hermes_sdk`), and the gate invokes the `hermes` CLI, which resolves from `PYTHONPATH=/source/src:/opt/hermes` |

## Provenance of the Hermes tree

The gate identity approved before 0.1.0 used Hermes `#138686` (commit
`4539b09a730d6a97548b4d4102d10990033ead36`) with a repaired validator. That tree
predates `hermes_sdk`, so 0.1.0 needs a new tree and a new owner-approved image
identity. Record the chosen commit here when it is built.

`tests/host/test_sdk_cli_namespace.py::test_foreign_cli_registration_cannot_silently_replace_first`
expects the host to keep the first plugin's CLI command. Released Hermes does not (the open Hermes pull
request #138686 addresses this), so the test fails there.

Do not substitute a different Hermes checkout without recording that as a new
identity: the validator, the host surface and the plugin loader all differ
between versions, and the gate's meaning depends on which host it tested against.

## Build

```sh
docker build -f docker/gate.Dockerfile \
  --build-context host=/path/to/hermes-1.1.0-tree \
  -t modernisation-engine-gate:local .
```

Then read the resulting identity:

```sh
docker image inspect --format '{{.Id}}' modernisation-engine-gate:local
```

## A new image is a new identity

The runner pins the sandbox by digest. Rebuilding therefore produces a
*different* gate, and a result from it is evidence about that gate, not about the
one the owner approved. Record the digest and get owner sign-off before pointing
the runner at it. Never swap the pinned digest silently to make the gate run —
a green result under an unapproved identity is worse than an honest blocker,
because it looks like the approved gate passed.

## Reproducibility limits, stated plainly

- `uv sync --locked` needs network access at **build** time. The gate itself
  runs with `--network=none`; only the build resolves the lockfile.
- The base image is pinned by digest, so it must still exist upstream. If it is
  ever removed, the chain has to be re-pinned deliberately, not silently.
