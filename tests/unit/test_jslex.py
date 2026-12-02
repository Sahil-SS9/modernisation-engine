"""Lexical TypeScript/JavaScript facts: what it finds, and that it never executes."""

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
