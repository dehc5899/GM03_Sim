"""Minimal C parser for reading constant configuration tables out of the firmware sources.

It understands only what the firmware's configuration files use:
  * #define NAME value            (object-like macros)
  * typedef enum { A = 1, B } T;
  * typedef struct { type a; type b[N]; } T;
  * <qualifiers> T name = { ... };  (nested brace initialisers)

Design rules:
  * The C source is the single source of truth. Struct field names/order and enum values are read
    from the headers, never typed in here.
  * Comments are blanked with spaces (newlines kept) so line numbers stay exact.
  * Every parsed scalar remembers the line it came from.
"""
from __future__ import annotations

import ast
import bisect
import operator
import re
from dataclasses import dataclass, field
from pathlib import Path

# ----------------------------------------------------------------------------- text helpers

_COMMENT_RE = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)


def strip_comments(text: str) -> str:
    """Replace comments by spaces but keep newlines, so offsets and line numbers are unchanged."""
    return _COMMENT_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


class SourceFile:
    def __init__(self, path: Path):
        self.path = path
        self.raw = path.read_text(encoding="latin-1")
        self.text = strip_comments(self.raw)
        self._nl = [m.start() for m in re.finditer("\n", self.text)]

    def line_of(self, offset: int) -> int:
        return bisect.bisect_right(self._nl, offset - 1) + 1


# ----------------------------------------------------------------------------- initialiser tree

@dataclass
class Leaf:
    expr: str
    line: int


@dataclass
class Brace:
    items: list = field(default_factory=list)  # Leaf | Brace
    line: int = 0


def parse_initialiser(text: str, start: int, line_of) -> tuple[Brace, int]:
    """Parse '{ ... }' beginning at text[start] == '{'. Returns (tree, index after closing brace)."""
    assert text[start] == "{", "initialiser must start with '{'"
    node = Brace(line=line_of(start))
    i = start + 1
    n = len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if text[i] == "}":
            return node, i + 1
        if text[i] == ",":
            i += 1
            continue
        if text[i] == "{":
            child, i = parse_initialiser(text, i, line_of)
            node.items.append(child)
            continue
        # expression up to the next top-level ',' or '}'
        j = i
        depth = 0
        while j < n:
            c = text[j]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
            elif depth == 0 and c in ",}":
                break
            j += 1
        expr = text[i:j].strip()
        if expr:
            node.items.append(Leaf(expr, line_of(i)))
        i = j
    raise ValueError("unterminated initialiser")


# ----------------------------------------------------------------------------- expressions

_TYPE_NAMES = (
    "uint8|uint16|uint32|uint64|sint8|sint16|sint32|sint64|float32|float64|boolean|"
    "unsigned|int|long|short|char|size_t|Std_ReturnType"
)
_CAST_RE = re.compile(rf"\(\s*(?:{_TYPE_NAMES})\s*\)")
_NUM_SUFFIX_RE = re.compile(r"(?<![\w.])(0[xX][0-9A-Fa-f]+|\d+\.\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|\d+(?:[eE][+-]?\d+)?)([uUlLfF]+)(?![\w])")
# lookbehind: the 'E' of a float literal such as 2.0E-6 is not an identifier
_IDENT_RE = re.compile(r"(?<![\w.])[A-Za-z_]\w*")

_BINOPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.LShift: operator.lshift, ast.RShift: operator.rshift,
    ast.BitOr: operator.or_, ast.BitAnd: operator.and_, ast.BitXor: operator.xor,
    ast.Mod: operator.mod,
}


def _eval_node(node):
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.UnaryOp):
        v = _eval_node(node.operand)
        if isinstance(node.op, ast.USub):
            return -v
        if isinstance(node.op, ast.UAdd):
            return +v
        if isinstance(node.op, ast.Invert):
            return ~v
    if isinstance(node, ast.BinOp):
        a, b = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Div):
            # C semantics: integer / integer truncates toward zero
            if isinstance(a, int) and isinstance(b, int):
                q = abs(a) // abs(b)
                return q if (a >= 0) == (b >= 0) else -q
            return a / b
        if type(node.op) in _BINOPS:
            return _BINOPS[type(node.op)](a, b)
    raise ValueError(f"unsupported expression node {ast.dump(node)}")


