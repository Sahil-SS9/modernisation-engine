"""Data-only source-replacement proposals and isolated candidate materialisation.

No LLM, shell, install, owner approval or execution. Dependency/build files need
a separate trusted migration contract; this initial lane refuses their edits.
"""

import hashlib
import re
from pathlib import Path
from .identity import snapshot, read_source, safe_relative
from .jsonio import ContractError, dumps, loads

FIELDS = {
    "schema_version",
    "source_digest",
    "goal",
    "changes",
    "allowed_paths",
    "planned_differences",
}
PROTECTED = {
    "tests",
    "test",
    "fixtures",
    "evidence",
    "oracle",
    "oracles",
    "schemas",
    ".github",
}
# Default-deny.  A path may be changed only when it is a reviewed *kind* of
# source file.  A name-based deny-list can never close the manifest class: every
# ecosystem names its lockfile differently and a vendor-specific manifest always
# slips through.  Allow-listing the editable kinds inverts that: an unrecognised
# file is refused rather than trusted.
EDITABLE_EXTENSIONS = {
    # source code
    ".py", ".pyi", ".pyw", ".pyx", ".pxd", ".js", ".jsx", ".mjs", ".cjs",
    ".ts", ".tsx", ".mts", ".cts", ".vue", ".svelte", ".rb", ".rake", ".go",
    ".rs", ".java", ".kt", ".scala", ".groovy", ".cs", ".vb", ".php",
    ".c", ".h", ".cc", ".cxx", ".cpp", ".hpp", ".hh", ".hxx", ".ipp", ".tpp",
    ".inl", ".m", ".mm", ".cu", ".cuh", ".swift", ".dart", ".ex", ".exs",
    ".erl", ".hrl", ".hs", ".lhs", ".clj", ".cljs", ".cljc", ".lua", ".pl",
    ".pm", ".r", ".jl", ".ml", ".mli", ".zig", ".nim", ".fs", ".fsi", ".fsx",
    ".sol", ".asm", ".s", ".f", ".for", ".f90", ".f95", ".f03", ".sql",
    ".sh", ".bash", ".zsh", ".fish", ".ps1", ".proto", ".graphql", ".gql",
    ".tf", ".ipynb",
    # templates, styles and markup
    ".html", ".htm", ".css", ".scss", ".sass", ".less", ".styl", ".svg",
    ".erb", ".ejs", ".hbs", ".mustache", ".jinja", ".j2", ".twig", ".liquid",
    ".pug", ".njk", ".haml", ".slim",
    # prose
    ".md", ".mdx", ".markdown", ".rst", ".adoc", ".txt", ".text",
    # shell variants without a POSIX shebang
    ".bat", ".cmd",
}
# ``.txt`` is an ordinary data kind; the only dependency manifests that use it
# are the pip requirements/constraints families, so carve those out by name.
MANIFEST_TXT_PATTERN = re.compile(
    r"(?:[^/]*[-_.])?(?:requirements|constraints)(?:[._-][^/]+)?\.txt\Z"
)
# Files whose extension looks like source but which define a project's build or
# dependency set.  Keep this list explicit and small; it is a carve-out, not the
# policy.
MANIFEST_SOURCE_NAMES = {
    "setup.py",
    "conftest.py",
    "conanfile.py",
    "conanfile.txt",
    "package.swift",
    "mix.exs",
    "rakefile",
    "rakefile.rb",
    "sconstruct",
    "sconscript",
    "cmakelists.txt",
    "meson.build",
    "meson_options.txt",
    "gems.rb",
    "gems.locked",
    "gulpfile.js",
    "gruntfile.js",
    "noxfile.py",
    "dodo.py",
    "fabfile.py",
    "build.zig",
    "build.clj",
    "project.clj",
    "build.boot",
    "xmake.lua",
    "webpack.config.js",
    "webpack.config.ts",
    "vite.config.js",
    "vite.config.ts",
    "rollup.config.js",
    "rollup.config.ts",
}
# Some ecosystems declare their dependency set *in source files*, so no
# extension allowlist can separate them by kind.  These path shapes are the
# remainder; keep them narrow.
MANIFEST_PATH_PATTERNS = (
    # Swift versioned manifest, e.g. Package@swift-5.9.swift.  Anchored to a
    # path boundary: "src/mypackage.swift" is source, not a manifest.
    re.compile(r"(?:^|/)package(?:@[^/]*)?\.swift\Z"),
    # sbt build definitions.  Anchored, so a directory that merely ends in
    # "project" ("myproject/Build.scala") is not caught.
    re.compile(r"(?:^|/)project/[^/]*\.scala\Z"),
    re.compile(r"[^/]*\.sbt\Z"),
    # Go vendored dependency manifest
    re.compile(r"(?:^|/)vendor/modules\.txt\Z"),
)
# Build and tool configs written as modules.  Matched by conventional prefix
# rather than a blanket "*.config.*", because application modules legitimately
# end in ".config.ts" — Angular's app.config.ts is source, and refusing it would
# block real work.
TOOL_CONFIG_PREFIXES = (
    "vite.config.", "vitest.config.", "webpack.config.", "rollup.config.",
    "esbuild.config.", "tsup.config.", "next.config.", "nuxt.config.",
    "svelte.config.", "astro.config.", "tailwind.config.", "postcss.config.",
    "babel.config.", "jest.config.", "playwright.config.", "cypress.config.",
    "eslint.config.", "prettier.config.", "gatsby-config.", "gatsby-node.",
    "quasar.config.", "electron.vite.config.", "windi.config.",
)


