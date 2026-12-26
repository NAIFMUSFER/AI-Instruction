"""The room words a check compares, read from its own source (audit of 25 Dec 2026).

A list of the words written by hand beside the checks would agree with them only on the day it
is written. ``compared(module)`` parses the module and returns every group of words it tests a
room's role against: ``C.role(r) == 'corridor'`` gives {'corridor'}, ``role(r) in LIVING_ROLES``
the whole set, ``words & OPEN_AIR_WORDS`` that set, ``_all(building, ('courtyard', 'playground'))``
and ``roles=(...)`` theirs. One told word of a group is enough: the others are spellings of it.
"""
from __future__ import annotations

import ast
import inspect

import acs_geometry_contract as GC

READERS = {"role", "_role", "role_of", "role_words", "_role_words", "words", "_words"}
NAMES = {"role", "roles", "role_name", "words", "wc_role", "word"}
WHERE = {"_all", "_rooms_of_role", "_sales_rooms"}
# The one reading of a stair, a lift and a court, which holds its words itself.
HELD = {"stair_room": frozenset(GC.STAIR_WORDS), "lift_room": frozenset(GC.LIFT_WORDS),
        "people_lift": frozenset(GC.LIFT_WORDS), "court": frozenset(GC.COURT_ROLES)}


def _reads_a_role(node):
    if isinstance(node, ast.Call):
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        if name in READERS:
            return True
        if name in {"get", "strip", "lower", "str", "replace"}:
            parts = list(node.args) + ([node.func.value] if isinstance(node.func, ast.Attribute) else [])
            return any(isinstance(p, ast.Constant) and p.value == "role" or _reads_a_role(p) for p in parts)
        return False
    if isinstance(node, ast.BoolOp):
        return any(_reads_a_role(v) for v in node.values)
    return isinstance(node, ast.Name) and node.id in NAMES


def _words(node, module):
    """The words of an expression as the module's own names give them, or None."""
    try:
        value = eval(compile(ast.Expression(node), "<words>", "eval"), dict(vars(module)))  # noqa: S307 (this repository's source)
    except Exception:
        return None
    if isinstance(value, str):
        value = (value,)
    if isinstance(value, dict):
        value = tuple(value)
    if not isinstance(value, (set, frozenset, tuple, list)) or not value:
        return None
    return frozenset(value) if all(isinstance(w, str) and w for w in value) else None


def compared(module):
    """{(line, frozenset of words)}: each group a room's role is tested against."""
    out = set()
    for node in ast.walk(ast.parse(inspect.getsource(module))):
        tested = []
        if isinstance(node, ast.Compare):
            sides = [node.left] + list(node.comparators)
            for a, op, b in zip(sides, node.ops, sides[1:]):
                if not isinstance(op, (ast.In, ast.NotIn, ast.Eq, ast.NotEq)):
                    continue
                tested += [b] if _reads_a_role(a) else [a] if _reads_a_role(b) else []
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitAnd):
            tested += [node.right] if _reads_a_role(node.left) else [node.left] if _reads_a_role(node.right) else []
        elif isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            tested += list(node.args[1:2]) if name in WHERE else []
            tested += [k.value for k in node.keywords if k.arg in {"roles", "ground_exit_roles"}]
            if name in HELD:
                out.add((node.lineno, HELD[name]))
        for part in tested:
            words = _words(part, module)
            if words:
                out.add((node.lineno, words))
    return out


def tables(module):
    """The words of the module's own tables: its rooms (ROOM_TABLE or ROOMS) and the people it counts (LOADS)."""
    out = set()
    for name in ("ROOM_TABLE", "ROOMS", "LOADS"):
        out |= set(getattr(module, name, None) or ())
    return out
