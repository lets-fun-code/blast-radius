import shutil
import subprocess
from pathlib import Path

MAX_NODES = 60
COLORS = {0: "#ff7b7b", 1: "#ffb366", 2: "#ffe066"}
DEFAULT_COLOR = "#f2f2f2"


def short_name(qualname):
    return ".".join(qualname.split(".")[-2:])


def quote(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def to_dot(graph, dist, limit=MAX_NODES):
    keep = sorted(dist, key=lambda n: (dist[n], n))[:limit]
    keep_set = set(keep)

    lines = [
        "digraph blast {",
        "  rankdir=LR;",
        "  graph [dpi=200, pad=0.3];",
        '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];',
        '  edge [color="#666666"];',
    ]
    for name in keep:
        color = COLORS.get(dist[name], DEFAULT_COLOR)
        lines.append(f"  {quote(name)} [label={quote(short_name(name))}, fillcolor={quote(color)}];")
    for caller in keep:
        for callee in sorted(graph.callees.get(caller, ())):
            if callee in keep_set:
                lines.append(f"  {quote(caller)} -> {quote(callee)};")
    lines.append("}")
    return "\n".join(lines) + "\n"


def export(graph, dist, path, limit=MAX_NODES):
    dot = to_dot(graph, dist, limit)
    ext = Path(path).suffix.lower().lstrip(".")

    if ext == "dot":
        Path(path).write_text(dot)
        return f"Wrote {path}"
    if ext not in ("png", "svg", "pdf"):
        return "Use a .dot, .png, .svg or .pdf file name for --graph."
    if shutil.which("dot") is None:
        fallback = str(Path(path).with_suffix(".dot"))
        Path(fallback).write_text(dot)
        return f"Graphviz is not installed (brew install graphviz). Saved {fallback} instead."

    result = subprocess.run(["dot", f"-T{ext}", "-o", path], input=dot,
                            text=True, capture_output=True)
    if result.returncode != 0:
        return f"dot failed: {result.stderr.strip()}"
    return f"Wrote {path}"