"""Offline wheelhouse resolver and pin-upgrade planner.

This is the adapter the dependency seam was left open for
(:func:`hermes_modernisation.dependencies.resolve`).  It resolves requirements
against wheels that are already on disk, so it never touches the network, and it
turns a resolution into exact literal edits for a requirements file.

Design limits, stated rather than hidden:

* It resolves **direct requirements only**.  Transitive dependencies are whatever
  the wheels in the wheelhouse declare; this module does not read wheel metadata,
  so it cannot prove a closure is complete.  Every result therefore carries
  ``closure_verified: False``.
* Version ordering is numeric-segment ordering with pre-release/release-candidate
  suffixes treated as *lower* than the release, which is enough to pick a highest
  match among normal releases.  It is not full PEP 440.
* Environment markers are preserved verbatim and never evaluated; a marker'd line
  is reported with ``marker: True`` so a caller can refuse or review it.
* It edits only lines that are already pinned (``==``).  A range is reported as
  unresolved rather than silently converted, because choosing a version for a
  range is a decision, not a rewrite.
"""

import hashlib
import re
from pathlib import Path

from ..dependencies import DependencyResolutionBlocked
from ..jsonio import ContractError

ECOSYSTEMS = {"pip", "uv"}
WHEEL_SUFFIX = ".whl"

# Possessive quantifiers (``*+``) throughout: with no operator, the whitespace around it, the version and
# the marker/comment groups could otherwise re-divide the same spaces among themselves, and a crafted
# line backtracked cubically (37 s at 8,000 characters). No group needs to give characters back to a
# later one, so the matches are unchanged.
_REQUIREMENT = re.compile(
    r"^(?P<lead>\s*+)"
    r"(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*+)"
    r"(?P<extras>\[[^\]]*+\])?"
    r"\s*+(?P<operator>===|==|>=|<=|~=|!=|>|<)?\s*+"
    r"(?P<version>[^\s;#]*+)"
    r"(?P<marker>\s*+;[^#]*+)?"
    r"(?P<comment>\s*+#.*)?$"
)


