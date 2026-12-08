"""Index the functions and classes in a repository, with file and line numbers.

Python (.py and notebook code cells) is parsed with the `ast` module, so names,
signatures, docstrings and line ranges are exact. Other languages (C/C++, Java,
MATLAB, JS/TS) use simple regexes: good enough to point at a definition.
"""
import ast
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

SKIP_DIRS = {
    ".git", "node_modules", "venv", ".venv", "env", "__pycache__", "build", "dist",
    "site-packages", ".tox", ".mypy_cache", ".pytest_cache", ".idea", ".vscode", "third_party",
}
PY_EXTS = {".py", ".ipynb"}
OTHER_EXTS = {".c", ".cc", ".cpp", ".h", ".hpp", ".java", ".m", ".js", ".ts"}
MAX_FILES = 600
MAX_FILE_BYTES = 500_000
MAX_SYMBOLS = 3000
FALLBACK_SPAN = 40  # lines shown for a regex-found symbol when its end is unknown


@dataclass
class Symbol:
    id: str
    name: str
    qualname: str
    kind: str  # "function" | "method" | "class"
    file: str  # path relative to the repo root, with forward slashes
    line: int
    end_line: int
    signature: str
    doc: str

    def to_dict(self):
        return asdict(self)


def read_source_lines(path: Path):
    """Source lines of a file. For notebooks: the code cells joined in order,
    with IPython magics/shell lines blanked so `ast` can parse them."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix != ".ipynb":
        return text.splitlines()
    try:
        cells = json.loads(text).get("cells", [])
    except json.JSONDecodeError:
        return []
    lines = []
    for i, cell in enumerate(cells):
        if cell.get("cell_type") != "code":
            continue
        source = cell.get("source", "")
        source = "".join(source) if isinstance(source, list) else source
        lines.append(f"# --- notebook cell {i} ---")
        for line in source.splitlines():
            lines.append("" if line.lstrip().startswith(("%", "!")) else line)
    return lines


def _first_line(doc):
    return (doc or "").strip().splitlines()[0][:160] if (doc or "").strip() else ""


def _python_symbols(rel: str, lines):
    try:
        tree = ast.parse("\n".join(lines))
    except SyntaxError:
        return []
    found = []

    def visit(body, prefix=""):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found.append(
                    dict(
                        name=node.name,
                        qualname=prefix + node.name,
                        kind="method" if prefix else "function",
                        line=node.lineno,
                        end_line=node.end_lineno or node.lineno,
                        signature=f"{node.name}({ast.unparse(node.args)})",
                        doc=_first_line(ast.get_docstring(node)),
                    )
                )
            elif isinstance(node, ast.ClassDef):
                found.append(
                    dict(
                        name=node.name,
                        qualname=prefix + node.name,
                        kind="class",
                        line=node.lineno,
                        end_line=node.end_lineno or node.lineno,
                        signature=f"class {node.name}",
                        doc=_first_line(ast.get_docstring(node)),
                    )
                )
                visit(node.body, prefix + node.name + ".")

    visit(tree.body)
    return found


_CONTROL = {"if", "for", "while", "switch", "return", "else", "catch", "sizeof", "new", "delete"}
_PATTERNS = {
    "c": re.compile(r"^\s*(?:[\w:<>\*&,]+\s+)+\**&?([A-Za-z_]\w*(?:::\w+)?)\s*\([^;]*\)\s*(?:const\s*)?\{?\s*$"),
    "m": re.compile(r"^\s*function\s+(?:\[?[\w,\s]*\]?\s*=\s*)?([A-Za-z_]\w*)"),
    "js": re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)|^\s*(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\("),
    "class": re.compile(r"^\s*(?:export\s+|public\s+|abstract\s+|final\s+)*class\s+([A-Za-z_]\w*)"),
}
_LANG = {".c": "c", ".cc": "c", ".cpp": "c", ".h": "c", ".hpp": "c", ".java": "c", ".m": "m", ".js": "js", ".ts": "js"}
_COMMENT = re.compile(r"^\s*(?://|#|%|\*|/\*)\s?(.*)")


def _regex_symbols(suffix: str, lines):
    found = []
    pattern = _PATTERNS[_LANG[suffix]]
    for i, line in enumerate(lines, start=1):
        m = _PATTERNS["class"].match(line)
        kind = "class"
        if not m:
            m = pattern.match(line)
            kind = "function"
        if not m:
            continue
        name = next(g for g in m.groups() if g)
        if name in _CONTROL:
            continue
        prev = _COMMENT.match(lines[i - 2]) if i > 1 else None
        found.append(
            dict(name=name.split("::")[-1], qualname=name, kind=kind, line=i, end_line=0,
                 signature=line.strip()[:160], doc=prev.group(1).strip()[:160] if prev else "")
        )
    # A symbol ends where the next one starts (or after FALLBACK_SPAN lines)
    for cur, nxt in zip(found, found[1:] + [None]):
        stop = nxt["line"] - 1 if nxt else len(lines)
        cur["end_line"] = min(stop, cur["line"] + FALLBACK_SPAN)
    return found


def index_repo(root: Path):
    """Returns (symbols, files_indexed)."""
    root = Path(root)
    symbols, files = [], 0
    for path in sorted(root.rglob("*")):
        if files >= MAX_FILES or len(symbols) >= MAX_SYMBOLS:
            break
        if not path.is_file() or path.suffix not in PY_EXTS | OTHER_EXTS:
            continue
        rel_parts = path.relative_to(root).parts
        if any(part in SKIP_DIRS or part.startswith(".") for part in rel_parts[:-1]):
            continue
        if path.stat().st_size > MAX_FILE_BYTES:
            continue
        lines = read_source_lines(path)
        raw = _python_symbols(path.as_posix(), lines) if path.suffix in PY_EXTS else _regex_symbols(path.suffix, lines)
        files += 1
        rel = "/".join(rel_parts)
        for item in raw:
            symbols.append(Symbol(id=f"C{len(symbols) + 1}", file=rel, **item))
    return symbols[:MAX_SYMBOLS], files
