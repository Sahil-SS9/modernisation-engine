"""Offline wheelhouse adapter: resolution, refusals and literal pin edits."""

import json

import pytest

from hermes_modernisation.adapters import wheelhouse
from hermes_modernisation.dependencies import (
    DependencyResolutionBlocked,
    resolve as resolve_dependencies,
)
from hermes_modernisation.jsonio import ContractError


def _wheel(directory, filename, payload=b""):
    path = directory / filename
    path.write_bytes(payload)
    return path


@pytest.fixture
def house(tmp_path):
    root = tmp_path / "wheels"
    root.mkdir()
    for name in (
        "flask-2.3.3-py3-none-any.whl",
        "flask-2.9.0-py3-none-any.whl",
        "flask-3.0.0-py3-none-any.whl",
        "requests-2.31.0-py3-none-any.whl",
        "pkg-2.0.0-cp313-cp313-manylinux_2_17_x86_64.whl",
        "pkg-2.0.0-py3-none-any.whl",
    ):
        _wheel(root, name)
    return root


def test_scan_indexes_wheels_and_is_deterministic(house):
    first = wheelhouse.scan_wheelhouse(house)
    second = wheelhouse.scan_wheelhouse(house)
    assert first["sha256"] == second["sha256"]
    assert [entry["name"] for entry in first["wheels"]] == sorted(
        entry["name"] for entry in first["wheels"]
    )
    assert len(first["wheels"]) == 6


