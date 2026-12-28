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
    for node in ast.walk(tree):
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or "" if node.level == 0 else ""]
        if any(module.split(".")[0] not in _ALLOWED_IMPORTS for module in modules):
            raise PatchRejected("The proposal imports a module that is not allowed.")
        if isinstance(node, ast.Name) and node.id in _FORBIDDEN_NAMES:
            raise PatchRejected("The proposal uses a forbidden built-in.")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise PatchRejected("The proposal uses a special attribute.")


def _interface(tree: ast.Module) -> dict[str, tuple[str, ...]]:
    return {
        node.name: tuple(argument.arg for argument in node.args.args)
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and not node.name.startswith("_")
    }
