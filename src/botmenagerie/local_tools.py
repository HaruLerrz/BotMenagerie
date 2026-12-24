"""A small allowlisted tool set. No eval, network, shell, or filesystem access."""
from __future__ import annotations

import ast
import json
import math
import operator
from datetime import datetime
from zoneinfo import ZoneInfo


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
        ast.Pow: operator.pow}


def calculate(expression: str) -> int | float:
    if not isinstance(expression, str) or not 1 <= len(expression) <= 256:
        raise ValueError("Invalid arithmetic expression")
    try:
        tree = ast.parse(expression, mode="eval")
        if sum(1 for _ in ast.walk(tree)) > 64:
            raise ValueError

        def bounded(value):
            if type(value) not in (int, float) or abs(value) > 10**100 or not math.isfinite(value):
                raise ValueError
            return value

        def visit(node):
            if isinstance(node, ast.Constant):
                return bounded(node.value)
            if isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
                value = visit(node.operand)
                return bounded(value if isinstance(node.op, ast.UAdd) else -value)
            if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
                left, right = visit(node.left), visit(node.right)
                if isinstance(node.op, ast.Pow) and abs(right) > 100:
                    raise ValueError
                return bounded(_OPS[type(node.op)](left, right))
            raise ValueError

        return visit(tree.body)
    except (SyntaxError, ArithmeticError, TypeError, ValueError, RecursionError):
        raise ValueError("Invalid or out-of-range arithmetic expression") from None


def _schema(name, description, properties=None, required=None):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties or {},
                           "required": required or [], "additionalProperties": False}}}


LOCAL_TOOLS = (
    _schema("calculator", "Evaluate a basic arithmetic expression accurately.",
            {"expression": {"type": "string"}}, ["expression"]),
    _schema("current_time", "Get the current date and time in the configured timezone."),
)
WEB_TOOL = _schema("web_search", "Search once only if explicitly requested or external evidence is needed. "
                                 "Search receives no chat history.")


def parse_args(raw: str) -> dict:
    def unique(pairs):
        result = {}
        for key, val in pairs:
            if key in result:
                raise ValueError
            result[key] = val
        return result
    try:
        if not isinstance(raw, str) or len(raw) > 4000:
            raise ValueError
        args = json.loads(raw, object_pairs_hook=unique)
        if not isinstance(args, dict):
            raise ValueError
        return args
    except (ValueError, RecursionError, TypeError):
        raise ValueError("Invalid tool arguments") from None


def run_tool(name: str, raw: str, timezone_name: str) -> str:
    args = parse_args(raw)
    if name == "calculator" and set(args) == {"expression"}:
        try:
            return json.dumps({"result": calculate(args["expression"])}, allow_nan=False)
        except ValueError:
            return '{"error":"Invalid or out-of-range arithmetic expression"}'
    if name == "current_time" and not args:
        return json.dumps({"datetime": datetime.now(ZoneInfo(timezone_name)).isoformat(),
                           "timezone": timezone_name})
    raise ValueError("Unknown tool or arguments")
