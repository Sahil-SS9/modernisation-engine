# syntax=docker/dockerfile:1
#
# Reproducible build of the Modernisation Engine verification sandbox.
#
# The gate (scripts/checks.sh) needs two things inside one image:
#   1. Python with the exact dev toolchain (pytest 9.1.1, ruff 0.15.10,
#      cryptography 50.0.1, setuptools 83.0.0) — asserted by the gate itself;
#   2. a Hermes 1.1.0 or newer host tree (it ships hermes_sdk) at /opt/hermes,
#      because the gate runs `hermes plugins validate /source --json`.
#
# Every input is pinned: the base image by digest, uv by version, and the Python
# dependency set by the host lockfile (uv sync --locked). Nothing here reaches
# the network at gate time: the runner passes --network=none.
#
# Build (the Hermes tree is supplied as a named build context so it stays out of
# the build context of this repository — see docker/README.md for provenance):
#
#   docker build -f docker/gate.Dockerfile \
#     --build-context host=<path-to-hermes-1.1.0+-tree> \
#     -t modernisation-engine-gate:local .
#
# Then record the resulting image ID and have the owner sign it off before the
# gate is pointed at it. A new image is a new identity.

ARG PYTHON_IMAGE=python@sha256:48b13b003dda20b16f9442b8475aa05fe21bf6579a8c881db92ffb4d8fd20f83
FROM ${PYTHON_IMAGE}

# uv resolves the lockfile, so its version is part of the recipe.
RUN python -m pip install --no-cache-dir --only-binary=:all: uv==0.11.28

COPY --from=host . /opt/hermes

WORKDIR /opt/hermes
RUN uv sync --locked --group dev --group test

# The gate asserts exact tool versions, which a newer host tree may not lock. --no-config: the host's own
# uv overrides would otherwise win silently (Hermes 1.1.0 forces cryptography 50.0.2).
RUN uv pip install --no-config --python /opt/hermes/.venv/bin/python --only-binary=:all: \
      pytest==9.1.1 ruff==0.15.10 cryptography==50.0.1 setuptools==83.0.0 \
 && uv pip freeze --python /opt/hermes/.venv/bin/python > /host-dependency-manifest.txt

ENV PATH=/opt/hermes/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    HERMES_BUNDLED_PLUGINS=/tmp/empty

# The runner starts the gate as an unprivileged user on a read-only root, with
# /tmp and /work as tmpfs. Nothing above needs a writable filesystem.
USER 65534:65534
WORKDIR /source
