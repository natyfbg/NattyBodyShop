# utils_scoring.py
from __future__ import annotations

import operator
import re
import ast
from typing import Dict, Tuple, Optional, Any

# -----------------------------
# Parsing helpers for rules
# -----------------------------

# e.g. "10-20", " -5 - 3.5 "
_RANGE_RE = re.compile(r'^\s*(-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)\s*$')
# e.g. "<= 10", ">=5", "< 3.2", "= 8", "==9"
_COMP_RE = re.compile(r'^\s*(<=|>=|<|>|==|=)\s*(-?\d+(?:\.\d+)?)\s*$')
# plain number: "12", "-3.5"
_NUM_RE = re.compile(r'^\s*(-?\d+(?:\.\d+)?)\s*$')
# valid python identifier for formula variables
_ID_RE = re.compile(r'^[A-Za-z_]\w*$')

OP_MAP = {
    '<': operator.lt,
    '>': operator.gt,
    '<=': operator.le,
    '>=': operator.ge,
    '=': operator.eq,
    '==': operator.eq,
}


def parse_rule(rule_str: str):
    """
    Accepts:
      - range: '10-20'
      - comparisons: '<=10', '>= 5', '< 3.2', '> 1', '= 8'
      - plain number: '12'  (treated as '>= 12')
    Returns a tuple describing the rule:
      ('between', low, high)  OR  (op_symbol, value)
    """
    s = (rule_str or '').strip()

    m = __RANGE_RE.match(s)
    if m:
        low, high = float(m.group(1)), float(m.group(2))
        return ('between', low, high)

    m = _COMP_RE.match(s)
    if m:
        op_symbol, val = m.group(1), float(m.group(2))
        return (op_symbol, val)

    m = _NUM_RE.match(s)
    if m:
        return ('>=', float(m.group(1)))

    raise ValueError(f"Unrecognized rule: {rule_str!r}")


def match_bucket(answers: Dict[str, Any], rules: Dict[str, str]) -> bool:
    """
    rules is a mapping like:
      { "pushups": ">=20", "plank_seconds": "60-120" }
    """
    if not rules:
        return False

    for field, rule in rules.items():
        if field not in answers:
            return False

        try:
            val = float(answers[field])
        except (TypeError, ValueError):
            return False

        kind, *rest = parse_rule(str(rule))
        if kind == 'between':
            lo, hi = rest
            if not (lo <= val <= hi):
                return False
        else:
            # comparison operator
            op_symbol, target = kind, rest[0]
            if op_symbol not in OP_MAP:
                return False
            if not OP_MAP[op_symbol](val, target):
                return False

    return True


# -----------------------------
# Safe formula evaluator
# -----------------------------

SAFE_FUNCS = {
    'min': min,
    'max': max,
    'abs': abs,
    'round': round,
}

_ALLOWED_NODES = (
    ast.Expression,
    ast.BinOp, ast.UnaryOp,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow, ast.FloorDiv,
    ast.UAdd, ast.USub,
    ast.Name, ast.Load,
    ast.Constant,
    ast.Call,  # but only to SAFE_FUNCS
)


def _assert_safe_ast(node: ast.AST) -> None:
    for n in ast.walk(node):
        if not isinstance(n, _ALLOWED_NODES):
            raise ValueError(f"Disallowed expression element: {type(n).__name__}")
        if isinstance(n, ast.Call):
            # Only allow simple calls like max(a, b) with whitelisted names
            if not isinstance(n.func, ast.Name) or n.func.id not in SAFE_FUNCS:
                raise ValueError("Only min/max/abs/round are allowed")
            if n.keywords:
                raise ValueError("Keyword args are not allowed")
        if isinstance(n, ast.Name) and not _ID_RE.match(n.id):
            raise ValueError(f"Invalid variable name: {n.id!r}")


def _safe_eval(expr: str, variables: Dict[str, float]) -> float:
    node = ast.parse(expr, mode='eval')
    _assert_safe_ast(node)
    code = compile(node, "<formula>", "eval")
    return float(eval(code, {"__builtins__": {}, **SAFE_FUNCS}, variables))


# -----------------------------
# Main entry point
# -----------------------------

def compute_score_and_placement(template_doc: Dict[str, Any],
                                answers: Dict[str, Any]) -> Tuple[Optional[float], Optional[str]]:
    """
    template_doc structure (expected keys):
      {
        "scoring_rules": {
           "formula": "pushups*1 + squat_reps*0.8 + plank_seconds/10 + max(0, 100 - run_time_1mile)",
           "placement": {
               "advanced":    {"pushups": ">=40", "plank_seconds": "120-600"},
               "intermediate":{"pushups": ">=20", "plank_seconds": "60-119"},
               "beginner":    {"pushups": "<20",  "plank_seconds": "<60"}
           },
           "order": ["advanced","intermediate","beginner"]   # optional, defaults to this order
        }
      }

    answers: mapping from field -> value (numbers or numeric strings)
    Returns: (score, placement) where placement is one of Advanced/Intermediate/Beginner (capitalized) or None.
    """
    rules = (template_doc or {}).get('scoring_rules') or {}

    # Build safe variable set for the formula from numeric answers only
    safe_locals: Dict[str, float] = {}
    for k, v in (answers or {}).items():
        if _ID_RE.match(str(k)):
            try:
                safe_locals[k] = float(v)
            except (TypeError, ValueError):
                continue

    # Compute score
    score: Optional[float] = None
    formula = (rules.get('formula') or '').strip()
    if formula:
        try:
            score = _safe_eval(formula, safe_locals)
        except Exception:
            score = None  # fall back silently if the formula is malformed

    # Determine placement
    placement_rules = (rules.get('placement') or {})
    order = rules.get('order') or ['advanced', 'intermediate', 'beginner']
    placement: Optional[str] = None
    for bucket in order:
        bucket_rules = placement_rules.get(bucket)
        if bucket_rules and match_bucket(answers, bucket_rules):
            placement = bucket.capitalize()
            break

    return score, placement
