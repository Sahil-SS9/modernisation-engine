"""Tests need a hermes-agent checkout (v1.1.0 or newer) in ``HERMES_SRC`` for ``hermes_sdk`` in the adapter
tests; inside the sandbox the host tree already provides it.

The repo root holds ``__init__.py``, the Hermes entry point: pytest collects the root as a plain folder, not a
package, so the domain tests never import it.
"""

import os
import sys
from pathlib import Path

import pytest

if os.environ.get("HERMES_SRC"):
    sys.path.insert(0, os.environ["HERMES_SRC"])

_ROOT = Path(__file__).resolve().parents[1]


class _PlainRepoRoot:
    def pytest_collect_directory(self, path, parent):
        if path == _ROOT:
            return pytest.Dir.from_parent(parent, path=path)
        return None


def pytest_configure(config):
    # Registered as a plugin: pytest asks the parent folder's hooks, not this file's, how to collect a folder.
    config.pluginmanager.register(_PlainRepoRoot(), "plain-repo-root")