def _editable_kind(name):
    """Return why a file name is not an editable source kind, or None."""
    lower = name.lower()
    if lower in MANIFEST_SOURCE_NAMES:
        return "dependency, build or test manifest"
    if MANIFEST_TXT_PATTERN.fullmatch(lower):
        return "dependency, build or test manifest"
    if Path(lower).suffix not in EDITABLE_EXTENSIONS:
        return "not an editable source file"
    return None


def forbidden_edit(path):
    """Return why a path is outside this lane, or None when it is permitted."""
    parts = Path(path).parts
    name = Path(path).name
    if any(part in PROTECTED for part in parts):
        return "protected directory"
    if any(part.startswith(".") for part in parts):
        return "hidden path"
    posix = "/".join(part.lower() for part in parts)
    if any(pattern.search(posix) for pattern in MANIFEST_PATH_PATTERNS):
        return "dependency, build or test manifest"
    if name.lower().startswith(TOOL_CONFIG_PREFIXES):
        return "dependency, build or test manifest"
    kind = _editable_kind(name)
    if kind is not None:
        return kind
    # A pip requirements tree: any .txt beneath a "requirements" directory.
    if name.lower().endswith(".txt") and any(
        part.lower() == "requirements" for part in parts[:-1]
    ):
        return "dependency, build or test manifest"
    if name.startswith("test_"):
        return "test file"
    return None


def validate_proposal(source, proposal):
    proposal = loads(dumps(proposal))
    if (
        set(proposal) != FIELDS
        or type(proposal["schema_version"]) is not int
        or proposal["schema_version"] != 1
    ):
        raise ContractError("Unsupported or unknown proposal fields")
    if type(proposal["goal"]) is not str or not 1 <= len(proposal["goal"]) <= 4000:
        raise ContractError("Bounded migration goal required")
    if proposal["planned_differences"] != []:
        raise ContractError(
            "Planned behavioural differences require a separate owner contract; unavailable"
        )
    paths = proposal["allowed_paths"]
    changes = proposal["changes"]
    if (
        type(paths) is not list
        or not 1 <= len(paths) <= 100
        or len(set(paths)) != len(paths)
    ):
        raise ContractError("Bounded distinct path allowlist required")
    if type(changes) is not list or not 1 <= len(changes) <= 100:
        raise ContractError("Bounded changes required")
    manifest = snapshot(Path(source))
    if manifest["digest"] != proposal["source_digest"]:
        raise ContractError("Proposal source identity is stale")
    names = set()
    total = 0
    for change in changes:
        if type(change) is not dict or set(change) != {
            "path",
            "before_sha256",
            "replacement",
        }:
            raise ContractError("Invalid source replacement")
        path = safe_relative(change["path"])
        if (
            path not in paths
            or path in names
            or forbidden_edit(path) is not None
        ):
            raise ContractError("Protected, duplicate or out-of-contract edit")
        if not re.fullmatch(r"[a-f0-9]{64}", change["before_sha256"]):
            raise ContractError("Expected source digest required")
        raw, _ = read_source(source, path)
        if hashlib.sha256(raw).hexdigest() != change["before_sha256"]:
            raise ContractError("Original source bytes changed")
        if type(change["replacement"]) is not str:
            raise ContractError("Replacement must be literal text")
        replacement = change["replacement"].encode("utf-8")
        total += len(replacement)
        if total > 524288 or b"\0" in replacement:
            raise ContractError("Replacement payload limit exceeded")
        names.add(path)
    if set(paths) != names:
        raise ContractError(
            "Every allowlisted path requires exactly one explicit change"
        )
    return proposal, manifest


def stage_candidate(source, destination, proposal):
    source = Path(source)
    destination = Path(destination)
    proposal, manifest = validate_proposal(source, proposal)
    if (
        not destination.is_absolute()
        or destination.exists()
        or destination.is_symlink()
        or destination.parent.resolve() != destination.parent
    ):
        raise ContractError("Fresh unambiguous candidate destination required")
    if destination.is_relative_to(source) or source.is_relative_to(destination):
        raise ContractError("Candidate must be separate from source")
    destination.mkdir(mode=0o700)
    # Keep a partial candidate after failure for diagnosis; never overwrite/reuse it.
    for record in manifest["directories"]:
        (destination / record["path"]).mkdir(parents=True, exist_ok=True, mode=0o700)
    replacements = {
        change["path"]: change["replacement"].encode() for change in proposal["changes"]
    }
    for record in manifest["files"]:
        raw, mode = read_source(source, record["path"])
        if hashlib.sha256(raw).hexdigest() != record["sha256"]:
            raise ContractError("Source changed during materialisation")
        target = destination / record["path"]
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with target.open("xb") as stream:
            stream.write(replacements.get(record["path"], raw))
        target.chmod(mode)
    for record in sorted(
        manifest["directories"],
        key=lambda value: value["path"].count("/"),
        reverse=True,
    ):
        (destination / record["path"]).chmod(record["mode"])
    after = snapshot(destination)
    if snapshot(source)["digest"] != manifest["digest"]:
        raise ContractError("Source changed during materialisation")
    changed = {
        record["path"]
        for record in manifest["files"]
        if next(item for item in after["files"] if item["path"] == record["path"])
        != record
    }
    if changed - set(replacements):
        raise ContractError("Unexpected candidate changes")
    return {
        "schema_version": 1,
        "source_digest": manifest["digest"],
        "candidate_digest": after["digest"],
        "proposal_digest": hashlib.sha256(dumps(proposal)).hexdigest(),
        "changed_paths": sorted(changed),
        "approved": False,
        "execution_performed": False,
        "verdict": "NOT_PROVEN",
    }