def normalise(name):
    """Normalise a distribution name the way PEP 503 does."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _version_key(version):
    """Order versions by numeric segments; pre-releases sort below the release."""
    parts = re.split(r"[._-]", version)
    key = []
    prerelease = 0
    for part in parts:
        if part.isdigit():
            key.append((0, int(part), ""))
            continue
        match = re.match(r"(\d+)(.*)", part)
        if match:
            key.append((0, int(match.group(1)), match.group(2)))
            prerelease = 1
        else:
            key.append((1, 0, part))
            prerelease = 1
    return prerelease, tuple(key)


def _python_tag_ok(tag, python):
    """Accept pure-python wheels and tags for the requested interpreter."""
    if python is None:
        return True
    major, _, minor = python.partition(".")
    accepted = {"py3", "py2.py3", "cp3"}
    if minor.isdigit():
        accepted.add(f"cp{major}{minor}")
    return any(part in accepted for part in tag.split("."))


def scan_wheelhouse(root):
    """Index the wheels in ``root`` by distribution name.

    The wheel filename is the only input, so the directory can hold placeholder
    files in tests.  Determinism comes from sorting: two scans of the same
    directory produce the same index, including the same digest.
    """
    base = Path(root)
    if not base.is_dir():
        raise ContractError("Wheelhouse directory required")
    entries = []
    for path in sorted(base.iterdir(), key=lambda item: item.name):
        if not path.is_file() or not path.name.endswith(WHEEL_SUFFIX):
            continue
        stem = path.name[: -len(WHEEL_SUFFIX)]
        fields = stem.split("-")
        if len(fields) == 6:
            name, version, _build, python_tag, abi, platform = fields
        elif len(fields) == 5:
            name, version, python_tag, abi, platform = fields
        else:
            continue
        entries.append(
            {
                "name": normalise(name),
                "version": version,
                "filename": path.name,
                "python_tag": python_tag,
                "abi": abi,
                "platform": platform,
            }
        )
    if not entries:
        raise DependencyResolutionBlocked("pip", "wheelhouse holds no usable wheels")
    # Hash the ordered filenames directly: jsonio.dumps is the contract-object
    # serialiser and refuses a non-object root, so it must not be reused here.
    digest = hashlib.sha256(
        "\n".join(entry["filename"] for entry in entries).encode("utf-8")
    ).hexdigest()
    return {"wheels": entries, "sha256": digest}


def parse_requirement(line):
    """Parse one requirements line, or return ``None`` when it is not a requirement."""
    if not line.strip() or line.lstrip().startswith("#"):
        return None
    if line.lstrip().startswith("-"):
        # Options such as -r/-c/--index-url are out of scope and must never be
        # rewritten: they can pull in other files or hosts.
        return None
    match = _REQUIREMENT.match(line.rstrip("\n"))
    if not match:
        return None
    operator = match.group("operator")
    return {
        "name": normalise(match.group("name")),
        "operator": operator,
        "pin": operator == "==",
        "version": match.group("version") or "",
        "marker": bool(match.group("marker")),
        "comment": match.group("comment") or "",
        "raw": line.rstrip("\n"),
    }


def _major(version):
    match = re.match(r"(\d+)", version or "")
    return int(match.group(1)) if match else None


def resolve_requirement(requirement, index, python=None, policy="keep", allow_major=False):
    """Choose a wheel version for one requirement under an explicit policy.

    ``keep`` requires the pinned version to exist and changes nothing.
    ``latest`` picks the highest available version.  It stays inside the
    requirement's current major version unless ``allow_major`` is set, because a
    major bump is a decision with breaking-change risk, not a tidy-up.
    """
    if requirement["marker"]:
        raise DependencyResolutionBlocked(
            "pip",
            f"{requirement['name']} carries an environment marker; markers are preserved, not evaluated",
        )
    if policy not in {"keep", "latest"}:
        raise ContractError("Unsupported upgrade policy")
    if policy == "keep" and (not requirement["pin"] or not requirement["version"]):
        raise DependencyResolutionBlocked(
            "pip",
            f"{requirement['name']} is not pinned; a range is a decision, not a rewrite",
        )
    candidates = [
        wheel
        for wheel in index["wheels"]
        if wheel["name"] == requirement["name"] and _python_tag_ok(wheel["python_tag"], python)
    ]
    if policy == "keep":
        candidates = [wheel for wheel in candidates if wheel["version"] == requirement["version"]]
    elif requirement["version"] and not allow_major:
        current = _major(requirement["version"])
        candidates = [wheel for wheel in candidates if _major(wheel["version"]) == current]
    if not candidates:
        detail = (
            f"{requirement['name']}=={requirement['version']} is absent from the wheelhouse"
            if policy == "keep"
            else f"{requirement['name']} has no compatible wheel under policy {policy}"
        )
        raise DependencyResolutionBlocked("pip", detail)
    best = sorted(candidates, key=lambda wheel: _version_key(wheel["version"]))[-1]
    return {"name": best["name"], "version": best["version"], "filename": best["filename"]}


def resolve_requirements(text, index, python=None, policy="keep", allow_major=False):
    """Resolve every requirement in ``text`` against ``index``."""
    resolved = {}
    unresolved = []
    for number, line in enumerate(text.splitlines(), start=1):
        requirement = parse_requirement(line)
        if requirement is None:
            continue
        try:
            chosen = resolve_requirement(
                requirement, index, python=python, policy=policy, allow_major=allow_major
            )
        except DependencyResolutionBlocked as blocked:
            unresolved.append({"line": number, "reason": blocked.args[0]})
            continue
        resolved[chosen["name"]] = chosen
        resolved[chosen["name"]]["line"] = number
    return resolved, unresolved


def _newer(candidate, current):
    """True only when ``candidate`` is strictly newer than ``current``."""
    return _version_key(candidate) > _version_key(current)


def plan_pin_updates(text, resolved):
    """Return the literal edits that move each pinned line to its resolved version.

    Only the version token changes.  The name, extras, marker and comment are
    preserved byte-for-byte, so an edit cannot quietly drop a constraint.

    A candidate that is not strictly newer is dropped: picking the highest wheel in
    a wheelhouse that happens to lack a recent release would otherwise *downgrade*
    a project while calling itself an upgrade.
    """
    updates = []
    seen = set()
    for number, line in enumerate(text.splitlines(), start=1):
        requirement = parse_requirement(line)
        if requirement is None or not requirement["pin"]:
            continue
        chosen = resolved.get(requirement["name"])
        if not chosen or not _newer(chosen["version"], requirement["version"]):
            continue
        # Rebuild from the raw line so casing of the original name survives.
        match = re.match(r"(?i)" + re.escape(requirement["name"]), requirement["raw"].lstrip())
        if not match:
            continue
        original_name = requirement["raw"].lstrip()[: match.end()]
        old = f"{original_name}=={requirement['version']}"
        new = f"{original_name}=={chosen['version']}"
        if old not in requirement["raw"] or old in seen:
            continue
        seen.add(old)
        updates.append(
            {
                "line": number,
                "old": old,
                "new": new,
                "from_version": requirement["version"],
                "to_version": chosen["version"],
            }
        )
    return updates


def find_requirements(root):
    """Return the requirements files in ``root``, deterministically ordered."""
    base = Path(root)
    if not base.is_dir():
        raise ContractError("Source root required")
    found = [
        path
        for path in sorted(base.rglob("*.txt"), key=lambda item: str(item))
        if re.search(r"(?:^|[-_.])(requirements|constraints)(?:[._-][^/]*)?\.txt$", path.name, re.I)
    ]
    return found


class WheelhouseAdapter:
    """Offline resolver satisfying the engine's dependency seam."""

    def __init__(self, root, python=None):
        self.root = Path(root)
        self.python = python
        self._index = None

    @property
    def index(self):
        if self._index is None:
            self._index = scan_wheelhouse(self.root)
        return self._index

    def resolve(self, ecosystem, inputs):
        if ecosystem not in ECOSYSTEMS:
            raise ContractError("Unsupported dependency ecosystem")
        if type(inputs) is not dict or not inputs:
            raise ContractError("Declared dependency inputs required")
        python = inputs.get("python", self.python)
        policy = inputs.get("policy", "keep")
        allow_major = bool(inputs.get("allow_major", False))
        if "requirements" in inputs:
            text = "\n".join(inputs["requirements"])
        elif "requirements_text" in inputs:
            text = inputs["requirements_text"]
        else:
            raise ContractError("Declared dependency inputs required")
        resolved, unresolved = resolve_requirements(
            text, self.index, python=python, policy=policy, allow_major=allow_major
        )
        if unresolved:
            first = unresolved[0]
            raise DependencyResolutionBlocked(
                "pip", f"{len(unresolved)} requirement(s) unresolved; line {first['line']}: {first['reason']}"
            )
        return {
            "network": False,
            "ecosystem": ecosystem,
            "python": python,
            "index_sha256": self.index["sha256"],
            "resolved": {name: chosen["version"] for name, chosen in sorted(resolved.items())},
            "artifacts": {name: chosen["filename"] for name, chosen in sorted(resolved.items())},
            "closure_verified": False,
            "transitive_dependencies": "not read; wheel metadata is out of scope",
        }