def test_scan_refuses_an_empty_wheelhouse(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(DependencyResolutionBlocked) as blocked:
        wheelhouse.scan_wheelhouse(empty)
    assert "no usable wheels" in str(blocked.value)


def test_scan_requires_a_directory(tmp_path):
    with pytest.raises(ContractError):
        wheelhouse.scan_wheelhouse(tmp_path / "missing")


def test_exact_pin_resolves_to_the_pinned_version(house):
    index = wheelhouse.scan_wheelhouse(house)
    resolved, unresolved = wheelhouse.resolve_requirements("flask==2.3.3\n", index)
    assert unresolved == []
    assert resolved["flask"]["version"] == "2.3.3"


def test_missing_pin_is_refused_not_guessed(house):
    index = wheelhouse.scan_wheelhouse(house)
    resolved, unresolved = wheelhouse.resolve_requirements("flask==9.9.9\n", index)
    assert resolved == {}
    assert len(unresolved) == 1
    assert "absent from the wheelhouse" in unresolved[0]["reason"]


def test_unpinned_range_is_refused_because_it_is_a_decision(house):
    index = wheelhouse.scan_wheelhouse(house)
    _, unresolved = wheelhouse.resolve_requirements("flask>=2.0\n", index)
    assert len(unresolved) == 1
    assert "not pinned" in unresolved[0]["reason"]


def test_environment_marker_is_preserved_and_refused(house):
    index = wheelhouse.scan_wheelhouse(house)
    _, unresolved = wheelhouse.resolve_requirements(
        "flask==3.0.0 ; python_version >= '3.8'\n", index
    )
    assert len(unresolved) == 1
    assert "marker" in unresolved[0]["reason"]


def test_python_tag_is_honoured(house):
    index = wheelhouse.scan_wheelhouse(house)
    # pkg ships a cp313 wheel and a pure-python wheel. A 3.14 request must take
    # the pure-python one rather than the cp313 artifact.
    resolved, unresolved = wheelhouse.resolve_requirements(
        "pkg==2.0.0\n", index, python="3.14"
    )
    assert unresolved == []
    assert resolved["pkg"]["filename"].endswith("-py3-none-any.whl")
    # Under 3.13 both are eligible; the highest version is still 2.0.0 and the
    # choice must stay deterministic across runs.
    again, _ = wheelhouse.resolve_requirements("pkg==2.0.0\n", index, python="3.14")
    assert again["pkg"]["filename"] == resolved["pkg"]["filename"]


def test_options_and_comments_are_not_requirements(house):
    index = wheelhouse.scan_wheelhouse(house)
    text = "# comment\n-r other.txt\n--index-url https://example.invalid\nflask==3.0.0\n"
    resolved, unresolved = wheelhouse.resolve_requirements(text, index)
    assert list(resolved) == ["flask"]
    assert unresolved == []


def test_adapter_satisfies_the_engine_seam(house):
    adapter = wheelhouse.WheelhouseAdapter(house, python="3.12")
    result = resolve_dependencies(
        "pip", {"requirements": ["flask==3.0.0"], "python": "3.12"}, adapter=adapter
    )
    assert result["network"] is False
    assert result["resolved"] == {"flask": "3.0.0"}
    assert result["closure_verified"] is False
    assert "not read" in result["transitive_dependencies"]


def test_seam_without_an_adapter_still_blocks(house):
    with pytest.raises(DependencyResolutionBlocked) as blocked:
        resolve_dependencies("pip", {"requirements": ["flask==3.0.0"]})
    assert "no trusted offline resolver" in str(blocked.value)


def test_adapter_refuses_an_unknown_ecosystem(house):
    adapter = wheelhouse.WheelhouseAdapter(house)
    with pytest.raises(ContractError):
        adapter.resolve("cargo", {"requirements": ["flask==3.0.0"]})


def test_adapter_reports_unresolved_requirements_as_blocked(house, tmp_path):
    adapter = wheelhouse.WheelhouseAdapter(house)
    with pytest.raises(DependencyResolutionBlocked) as blocked:
        adapter.resolve("pip", {"requirements": ["flask==1.0.0"]})
    assert "unresolved" in str(blocked.value)


def test_plan_updates_only_the_version_token(house):
    index = wheelhouse.scan_wheelhouse(house)
    text = "Flask==2.3.3  # web framework\nrequests==2.31.0\n"
    resolved, _ = wheelhouse.resolve_requirements(text, index)
    resolved["flask"]["version"] = "3.0.0"
    updates = wheelhouse.plan_pin_updates(text, resolved)
    assert len(updates) == 1
    assert updates[0]["old"] == "Flask==2.3.3"
    assert updates[0]["new"] == "Flask==3.0.0"
    # the comment and the untouched line must survive
    rewritten = text.replace(updates[0]["old"], updates[0]["new"])
    assert rewritten.splitlines()[0] == "Flask==3.0.0  # web framework"
    assert rewritten.splitlines()[1] == "requests==2.31.0"


def test_plan_updates_is_empty_when_nothing_moves(house):
    index = wheelhouse.scan_wheelhouse(house)
    text = "flask==3.0.0\n"
    resolved, _ = wheelhouse.resolve_requirements(text, index)
    assert wheelhouse.plan_pin_updates(text, resolved) == []


def test_find_requirements_is_bounded_to_manifest_names(tmp_path):
    (tmp_path / "requirements.txt").write_text("flask==3.0.0\n")
    (tmp_path / "notes.txt").write_text("not a manifest\n")
    nested = tmp_path / "sub"
    nested.mkdir()
    (nested / "dev-requirements.txt").write_text("pytest==9.1.1\n")
    found = [path.name for path in wheelhouse.find_requirements(tmp_path)]
    assert found == ["requirements.txt", "dev-requirements.txt"]


def test_normalise_follows_pep503():
    assert wheelhouse.normalise("Foo_Bar.Baz") == "foo-bar-baz"


def test_a_crafted_requirements_line_is_parsed_in_linear_time():
    """The whitespace around an absent operator was matched by two adjacent ``\\s*`` and shared with the
    marker and comment groups, so a line of spaces backtracked cubically (37 s at 8,000 characters)."""
    import time

    lines = ("a" + " " * 10_000 + "x" + " " * 10_000 + "!", "a[]" + " " * 10_000 + "x y")
    start = time.perf_counter()
    assert [wheelhouse.parse_requirement(line) for line in lines] == [None, None]
    assert time.perf_counter() - start < 0.5
    # Ordinary lines keep their meaning.
    parsed = wheelhouse.parse_requirement("Foo_Bar[x] >= 1.2 ; python_version < '3.12'  # why\n")
    assert {key: parsed[key] for key in ("name", "operator", "pin", "version", "marker", "comment")} == {
        "name": "foo-bar", "operator": ">=", "pin": False, "version": "1.2", "marker": True, "comment": "# why",
    }
    assert wheelhouse.parse_requirement("  requests==2.31.0")["pin"] is True


def test_latest_upgrades_within_the_current_major(house):
    index = wheelhouse.scan_wheelhouse(house)
    resolved, unresolved = wheelhouse.resolve_requirements(
        "flask==2.3.3\n", index, policy="latest"
    )
    assert unresolved == []
    # 3.0.0 exists but is a major bump, so it must not be chosen unasked.
    assert resolved["flask"]["version"] == "2.9.0"


def test_latest_crosses_a_major_only_when_allowed(house):
    index = wheelhouse.scan_wheelhouse(house)
    resolved, _ = wheelhouse.resolve_requirements(
        "flask==2.3.3\n", index, policy="latest", allow_major=True
    )
    assert resolved["flask"]["version"] == "3.0.0"


def test_latest_produces_the_pin_edit(house):
    index = wheelhouse.scan_wheelhouse(house)
    text = "flask==2.3.3  # web\n"
    resolved, _ = wheelhouse.resolve_requirements(text, index, policy="latest")
    updates = wheelhouse.plan_pin_updates(text, resolved)
    assert updates == [
        {
            "line": 1,
            "old": "flask==2.3.3",
            "new": "flask==2.9.0",
            "from_version": "2.3.3",
            "to_version": "2.9.0",
        }
    ]


def test_latest_still_refuses_when_no_wheel_exists(house):
    index = wheelhouse.scan_wheelhouse(house)
    resolved, unresolved = wheelhouse.resolve_requirements(
        "numpy==1.26.0\n", index, policy="latest"
    )
    assert resolved == {}
    assert len(unresolved) == 1
    assert "no compatible wheel" in unresolved[0]["reason"]


def test_adapter_carries_the_policy_through_the_seam(house):
    adapter = wheelhouse.WheelhouseAdapter(house)
    result = resolve_dependencies(
        "pip", {"requirements": ["flask==2.3.3"], "policy": "latest"}, adapter=adapter
    )
    assert result["resolved"] == {"flask": "2.9.0"}
    assert result["network"] is False


def test_unknown_policy_is_refused(house):
    index = wheelhouse.scan_wheelhouse(house)
    with pytest.raises(ContractError):
        wheelhouse.resolve_requirements("flask==2.3.3\n", index, policy="whatever")


def test_latest_never_proposes_a_downgrade(house):
    """A wheelhouse missing a newer release must not move a project backwards."""
    index = wheelhouse.scan_wheelhouse(house)
    # 9.9.9 is not in the house; the highest available flask is 3.0.0.
    text = "flask==9.9.9\n"
    resolved, unresolved = wheelhouse.resolve_requirements(
        text, index, policy="latest", allow_major=True
    )
    assert resolved["flask"]["version"] == "3.0.0"
    # 3.0.0 < 9.9.9, so no edit may be proposed.
    assert wheelhouse.plan_pin_updates(text, resolved) == []


def test_pyproject_updates_are_deduplicated_and_preserve_case():
    dependencies = ["FastAPI==0.133.1", "FastAPI==0.133.1"]
    text = 'dependencies = [\n  "FastAPI==0.133.1",\n  "FastAPI==0.133.1",\n]\n'
    resolved = {"fastapi": {"version": "0.139.0", "filename": "fastapi-0.139.0-py3-none-any.whl"}}
    updates = wheelhouse.plan_pyproject_updates(text, dependencies, resolved)
    assert len(updates) == 1
    assert updates[0]["old"] == "FastAPI==0.133.1"
    assert updates[0]["new"] == "FastAPI==0.139.0"


def test_pyproject_dependencies_reads_project_ranges(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text(
        '[project]\nname = "x"\ndependencies = ["httpx>=0.27,<1"]\n'
        '[project.optional-dependencies]\ndev = ["pytest==8.4.2"]\n'
        '[build-system]\nrequires = ["setuptools==1.0.0"]\n'
    )
    deps = wheelhouse.pyproject_dependencies(path)
    assert "httpx>=0.27,<1" in deps
    assert "pytest==8.4.2" in deps
    # build-system requirements are a different decision and are excluded
    assert "setuptools==1.0.0" not in deps


REQUIREMENTS = "# was demo==1.0.0\ndemo==1.0.0  # demo==1.0.0 explains\r\ndemo==1.0.0\n"
PYPROJECT = """# was "demo==1.0.0"
[build-system]
requires = ["demo==1.0.0"]
[project]
name = "x"
dependencies = [  # "demo==1.0.0"
    'demo==1.0.0',
]
[dependency-groups]
dev = ["demo==1.0.0"]
"""


@pytest.mark.parametrize(
    "option,name,before,after",
    [
        ("--requirements", "requirements.txt", REQUIREMENTS,
         "# was demo==1.0.0\ndemo==1.9.0  # demo==1.0.0 explains\r\ndemo==1.9.0\n"),
        ("--pyproject", "pyproject.toml", PYPROJECT,
         PYPROJECT.replace("    'demo==1.0.0',", "    'demo==1.9.0',").replace('dev = ["demo==1.0.0"]', 'dev = ["demo==1.9.0"]')),
    ],
)
def test_apply_rewrites_only_the_declared_pins_in_the_selected_file(tmp_path, capsys, option, name, before, after):
    wheels, source = tmp_path / "wheels", tmp_path / "source"
    wheels.mkdir()
    source.mkdir()
    _wheel(wheels, "demo-1.9.0-py3-none-any.whl")
    target = source / name
    target.write_bytes(before.encode())
    run = ["--wheelhouse", str(wheels), option, str(target), "--policy", "latest", "--apply"]
    assert wheelhouse.main(run) == 0
    assert '"applied": true' in capsys.readouterr().out
    assert target.read_bytes().decode() == after
    assert list(source.iterdir()) == [target]


def test_versions_sort_in_pep440_order():
    ordered = ["1.0.dev1", "1.0a1", "1.0b2", "1.0rc1", "1.0", "1.0.post1", "1.0.1", "1.9.0", "1.10", "2!0.1"]
    assert sorted(reversed(ordered), key=wheelhouse._version_key) == ordered


def test_a_release_candidate_neither_wins_selection_nor_passes_the_downgrade_check(tmp_path):
    for name in ("demo-1.0rc1-py3-none-any.whl", "demo-1.9.0-py3-none-any.whl", "demo-2.0.0rc1-py3-none-any.whl"):
        _wheel(tmp_path, name)
    index = wheelhouse.scan_wheelhouse(tmp_path)
    resolved, _ = wheelhouse.resolve_requirements("demo==1.0\n", index, policy="latest", allow_major=True)
    assert resolved["demo"]["version"] == "1.9.0"
    assert wheelhouse.plan_pin_updates("demo==1.9.0\n", {"demo": {"version": "1.0rc1"}}) == []


def _project(*dependencies, extra=""):
    return '[project]\nname = "x"\ndependencies = [' + ", ".join(dependencies) + "]\n" + extra


# (option, file text, declarations rewritten, declarations reported as left behind)
MATRIX = {
    "basic string": ("--pyproject", _project('"demo==1.0.0"'), 1, 0),
    "literal string": ("--pyproject", _project("'demo==1.0.0'"), 1, 0),
    "triple basic": ("--pyproject", _project('''"""demo==1.0.0"""'''), 1, 0),
    "triple literal": ("--pyproject", _project("'''demo==1.0.0'''"), 1, 0),
    "spaced": ("--pyproject", _project('"demo == 1.0.0"'), 0, 1),
    "extras": ("--pyproject", _project('"demo[fast]==1.0.0"'), 0, 1),
    # A planned pin moves everywhere it can be edited; leaving a copy behind would pin two versions at once.
    "spaced copy follows": ("--pyproject", _project('"demo==1.0.0"', extra='[dependency-groups]\ndev = ["demo == 1.0.0"]\n'), 2, 0),
    "extras copy follows": ("--pyproject", _project('"demo==1.0.0"', extra='[dependency-groups]\ndev = ["demo[fast]==1.0.0"]\n'), 2, 0),
    "marker copy follows": ("--pyproject", _project('"demo==1.0.0"', extra='[dependency-groups]\ndev = ["demo==1.0.0; os_name == \'nt\'"]\n'), 2, 0),
    "requirement copy left and reported": ("--requirements", "demo==1.0.0\ndemo == 1.0.0\n", 1, 1),
    "requirement": ("--requirements", "demo==1.0.0\n", 1, 0),
    "requirement spaced": ("--requirements", "demo == 1.0.0\n", 0, 1),
    "requirement extras": ("--requirements", "demo[fast]==1.0.0\n", 0, 1),
    "requirement hashes": ("--requirements", "demo==1.0.0 \\\n    --hash=sha256:aa\n", 0, 1),
    "nothing behind": ("--requirements", "demo==1.9.0\n", 0, 0),
}


@pytest.mark.parametrize("case", MATRIX)
def test_what_is_planned_is_what_apply_changes(tmp_path, capsys, monkeypatch, case):
    option, before, rewritten, left = MATRIX[case]
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    _wheel(wheels, "demo-1.9.0-py3-none-any.whl")
    target = tmp_path / ("pyproject.toml" if option == "--pyproject" else "requirements.txt")
    target.write_bytes(before.encode())
    run = ["--wheelhouse", str(wheels), option, str(target), "--policy", "latest"]

    assert wheelhouse.main(run) == 0
    planned = json.loads(capsys.readouterr().out)
    assert target.read_bytes().decode() == before and planned["applied"] is False
    if not rewritten:
        monkeypatch.setattr(type(target), "write_bytes", lambda *_: pytest.fail("wrote a file it did not change"))
    assert wheelhouse.main([*run, "--apply"]) == 0
    applied = json.loads(capsys.readouterr().out)
    after = target.read_bytes().decode()

    assert planned["updates"] == applied["updates"] and planned["unsupported"] == applied["unsupported"]
    assert applied["applied"] is (after != before) and bool(applied["updates"]) is bool(rewritten)
    assert after.count("1.9.0") == before.count("1.9.0") + rewritten
    assert after.replace("1.9.0", "1.0.0") == before.replace("1.9.0", "1.0.0")
    assert len(applied["unsupported"]) == left, applied["unsupported"]

