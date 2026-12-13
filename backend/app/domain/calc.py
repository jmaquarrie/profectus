"""Safe arithmetic for generated content.

Numbers the learner sees are computed here, never by the LLM. The Author and
Examiner write *formulas* over named values (e.g. ``price * quantity * (1 + rate)``);
this module evaluates them with a tiny whitelist interpreter (no ``eval``).
"""

from __future__ import annotations

import ast
import math
import re
from collections.abc import Callable, Mapping

NAME_RE = re.compile(r"^[a-z_][a-z0-9_]*$")
PLACEHOLDER_RE = re.compile(r"\{([a-z_][a-z0-9_]*)\}")
MAX_ABS = 1e15
MAX_EXPONENT = 100


class CalcError(ValueError):
    pass


_BINOPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Mod: lambda a, b: a % b,
    ast.FloorDiv: lambda a, b: a // b,
}


def _round(x: float, digits: float = 0) -> float:
    return float(round(x, int(digits)))


_FUNCS: dict[str, Callable[..., float]] = {
    "abs": abs,
    "min": min,
    "max": max,
    "round": _round,
    "sqrt": math.sqrt,
    "ln": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "floor": math.floor,
    "ceil": math.ceil,
}


def _eval(node: ast.AST, names: Mapping[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body, names)
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        if isinstance(node.value, bool):
            raise CalcError("booleans are not numbers")
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in names:
            raise CalcError(f"unknown name {node.id!r}")
        return float(names[node.id])
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
        v = _eval(node.operand, names)
        return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp):
        left, right = _eval(node.left, names), _eval(node.right, names)
        if isinstance(node.op, ast.Pow):
            if abs(right) > MAX_EXPONENT:
                raise CalcError("exponent too large")
            return float(left**right)
        op = _BINOPS.get(type(node.op))
        if op is None:
            raise CalcError(f"operator {type(node.op).__name__} is not allowed")
        if isinstance(node.op, ast.Div | ast.Mod | ast.FloorDiv) and right == 0:
            raise CalcError("division by zero")
        return op(left, right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
        fn = _FUNCS.get(node.func.id)
        if fn is None:
            raise CalcError(f"function {node.func.id!r} is not allowed")
        return float(fn(*(_eval(a, names) for a in node.args)))
    raise CalcError(f"{type(node).__name__} is not allowed in a formula")


def evaluate(expr: str, names: Mapping[str, float] | None = None) -> float:
    """Evaluate an arithmetic formula; raises CalcError on anything unsafe or invalid."""
    if not expr or len(expr) > 500:
        raise CalcError("formula is empty or too long")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as e:
        raise CalcError(f"not a valid formula: {e.msg}") from None
    try:
        value = _eval(tree, names or {})
    except (OverflowError, ValueError, ZeroDivisionError, TypeError) as e:
        if isinstance(e, CalcError):
            raise
        raise CalcError(str(e)) from None
    if not math.isfinite(value) or abs(value) > MAX_ABS:
        raise CalcError("result is not a usable number")
    return value


def check_names(values: Mapping[str, float]) -> list[str]:
    return [f"bad variable name {k!r}" for k in values if not NAME_RE.match(k)]


def format_number(value: float, decimals: int | None = None) -> str:
    """British formatting: thousands separators, sensible decimals, no '-0'."""
    if decimals is None:
        decimals = 0 if float(value).is_integer() else 2
    decimals = max(0, min(int(decimals), 6))
    text = f"{value:,.{decimals}f}"
    return "0" if re.fullmatch(r"-0(\.0+)?", text) else text


def placeholders(template: str) -> set[str]:
    return set(PLACEHOLDER_RE.findall(template))


def fill(
    template: str, values: Mapping[str, float], decimals: Mapping[str, int] | None = None
) -> str:
    """Replace {name} placeholders with formatted values (unknown names raise)."""

    def sub(m: re.Match[str]) -> str:
        name = m.group(1)
        if name not in values:
            raise CalcError(f"no value for {{{name}}}")
        return format_number(values[name], (decimals or {}).get(name))

    return PLACEHOLDER_RE.sub(sub, template)
