"""Parser: extract function definitions, call sites and imports from Python files."""

import ast
from dataclasses import dataclass
from pathlib import Path

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist"}


@dataclass
class FunctionDef:
    qualname: str   # e.g. "billing.tax.get_rate" or "pkg.mod.MyClass.method"
    file: str       # path relative to the scanned root
    line: int


@dataclass
class CallSite:
    caller: str     # qualname of the function containing the call
    callee: str     # raw text of what was called, e.g. "get_rate" or "tax.get_rate"
    file: str
    line: int
    module: str     # module the call lives in, e.g. "orders"


@dataclass
class ImportRecord:
    module: str     # module that contains the import statement
    alias: str      # the name it creates in that module
    target: str     # the fully qualified thing it points to
    file: str
    line: int


def _dotted_name(node):
    """Turn an AST expression like a.b.c into the string 'a.b.c' (or None)."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return None


class FileAnalyzer(ast.NodeVisitor):
    """Walks one file's syntax tree and records functions, calls and imports."""

    def __init__(self, module_name, rel_path, is_package):
        self.module = module_name
        self.file = rel_path
        self.is_package = is_package   # True for __init__.py files
        self.scope = []
        self.func_stack = []
        self.functions = []
        self.calls = []
        self.imports = []

    # ---- classes
    def visit_ClassDef(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    # ---- functions and methods
    def visit_FunctionDef(self, node):
        qualname = ".".join([self.module] + self.scope + [node.name])
        self.functions.append(FunctionDef(qualname, self.file, node.lineno))

        self.scope.append(node.name)
        self.func_stack.append(qualname)
        self.generic_visit(node)
        self.func_stack.pop()
        self.scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    # ---- calls
    def visit_Call(self, node):
        callee = _dotted_name(node.func)
        if callee:
            caller = self.func_stack[-1] if self.func_stack else f"{self.module}.<module>"
            self.calls.append(
                CallSite(caller=caller, callee=callee, file=self.file,
                         line=node.lineno, module=self.module)
            )
        self.generic_visit(node)

    # ---- imports
    def _add_import(self, alias, target, line):
        self.imports.append(ImportRecord(self.module, alias, target, self.file, line))

    def visit_Import(self, node):
        for a in node.names:
            if a.asname:                       # import a.b as x  -> x = a.b
                self._add_import(a.asname, a.name, node.lineno)
            else:                              # import a.b       -> binds "a"
                top = a.name.split(".")[0]
                self._add_import(top, top, node.lineno)

    def _from_base(self, node):
        """Absolute module that a 'from X import ...' refers to."""
        if node.level == 0:
            return node.module or ""
        # relative import: from . / from .. / from .x import ...
        package = self.module if self.is_package else self.module.rpartition(".")[0]
        parts = package.split(".") if package else []
        drop = node.level - 1
        if drop > len(parts):
            return None
        if drop:
            parts = parts[:-drop]
        if node.module:
            parts += node.module.split(".")
        return ".".join(parts)

    def visit_ImportFrom(self, node):
        base = self._from_base(node)
        if base is None:
            return
        for a in node.names:
            if a.name == "*":
                continue
            alias = a.asname or a.name
            target = f"{base}.{a.name}" if base else a.name
            self._add_import(alias, target, node.lineno)


def _module_name(path, root):
    """billing/tax.py -> 'billing.tax'; pkg/__init__.py -> 'pkg'."""
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts) if parts else root.name


def scan_project(root):
    """Scan every .py file under root.

    Returns (functions, calls, imports, files_scanned).
    """
    root = Path(root).resolve()
    functions, calls, imports = [], [], []
    files_scanned = 0

    for path in sorted(root.rglob("*.py")):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue

        rel = path.relative_to(root).as_posix()
        source = path.read_text(encoding="utf-8", errors="replace")

        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError as err:
            print(f"[warn] skipping {rel}: syntax error on line {err.lineno}")
            continue

        analyzer = FileAnalyzer(_module_name(path, root), rel, path.name == "__init__.py")
        analyzer.visit(tree)
        functions.extend(analyzer.functions)
        calls.extend(analyzer.calls)
        imports.extend(analyzer.imports)
        files_scanned += 1

    return functions, calls, imports, files_scanned