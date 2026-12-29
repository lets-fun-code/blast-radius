import ast
from dataclasses import dataclass
from pathlib import Path

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist"}


@dataclass
class FunctionDef:
    qualname: str
    file: str
    line: int
    start_line: int = 0
    end_line: int = 0


@dataclass
class CallSite:
    caller: str
    callee: str
    file: str
    line: int
    module: str


@dataclass
class ImportRecord:
    module: str
    alias: str
    target: str
    file: str
    line: int


def _dotted_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return None


class FileAnalyzer(ast.NodeVisitor):
    def __init__(self, module_name, rel_path, is_package):
        self.module = module_name
        self.file = rel_path
        self.is_package = is_package
        self.scope = []
        self.func_stack = []
        self.functions = []
        self.calls = []
        self.imports = []

    def visit_ClassDef(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_FunctionDef(self, node):
        qualname = ".".join([self.module] + self.scope + [node.name])
        start = min([node.lineno] + [d.lineno for d in node.decorator_list])
        self.functions.append(
            FunctionDef(qualname, self.file, node.lineno, start, node.end_lineno)
        )

        self.scope.append(node.name)
        self.func_stack.append(qualname)
        self.generic_visit(node)
        self.func_stack.pop()
        self.scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node):
        callee = _dotted_name(node.func)
        if callee:
            caller = self.func_stack[-1] if self.func_stack else f"{self.module}.<module>"
            self.calls.append(
                CallSite(caller=caller, callee=callee, file=self.file,
                         line=node.lineno, module=self.module)
            )
        self.generic_visit(node)

    def _add_import(self, alias, target, line):
        self.imports.append(ImportRecord(self.module, alias, target, self.file, line))

    def visit_Import(self, node):
        for a in node.names:
            if a.asname:
                self._add_import(a.asname, a.name, node.lineno)
            else:
                top = a.name.split(".")[0]
                self._add_import(top, top, node.lineno)

    def _from_base(self, node):
        if node.level == 0:
            return node.module or ""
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
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts) if parts else root.name


def scan_project(root):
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