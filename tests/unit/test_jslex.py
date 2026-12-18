"""Lexical TypeScript/JavaScript facts: what it finds, and that it never executes."""

import time

from hermes_modernisation import jslex

SOURCE = b"""\
import React from "react";
import { useState, useEffect } from "react";
import "./styles.css";

export interface Props {
  title: string;
}

export type Mode = "on" | "off";

export enum Level {
  Low,
  High,
}

const legacy = require("legacy-lib");

export function render(props: Props) {
  return null;
}

export class Panel {
  mount() {}
}

export const Panel2 = () => null;

async function load() {
  const mod = await import("./lazy");
  return mod;
}
"""


def test_declarations_are_found_with_line_numbers():
    symbols, _ = jslex.facts("app.tsx", SOURCE)
    by_name = {entry["name"]: entry for entry in symbols}
    assert by_name["Props"]["kind"] == "InterfaceDeclaration"
    assert by_name["Mode"]["kind"] == "TypeAlias"
    assert by_name["Level"]["kind"] == "EnumDeclaration"
    assert by_name["render"]["kind"] == "FunctionDeclaration"
    assert by_name["Panel"]["kind"] == "ClassDeclaration"
    assert by_name["Panel2"]["kind"] == "ArrowFunction"
    assert by_name["load"]["kind"] == "FunctionDeclaration"
    # line numbers point at the declaration
    assert SOURCE.decode().splitlines()[by_name["render"]["line"] - 1].startswith("export function render")


def test_import_forms_are_found_once_per_line():
    _, dependencies = jslex.facts("app.tsx", SOURCE)
    modules = [entry["module"] for entry in dependencies]
    # Two distinct import lines legitimately reference react; the point is that no
    # single line is reported twice.
    assert modules.count("react") == 2
    pairs = [(entry["line"], entry["module"]) for entry in dependencies]
    assert len(pairs) == len(set(pairs))
    assert "./styles.css" in modules
    assert "legacy-lib" in modules
    assert "./lazy" in modules


def test_every_dependency_is_marked_unverified():
    _, dependencies = jslex.facts("app.tsx", SOURCE)
    assert dependencies
    assert {entry["resolution"] for entry in dependencies} == {"unverified"}


def test_indented_declarations_are_found():
    symbols, dependencies = jslex.facts(
        "nested.ts", 'class Outer {\n  inner() {}\n}\n  function indented() {}\n'
    )
    assert [entry["name"] for entry in symbols] == ["Outer", "indented"]


def test_empty_file_yields_nothing():
    assert jslex.facts("empty.ts", b"") == ([], [])


def test_text_input_is_accepted_as_well_as_bytes():
    symbols, _ = jslex.facts("plain.js", "function plain() {}\n")
    assert [entry["name"] for entry in symbols] == ["plain"]


def test_it_does_not_execute_the_file():
    # A file that would raise if imported is only ever read.
    symbols, _ = jslex.facts("boom.js", "throw new Error('should never run');\nfunction after() {}\n")
    assert [entry["name"] for entry in symbols] == ["after"]


# Lines a crafted or minified file can carry. Overlapping quantifiers in the old import/export patterns
# backtracked cubically on them: 0.13 s at 800 characters, about a minute at 6,400.
HOSTILE = (
    "import " + " " * 10_000 + "x",
    "export " + " " * 10_000 + "x",
    "import " + "a " * 5_000 + "from",
    "export " + "from " * 2_000 + "x",
)


def test_a_long_hostile_line_is_answered_quickly_through_the_inventory(tmp_path):
    from hermes_modernisation.inventory import assess

    (tmp_path / "hostile.ts").write_text("\n".join(HOSTILE) + '\nimport ok from "fine";\n')
    start = time.perf_counter()
    result = assess(tmp_path)
    assert time.perf_counter() - start < 1.0
    assert [entry["module"] for entry in result["dependencies"]] == ["fine"]


def test_the_specifier_scan_is_linear_without_the_line_cap():
    # The cap is the second line of defence, not the only one: the scan itself stays linear.
    start = time.perf_counter()
    for line in HOSTILE:
        assert jslex._module_specifier(line * 10) is None
    assert time.perf_counter() - start < 0.5


def test_import_and_export_forms_keep_their_meaning():
    source = "\n".join([
        'import def from "a";',
        "import {x, y} from 'b'",
        'import "c";',
        'export { z } from "d";',
        "export * from 'e'",
        'export const s = "not-a-module";',
        'import\t{t}\tfrom\t"g"',
        'const r = require("h")',
        'await import("i")',
        'import x from "j"; const k = require("k")',
    ])
    _, dependencies = jslex.facts("forms.ts", source)
    assert [entry["module"] for entry in dependencies] == ["a", "b", "c", "d", "e", "g", "h", "i", "j", "k"]


def test_a_line_over_the_cap_is_skipped_and_a_line_at_it_is_read():
    at_cap = 'import x from "kept"; function kept() {}'.ljust(jslex.MAX_LINE)
    over = 'import y from "skipped"; function skipped() {}'.ljust(jslex.MAX_LINE + 1)
    symbols, dependencies = jslex.facts("bundle.js", "\n".join([at_cap, over]))
    assert [entry["module"] for entry in dependencies] == ["kept"]
    assert [entry["name"] for entry in symbols] == []  # a declaration must start the line
    symbols, _ = jslex.facts("bundle.js", "function kept() {}".ljust(jslex.MAX_LINE))
    assert [entry["name"] for entry in symbols] == ["kept"]