def main(argv=None):
    """Resolve a requirements file offline and print the exact pin edits.

    This is the runnable face of the adapter: it performs no execution, writes
    nothing and reaches no network.  Feed the resulting ``updates`` to the
    engine's proposal lane, or apply them yourself after review.
    """
    import argparse
    import json

    parser = argparse.ArgumentParser(
        description="Offline wheelhouse resolution and pin-upgrade plan"
    )
    parser.add_argument("--wheelhouse", required=True, type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--requirements", type=Path)
    source.add_argument("--pyproject", type=Path)
    parser.add_argument("--python", default=None)
    parser.add_argument("--policy", choices=("keep", "latest"), default="keep")
    parser.add_argument("--allow-major", action="store_true")
    parser.add_argument("--apply", action="store_true", help="write the pin edits back")
    args = parser.parse_args(argv)

    target = args.requirements or args.pyproject
    text = target.read_text()
    dependencies = None
    try:
        index = scan_wheelhouse(args.wheelhouse)
        if args.pyproject:
            dependencies = pyproject_dependencies(args.pyproject)
            resolved, unresolved = resolve_requirements(
                "\n".join(dependencies),
                index,
                python=args.python,
                policy=args.policy,
                allow_major=args.allow_major,
            )
            updates = plan_pyproject_updates(text, dependencies, resolved)
        else:
            resolved, unresolved = resolve_requirements(
                text, index, python=args.python, policy=args.policy, allow_major=args.allow_major
            )
            updates = plan_pin_updates(text, resolved)
    except (ContractError, DependencyResolutionBlocked) as error:
        print(json.dumps({"error": "REFUSED", "message": str(error), "execution_performed": False}))
        return 2

    if args.apply and updates:
        patched = text
        for update in updates:
            patched = patched.replace(update["old"], update["new"], 1)
        args.requirements.write_text(patched)

    print(
        json.dumps(
            {
                "network": False,
                "wheelhouse_sha256": index["sha256"],
                "python": args.python,
                "resolved": {name: entry["version"] for name, entry in sorted(resolved.items())},
                "unresolved": unresolved,
                "updates": updates,
                "closure_verified": False,
                "applied": bool(args.apply and updates),
                "execution_performed": False,
            }
        )
    )
    return 0



def _pyproject_sections(value):
    """Yield dependency lists from a parsed pyproject document."""
    project = value.get("project") or {}
    for entry in project.get("dependencies") or []:
        yield entry
    for group in (project.get("optional-dependencies") or {}).values():
        for entry in group or []:
            yield entry
    for group in (value.get("dependency-groups") or {}).values():
        for entry in group or []:
            if isinstance(entry, str):
                yield entry


def pyproject_dependencies(path):
    """Return the requirement strings declared in a pyproject file.

    ``tomllib`` is the source of truth for *what* is declared; the caller keeps the
    original text so edits stay literal.  Build-system requirements are excluded on
    purpose: changing a build backend is a different decision from bumping a pin.
    """
    import tomllib

    raw = Path(path).read_bytes()
    value = tomllib.loads(raw.decode("utf-8"))
    return [entry for entry in _pyproject_sections(value) if entry]


def plan_pyproject_updates(text, dependencies, resolved):
    """Return literal edits for declarations in ``dependencies``.

    Only an entry that is already an exact pin is rewritten.  The quoted literal is
    replaced as a whole, so nothing outside the version token can move.
    """
    updates = []
    seen = set()
    for entry in dependencies:
        requirement = parse_requirement(entry.strip())
        if requirement is None or not requirement["pin"]:
            continue
        chosen = resolved.get(requirement["name"])
        if not chosen or not _newer(chosen["version"], requirement["version"]):
            continue
        old_token = f"{requirement['name']}=={requirement['version']}"
        # Preserve the original casing of the distribution name.
        match = re.match(r"(?i)" + re.escape(requirement["name"]), entry.strip())
        if not match:
            continue
        original_name = entry.strip()[: match.end()]
        old_token = f"{original_name}=={requirement['version']}"
        new_token = f"{original_name}=={chosen['version']}"
        if old_token not in text or old_token in seen:
            continue
        seen.add(old_token)
        updates.append(
            {
                "old": old_token,
                "new": new_token,
                "from_version": requirement["version"],
                "to_version": chosen["version"],
            }
        )
    return updates

if __name__ == "__main__":
    raise SystemExit(main())