class CContext:
    """Collected #defines, enums and structs from a set of files."""

    def __init__(self):
        self.defines: dict[str, str] = {}
        self.enums: dict[str, dict[str, int]] = {}        # enum type -> {member: value}
        self.enum_member: dict[str, tuple[str, int]] = {}  # member -> (enum type, value)
        self.structs: dict[str, list[tuple[str, str, list[str]]]] = {}  # type -> [(type, name, dims)]
        self.unparsable: dict[str, str] = {}
        self.files: dict[Path, SourceFile] = {}

    # ---- loading -------------------------------------------------------------------------
    def load(self, path: Path) -> SourceFile:
        path = Path(path)
        if path not in self.files:
            self.files[path] = sf = SourceFile(path)
            self._scan_defines(sf)
            self._scan_enums(sf)
            self._scan_structs(sf)
        return self.files[path]

    def _scan_defines(self, sf: SourceFile) -> None:
        for m in re.finditer(r"^[ \t]*#[ \t]*define[ \t]+(\w+)(?!\()[ \t]+([^\n]+)$", sf.text, re.M):
            name, value = m.group(1), m.group(2).strip()
            self.defines.setdefault(name, value)

    def _scan_enums(self, sf: SourceFile) -> None:
        for m in re.finditer(r"typedef\s+enum\s*(?:\w+)?\s*\{([^{}]*)\}\s*(\w+)\s*;", sf.text):
            body, tname = m.group(1), m.group(2)
            members: dict[str, int] = {}
            nxt = 0
            for part in body.split(","):
                part = part.strip()
                if not part:
                    continue
                if "=" in part:
                    name, expr = (s.strip() for s in part.split("=", 1))
                    nxt = self.evaluate(expr)
                else:
                    name = part
                members[name] = nxt
                self.enum_member.setdefault(name, (tname, nxt))
                nxt += 1
            self.enums[tname] = members

    def _scan_structs(self, sf: SourceFile) -> None:
        for m in re.finditer(r"typedef\s+struct\s*(?:\w+)?\s*\{([^{}]*)\}\s*(\w+)\s*;", sf.text):
            body, tname = m.group(1), m.group(2)
            fields = []
            for stmt in body.split(";"):
                stmt = stmt.strip()
                if not stmt or "*" in stmt:  # skip empties and pointer members
                    continue
                fm = re.match(r"(?:const\s+|volatile\s+)*(\w+)\s+(\w+)((?:\s*\[[^\]]*\])*)$", stmt)
                if not fm:
                    # Unknown construct (e.g. a CP_POINTER macro). Poison the struct so that binding an
                    # initialiser to it fails loudly instead of silently mis-aligning fields.
                    self.unparsable[tname] = f"cannot parse member '{stmt}' ({sf.path.name})"
                    fields = None
                    break
                dims = re.findall(r"\[([^\]]*)\]", fm.group(3))
                fields.append((fm.group(1), fm.group(2), dims))
            if fields is not None:
                self.structs[tname] = fields

    # ---- expression evaluation -----------------------------------------------------------
    def evaluate(self, expr: str, _depth: int = 0):
        if _depth > 30:
            raise ValueError(f"macro recursion too deep: {expr}")
        e = _CAST_RE.sub(" ", expr)
        e = _NUM_SUFFIX_RE.sub(lambda m: m.group(1), e)

        def repl(m: re.Match) -> str:
            name = m.group(0)
            if name in ("TRUE",):
                return "1"
            if name in ("FALSE", "NULL_PTR"):
                return "0"
            if name in self.defines:
                return "(" + str(self.evaluate(self.defines[name], _depth + 1)) + ")"
            if name in self.enum_member:
                return str(self.enum_member[name][1])
            raise KeyError(f"unknown identifier '{name}' in expression '{expr}'")

        # do not touch hex literal bodies such as 0xFF
        parts = re.split(r"(0[xX][0-9A-Fa-f]+)", e)
        e = "".join(p if re.fullmatch(r"0[xX][0-9A-Fa-f]+", p) else _IDENT_RE.sub(repl, p) for p in parts)
        return _eval_node(ast.parse(e.strip(), mode="eval"))

    # ---- binding an initialiser tree onto a struct type -----------------------------------
    def bind(self, node, type_name: str, lines: dict, path: str = ""):
        """Turn an initialiser tree into plain python data using the struct/enum definitions."""
        if type_name in self.unparsable:
            raise ValueError(f"{path or type_name}: struct {type_name} is not parsable: {self.unparsable[type_name]}")
        if type_name in self.structs:
            if not isinstance(node, Brace):
                raise ValueError(f"{path or type_name}: expected '{{' for struct {type_name}")
            out = {}
            fields = self.structs[type_name]
            if len(node.items) > len(fields):
                raise ValueError(f"{path or type_name}: {len(node.items)} initialisers for {len(fields)} fields")
            for idx, (ftype, fname, dims) in enumerate(fields):
                p = f"{path}.{fname}" if path else fname
                if idx >= len(node.items):
                    out[fname] = None  # C zero-initialises omitted trailing members
                    continue
                out[fname] = self._bind_dims(node.items[idx], ftype, dims, lines, p)
            return out
        return self._bind_scalar(node, type_name, lines, path)

    def _bind_dims(self, node, ftype: str, dims: list[str], lines: dict, path: str):
        if not dims:
            return self.bind(node, ftype, lines, path)
        if not isinstance(node, Brace):
            raise ValueError(f"{path}: expected '{{' for array")
        declared = self.evaluate(dims[0])
        vals = [self._bind_dims(c, ftype, dims[1:], lines, f"{path}[{i}]") for i, c in enumerate(node.items)]
        if len(vals) > declared:
            raise ValueError(f"{path}: {len(vals)} initialisers for array of {declared}")
        # C zero-fills the rest of the array
        while len(vals) < declared:
            vals.append(None)
        return vals

    def _bind_scalar(self, node, type_name: str, lines: dict, path: str):
        if not isinstance(node, Leaf):
            raise ValueError(f"{path}: expected scalar, got '{{'")
        lines[path] = node.line
        value = self.evaluate(node.expr)
        if type_name in self.enums:
            for member, v in self.enums[type_name].items():
                if v == value:
                    return member
            return value
        return value


# ----------------------------------------------------------------------------- declarations

def find_initialised_objects(sf: SourceFile, type_name: str):
    """Yield (object_name, Brace tree, line of declaration) for every `... type_name obj = { ... };`."""
    pat = re.compile(rf"\b{re.escape(type_name)}\s+(\w+)(?:\s*\[[^\]]*\])*\s*=\s*(?=\{{)")
    for m in pat.finditer(sf.text):
        tree, _ = parse_initialiser(sf.text, m.end(), sf.line_of)
        yield m.group(1), tree, sf.line_of(m.start())
