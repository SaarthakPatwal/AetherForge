"""Turn proposed source into a reviewable diff, after a static safety policy.

The policy is a first filter, not the security boundary. The restricted
container in ``sandbox`` is what isolates code that passes it.
"""

import ast
import difflib

MAX_SOURCE_CHARS = 8_000
MAX_CHANGED_LINES = 60
_ALLOWED_IMPORTS = {
    "collections",
    "dataclasses",
    "datetime",
    "functools",
    "itertools",
    "math",
    "re",
    "typing",
}
_FORBIDDEN_NAMES = {
    "__import__",
    "breakpoint",
    "compile",
    "delattr",
    "eval",
    "exec",
    "exit",
    "getattr",
    "globals",
    "input",
    "locals",
    "open",
    "quit",
    "setattr",
    "vars",
}


class PatchRejected(ValueError):
    """The proposed source violates the static patch policy."""


def build_patch(path: str, original: str, proposed: str) -> str:
    """Validate a complete replacement file and return its unified diff."""
    proposed = proposed.replace("\r\n", "\n").strip("\n") + "\n"
    if len(proposed) > MAX_SOURCE_CHARS or "\x00" in proposed:
        raise PatchRejected("The proposed file is too large or is not text.")
    if proposed == original:
        raise PatchRejected("The proposal does not change the file.")
    check_policy(original, proposed)
    body = list(
        difflib.unified_diff(
            original.splitlines(True),
            proposed.splitlines(True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        )
    )
    changed = sum(line[0] in "+-" for line in body[2:])
    if changed > MAX_CHANGED_LINES:
        raise PatchRejected("The proposal changes too many lines to review.")
    return f"diff --git a/{path} b/{path}\n" + "".join(body)


def check_policy(original: str, proposed: str) -> None:
    """Keep the public interface and refuse code that reaches outside the file."""
    try:
        tree = ast.parse(proposed)
    except SyntaxError, ValueError:
        raise PatchRejected("The proposal is not valid Python.") from None
    if _interface(ast.parse(original)) != _interface(tree):
        raise PatchRejected("The proposal changes the file's public functions.")
    # A fix may keep using what the file already used, and may add nothing riskier.
    imports, names, attributes = _used(ast.parse(original))
    new_imports, new_names, new_attributes = _used(tree)
    if new_imports - imports - _ALLOWED_IMPORTS:
        raise PatchRejected("The proposal imports a module that is not allowed.")
    if (new_names - names) & _FORBIDDEN_NAMES:
        raise PatchRejected("The proposal uses a forbidden built-in.")
    if new_attributes - attributes:
        raise PatchRejected("The proposal uses a special attribute.")


def _used(tree: ast.Module) -> tuple[set[str], set[str], set[str]]:
    """Return imported top-level modules, referenced names, and special attributes."""
    modules: set[str] = set()
    names: set[str] = set()
    attributes: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            modules.add((node.module or "").split(".")[0] if node.level == 0 else ".")
        elif isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            attributes.add(node.attr)
    return modules, names, attributes


def _interface(tree: ast.Module, prefix: str = "") -> dict[str, tuple[str, ...]]:
    """Public functions, and the public methods of public classes, with their parameters."""
    found: dict[str, tuple[str, ...]] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if not node.name.startswith("_"):
                found[prefix + node.name] = tuple(item.arg for item in node.args.args)
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            found[prefix + node.name] = ()
            found |= _interface(ast.Module(node.body, []), f"{prefix}{node.name}.")
    return found
