import ast
import re
import subprocess
from collections import defaultdict
from pathlib import Path

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def git_diff(root, revs):
    cmd = ["git", "-C", str(root), "diff", "-U0", "--relative", "--no-color",
           "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/", *revs]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git diff failed")
    return result.stdout


def parse_diff(text):
    changes = {}
    current = None
    in_header = False

    for line in text.splitlines():
        if line.startswith("diff --git "):
            in_header, current = True, None
        elif in_header and line.startswith("+++ "):
            path = line[4:].split("\t")[0]
            if path == "/dev/null":
                current = None
            else:
                current = path[2:] if path.startswith("b/") else path
                changes.setdefault(current, [])
        elif line.startswith("@@"):
            in_header = False
            m = HUNK.match(line)
            if m and current is not None:
                start = int(m.group(1))
                count = int(m.group(2)) if m.group(2) is not None else 1
                if count == 0:
                    changes[current].append(max(start, 1))
                else:
                    changes[current].extend(range(start, start + count))
    return changes


def ignorable_lines(source):
    skip = set()
    for number, text in enumerate(source.splitlines(), start=1):
        stripped = text.strip()
        if not stripped or stripped.startswith("#"):
            skip.add(number)

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return skip

    holders = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    for node in ast.walk(tree):
        if not isinstance(node, holders) or not node.body:
            continue
        first = node.body[0]
        is_string = (isinstance(first, ast.Expr)
                     and isinstance(first.value, ast.Constant)
                     and isinstance(first.value.value, str))
        if is_string:
            skip.update(range(first.lineno, first.end_lineno + 1))
    return skip


def map_changes_to_functions(graph, changes, root=None):
    by_file = defaultdict(list)
    for node in graph.nodes.values():
        if node.end_line:
            by_file[node.file].append(node)

    changed = set()
    module_level = defaultdict(list)
    skipped = 0

    for file, lines in changes.items():
        if not file.endswith(".py"):
            continue

        skip = set()
        if root is not None:
            on_disk = Path(root) / file
            if on_disk.exists():
                skip = ignorable_lines(on_disk.read_text(encoding="utf-8", errors="replace"))

        funcs = by_file.get(file, [])
        for ln in sorted(set(lines)):
            if ln in skip:
                skipped += 1
                continue
            hits = [f.qualname for f in funcs if f.start_line <= ln <= f.end_line]
            if hits:
                changed.update(hits)
            else:
                module_level[file].append(ln)

    return changed, dict(module_level), skipped