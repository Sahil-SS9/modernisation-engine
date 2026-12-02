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

Nothing here executes or imports the file.
"""

import re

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

_IMPORTS = (
    re.compile(r"^\s*import\s+(?:[^'\"]*?\s+from\s+)?['\"]([^'\"]+)['\"]"),
    re.compile(r"^\s*export\s+[^'\"]*?\s+from\s+['\"]([^'\"]+)['\"]"),
    re.compile(r"\brequire\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"),
    re.compile(r"\bimport\s*\(\s*['\"]([^'\"]+)['\"]\s*\)"),
)


def facts(path, raw):
    """Return ``(symbols, dependencies)`` for one TypeScript/JavaScript file."""
    text = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else raw
    symbols = []
    dependencies = []
    seen_symbols = set()
    seen_imports = set()
    for number, line in enumerate(text.splitlines(), start=1):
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
        for pattern in _IMPORTS:
            match = pattern.search(line)
            if not match:
                continue
            module = match.group(1)
            key = (number, module)
            if key in seen_imports:
                continue
            seen_imports.add(key)
            dependencies.append(
                {"path": path, "line": number, "module": module, "resolution": "unverified"}
            )
    return symbols, dependencies
