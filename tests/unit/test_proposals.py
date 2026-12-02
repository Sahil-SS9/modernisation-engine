import hashlib
import pytest
from hermes_modernisation.proposals import (forbidden_edit, stage_candidate, validate_proposal)
from hermes_modernisation.identity import snapshot
from hermes_modernisation.jsonio import ContractError


def fixture(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    (repo / "module.py").write_text("def double(x):\n    return x*2\n")
    proposal = {
        "schema_version": 1,
        "source_digest": snapshot(repo)["digest"],
        "goal": "modernise",
        "changes": [
            {
                "path": "module.py",
                "before_sha256": hashlib.sha256(
                    (repo / "module.py").read_bytes()
                ).hexdigest(),
                "replacement": "def double(x):\n    return x+x\n",
            }
        ],
        "allowed_paths": ["module.py"],
        "planned_differences": [],
    }
    return repo, proposal


def test_separate_candidate_keeps_original_and_tests_unchanged(tmp_path):
    repo, p = fixture(tmp_path)
    (repo / "tests").mkdir()
    (repo / "tests/test_api.py").write_text("assert True\n")
    p["source_digest"] = snapshot(repo)["digest"]
    destination = tmp_path / "candidate"
    result = stage_candidate(repo, destination, p)
    assert (repo / "module.py").read_text().endswith("return x*2\n")
    assert (destination / "module.py").read_text().endswith("return x+x\n")
    assert (destination / "tests/test_api.py").read_bytes() == (
        repo / "tests/test_api.py"
    ).read_bytes()
    assert result["source_digest"] != result["candidate_digest"]
    assert result["approved"] is False and result["execution_performed"] is False
    with pytest.raises(ContractError):
        stage_candidate(repo, destination, p)


@pytest.mark.parametrize(
    "path",
    [
        "../escape",
        "/etc/passwd",
        "tests/test_api.py",
        ".git/config",
        "oracle.json",
        "pyproject.toml",
    ],
)
def test_protected_or_unapproved_paths_refused(tmp_path, path):
    repo, p = fixture(tmp_path)
    p["changes"][0]["path"] = path
    with pytest.raises(ContractError):
        validate_proposal(repo, p)


def test_stale_input_missing_bytes_and_arbitrary_fields_refused(tmp_path):
    repo, p = fixture(tmp_path)
    p["changes"][0]["before_sha256"] = "b" * 64
    with pytest.raises(ContractError):
        validate_proposal(repo, p)
    repo, p = fixture(tmp_path / "second")
    p["approved"] = True
    with pytest.raises(ContractError):
        validate_proposal(repo, p)


def _dependency_proposal(repo, path):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("fixture-package==1\n")
    return {
        "schema_version": 1,
        "source_digest": snapshot(repo)["digest"],
        "goal": "modernise",
        "changes": [
            {
                "path": path,
                "before_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "replacement": "fixture-package==2\n",
            }
        ],
        "allowed_paths": [path],
        "planned_differences": [],
    }


@pytest.mark.parametrize(
    "path",
    [
        "requirements.txt",
        "requirements-dev.txt",
        "requirements_dev.txt",
        "requirements_prod.txt",
        "requirements/dev.txt",
        "requirements/base.in",
        "bun.lock",
        # Suffix-form requirements files are the same manifest class: pip reads
        # `dev-requirements.txt` exactly like `requirements-dev.txt`.
        "dev-requirements.txt",
        "test-requirements.txt",
        "docs/requirements-docs-extra.txt",
        # pip constraints files pin resolved dependency versions.
        "constraints.txt",
        # conda environment files declare the dependency set.
        "environment.yml",
        "environment.yaml",
        "conda.yaml",
        # Further ecosystem lockfiles are dependency manifests too.
        "packages.lock.json",
        "Podfile.lock",
        "mix.lock",
        "pubspec.lock",
        "renv.lock",
        "gradle.lockfile",
        # Separator variants: the same manifest written with "_" or "." instead
        # of "-" must not slip through the class.
        "requirements_test.txt",
        "test_requirements.in",
        "constraints-dev.txt",
        # conda/property-name variants
        "conda.yml",
        "environment-prod.yml",
        # Lockfile suffix families and declaration siblings.
        "npm-shrinkwrap.json",
        "Directory.Packages.props",
        "Package.swift",
        "conanfile.txt",
        "vcpkg.json",
        "stack.yaml",
        "cabal.project.freeze",
        "Podfile",
        "pubspec.yaml",
        "mix.exs",
        "packages.config",
        "libs.versions.toml",
        # Reviewer-identified residual standard manifests.
        "Package.resolved",
        "Cartfile.resolved",
        "Manifest.toml",
        "build.sbt",
        "ivy.xml",
        "dev-environment.yml",
    ],
)
def test_dependency_manifest_variants_are_refused_even_when_allowlisted(
    tmp_path, path
):
    repo, _ = fixture(tmp_path)
    proposal = _dependency_proposal(repo, path)
    with pytest.raises(ContractError, match="Protected"):
        validate_proposal(repo, proposal)
    with pytest.raises(ContractError, match="Protected"):
        stage_candidate(repo, tmp_path / "candidate", proposal)
    assert not (tmp_path / "candidate").exists()


@pytest.mark.parametrize(
    "path",
    [
        "environmental.yml",
        "environments.yml",
    ],
)
def test_environment_named_paths_are_refused_for_the_right_reason(path):
    # Not refusable as a "conda environment manifest" — refused because .yml is
    # not an editable source kind under the default-deny policy.
    assert forbidden_edit(path) == "not an editable source file"


@pytest.mark.parametrize(
    "path",
    [
        "docs/environment.md",
        "src/environmental.py",
        "src/conda_utils.py",
        "src/app.py",
        "docs/guide.md",
        "web/index.html",
        "src/styles.css",
        "module.py",
    ],
)
def test_source_and_prose_paths_remain_editable(path):
    assert forbidden_edit(path) is None


@pytest.mark.parametrize(
    "path",
    [
        # Project/build manifests that would pass an extension-only allowlist.
        "conftest.py",
        "setup.py",
        "Package.swift",
        "mix.exs",
        "webpack.config.js",
        # Build manifests that use a prose or source extension.
        "CMakeLists.txt",
        "cmake/CMakeLists.txt",
        "CMakeLists.TXT",
        "meson_options.txt",
        "gems.rb",
        "api/gems.rb",
        "Package@swift-5.9.swift",
        "project/Build.scala",
        "project/Dependencies.scala",
        "sub/project/Dependencies.scala",
        "Subs/Package@swift-5.9.swift",
        "rakefile.rb",
        "build.zig",
        "build.clj",
        "project.clj",
        "build.boot",
        "xmake.lua",
        # Tool/build configs in module extensions.
        "webpack.config.mjs",
        "webpack.config.cjs",
        "rollup.config.mjs",
        "next.config.js",
        "nuxt.config.ts",
        "svelte.config.js",
        "astro.config.mjs",
        "tailwind.config.js",
        "vite.config.mts",
    ],
)
def test_manifest_source_names_are_refused_as_manifests(path):
    assert forbidden_edit(path) == "dependency, build or test manifest"


@pytest.mark.parametrize(
    "path",
    [
        # Ordinary source in languages the first allowlist missed.  Refusing
        # these would block a real migration, so they are regressions, not
        # policy.
        "src/types.mts",
        "src/types.cts",
        "src/foo.hh",
        "src/foo.hxx",
        "src/foo.ipp",
        "src/foo.tpp",
        "src/foo.inl",
        "src/kernel.cu",
        "src/kernel.cuh",
        "src/core.fs",
        "src/core.fsx",
        "src/core.clj",
        "src/core.cljs",
        "src/main.zig",
        "src/main.nim",
        "src/main.ml",
        "src/Main.groovy",
        "src/Module.vb",
        "src/token.sol",
        "src/boot.asm",
        "src/solver.f90",
        "src/cython.pyx",
        "src/cython.pxd",
        "src/gui.pyw",
        "lib/tasks/db.rake",
        "app/views/page.erb",
        "app/views/page.ejs",
        "app/views/page.hbs",
    ],
)
def test_source_languages_and_templates_remain_editable(path):
    assert forbidden_edit(path) is None


@pytest.mark.parametrize(
    "path",
    [
        # Application code whose name merely ends in ".config.ts".  Refusing
        # these blocks ordinary Angular/Nest work, so it is a false positive.
        "src/app.config.ts",
        "src/db.config.ts",
        "src/nest.config.ts",
        # Source whose name merely contains a manifest stem.  The round-six
        # patterns were unanchored and refused these.
        "src/mypackage.swift",
        "src/package_helper.swift",
        "myproject/Build.scala",
        "src/myproject/Dependencies.scala",
    ],
)
def test_application_config_modules_remain_editable(path):
    assert forbidden_edit(path) is None


@pytest.mark.parametrize(
    "path",
    [
        "vendor/modules.txt",
        "vendor/modules.TXT",
    ],
)
def test_go_vendor_manifest_is_refused(path):
    assert forbidden_edit(path) == "dependency, build or test manifest"


@pytest.mark.parametrize(
    "path",
    [
        # Unknown manifests and configuration formats: default-deny.
        "Project.toml",
        "Manifest.toml",
        "ivy.xml",
        "packages.config",
        "Cartfile",
        "config/settings.yaml",
        "app/data.json",
        "ci/gitlab-ci.yml",
        "data/seed.csv",
        "assets/logo.png",
    ],
)
def test_default_deny_refuses_non_source_kinds(path):
    assert forbidden_edit(path) == "not an editable source file"


def test_ordinary_requirements_module_is_not_a_dependency_manifest(tmp_path):
    repo, _ = fixture(tmp_path)
    module = repo / "src/requirements.py"
    module.parent.mkdir(parents=True)
    module.write_text("VALUE = 1\n")
    proposal = {
        "schema_version": 1,
        "source_digest": snapshot(repo)["digest"],
        "goal": "modernise",
        "changes": [
            {
                "path": "src/requirements.py",
                "before_sha256": hashlib.sha256(module.read_bytes()).hexdigest(),
                "replacement": "VALUE = 2\n",
            }
        ],
        "allowed_paths": ["src/requirements.py"],
        "planned_differences": [],
    }
    validated, _ = validate_proposal(repo, proposal)
    result = stage_candidate(repo, tmp_path / "candidate", validated)
    assert (tmp_path / "candidate/src/requirements.py").read_text() == "VALUE = 2\n"
    assert result["changed_paths"] == ["src/requirements.py"]
