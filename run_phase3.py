import argparse
import sys
from collections import defaultdict
from pathlib import Path

from blast_radius.blast import blast_radius
from blast_radius.diff import git_diff, map_changes_to_functions, parse_diff
from blast_radius.graph import build_graph
from blast_radius.parser import scan_project


def is_test_file(path):
    p = Path(path)
    return p.name.startswith("test_") or p.name.endswith("_test.py") or "tests" in p.parts


def label(graph, qualname):
    n = graph.nodes[qualname]
    return f"{qualname}  ({n.file}:{n.line})"


def main():
    ap = argparse.ArgumentParser(description="Blast radius of a git diff")
    ap.add_argument("path", help="folder (inside a git repo) containing the Python code")
    ap.add_argument("--rev", nargs="+", default=["HEAD"],
                    help="what to diff against, e.g. --rev HEAD~1 HEAD for the last commit "
                         "(default: HEAD = all uncommitted changes)")
    args = ap.parse_args()

    functions, calls, imports, n_files = scan_project(args.path)
    graph = build_graph(functions, calls, imports)

    try:
        diff_text = git_diff(args.path, args.rev)
    except RuntimeError as err:
        print(f"git error: {err}")
        sys.exit(1)

    changes = parse_diff(diff_text)
    py_changes = {f: l for f, l in changes.items() if f.endswith(".py")}

    print(f"Scanned {n_files} files, {len(functions)} functions, {graph.edge_count} edges")
    print(f"Diff against: {' '.join(args.rev)}")
    print(f"Changed Python files: {len(py_changes)}\n")

    if not py_changes:
        print("No Python changes found. Edit a file, or try --rev HEAD~1 HEAD.")
        return

    changed, module_level, _skipped = map_changes_to_functions(graph, py_changes, args.path)

    for file, lines in module_level.items():
        print(f"Note: {len(lines)} changed line(s) in {file} are outside any function "
              f"(imports, constants, top-level code). Not modeled yet.")
    if module_level:
        print()

    if not changed:
        print("No changed functions found, so the blast radius is empty.")
        return

    print(f"Changed functions ({len(changed)}):")
    for name in sorted(changed):
        print(f"  {label(graph, name)}")

    dist, via = blast_radius(graph, sorted(changed))
    affected = {n: d for n, d in dist.items() if n not in changed}

    if not affected:
        print("\nNothing else in the scanned code calls these functions.")
        return

    files = {graph.nodes[n].file for n in affected}
    print(f"\nAffected: {len(affected)} more functions across {len(files)} files\n")

    by_depth = defaultdict(list)
    for name, d in affected.items():
        by_depth[d].append(name)
    for d in sorted(by_depth):
        print(f"{'Direct impact' if d == 1 else 'Indirect impact'} (depth {d}):")
        for name in sorted(by_depth[d]):
            print(f"  {label(graph, name)}  calls {via[name]}")

    tests = sorted(f for f in files if is_test_file(f))
    if tests:
        print("\nTests to run first:")
        for t in tests:
            print(f"  {t}")


if __name__ == "__main__":
    main()