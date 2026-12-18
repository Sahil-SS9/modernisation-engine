"""Lexical TypeScript/JavaScript facts.

This is deliberately *not* a parser.  There is no JavaScript grammar here and no
attempt at scope resolution: it finds declarations and module specifiers by
pattern.  That is enough to inventory a codebase and to say what a file imports,
and it is not enough to claim anything about behaviour, so every dependency it
reports carries ``resolution: "unverified"`` exactly like the Python lane.

Known blind spots, stated rather than hidden:

* Patterns are anchored at the start of a line, so a declaration nested inside an
  object literal or written after another statement on the same line is missed.
* A string containing the word ``class Foo`` on its own line will be reported as a
  class.  Comments are not stripped for the same reason: stripping them safely
  needs a tokeniser.
* JSX, decorators, generics and method bodies are not interpreted.
* A line longer than ``MAX_LINE`` characters (a minified bundle) is skipped whole.

Nothing here executes or imports the file.
"""

import re

# A line longer than this is skipped before any pattern runs: a minified bundle puts a whole module on
# one line, and line-anchored patterns learn nothing useful there. The scans below are linear anyway;
# the cap bounds the work any one line can cost.
MAX_LINE = 2_000

# Declaration patterns, anchored at line start (allowing indentation) so that a
# match cannot start in the middle of an expression.
_DECLARATIONS = (
    ("FunctionDeclaration", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)\s*\(")),
    ("ClassDeclaration", re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)")),
    ("ArrowFunction", re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)\n]*\)|[A-Za-z_$][\w$]*)\s*=>")),
    ("FunctionExpression", re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?function\b")),
    ("InterfaceDeclaration", re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z_$][\w$]*)")),
    ("TypeAlias", re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z_$][\w$]*)\s*=")),
    ("EnumDeclaration", re.compile(r"^\s*(?:export\s+)?(?:const\s+)?enum\s+([A-Za-z_$][\w$]*)")),
)

_MODULE_HEAD = re.compile(r"\s*(import|export)\s")
_QUOTED = re.compile(r"['\"]([^'\"]+)['\"]")
_CALLS = (
    re.compile(r"\brequire\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"),
    re.compile(r"\bimport\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"),
)


def _module_specifier(line):
    """The module an ``import ... from "m"``, ``import "m"`` or ``export ... from "m"`` line names.

    One left-to-right pass: find the first quote after the keyword, then check what precedes it is
    nothing (a bare import) or ends in ``from``. The patterns this replaces let ``\\s+``, ``[^'"]*?``
    and ``\\s+`` trade the same whitespace, so a long line of spaces backtracked cubically.
    """
    head = _MODULE_HEAD.match(line)
    if not head:
        return None
    quotes = [i for i in (line.find("'", head.end()), line.find('"', head.end())) if i != -1]
    if not quotes:
        return None
    quote = min(quotes)
    between = line[head.end():quote]
    tail = between.rstrip()
    from_clause = tail != between and tail.endswith("from") and len(tail) > 4 and tail[-5].isspace()
    if not (from_clause or (head.group(1) == "import" and not tail)):
        return None
    match = _QUOTED.match(line, quote)
    return match.group(1) if match else None


def facts(path, raw):
    """Return ``(symbols, dependencies)`` for one TypeScript/JavaScript file."""
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else raw
    symbols = []
    dependencies = []
    seen_symbols = set()
    seen_imports = set()
    for number, line in enumerate(text.splitlines(), start=1):
        if len(line) > MAX_LINE:
            continue
        for kind, pattern in _DECLARATIONS:
            match = pattern.match(line)
            if not match:
                continue
            key = (number, kind, match.group(1))
            if key in seen_symbols:
                continue
            seen_symbols.add(key)
            symbols.append({"path": path, "line": number, "name": match.group(1), "kind": kind})
            break
        modules = [_module_specifier(line)] + [
            match.group(1) for match in (pattern.search(line) for pattern in _CALLS) if match
        ]
        for module in modules:
            if module is None:
                continue
            key = (number, module)
            if key in seen_imports:
                continue
            seen_imports.add(key)
            dependencies.append(
                {"path": path, "line": number, "module": module, "resolution": "unverified"}
            )
    return symbols, dependencies
