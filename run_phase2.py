import argparse
import sys
from collections import defaultdict

from blast_radius.blast import blast_radius, find_targets
from blast_radius.graph import build_graph
from blast_radius.parser import scan_project


def label(graph, qualname):
    n = graph.nodes[qualname]
    return f"{qualname}  ({n.file}:{n.line})"


def main():
    ap = argparse.ArgumentParser(description="Blast-radius mapper")
    ap.add_argument("path", help="folder containing Python code to scan")
    ap.add_argument("target", nargs="?", help="function name (short or fully qualified)")
    args = ap.parse_args()

    functions, calls, imports, n_files = scan_project(args.path)
    graph = build_graph(functions, calls, imports)

    resolved = len(calls) - len(graph.unresolved)
    print(f"Scanned {n_files} files, {len(functions)} functions")
    print(f"Call sites: {len(calls)} ({resolved} resolved, "
          f"{len(graph.unresolved)} unresolved/external)")
    print(f"Graph: {len(graph.nodes)} nodes, {graph.edge_count} edges\n")

    # No target given: show the most depended-on functions to help you pick one
    if not args.target:
        print("Most depended-on functions (by direct callers):")
        ranked = sorted(graph.callers.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        for name, callers in ranked[:10]:
            print(f"  {len(callers):3d}  {name}")
        print("\nRun again with a function name to see its blast radius.")
        return

    matches = find_targets(graph, args.target)
    if not matches:
        print(f"No function matching '{args.target}' found.")
        sys.exit(1)
    if len(matches) > 1:
        print(f"'{args.target}' is ambiguous. Use one of these full names:")
        for m in matches:
            print(f"  {label(graph, m)}")
        sys.exit(1)

    target = matches[0]
    dist, via = blast_radius(graph, [target])
    affected = {name: d for name, d in dist.items() if name != target}

    print(f"Changed: {label(graph, target)}")
    if not affected:
        print("Nothing in the scanned code calls this function.")
        return

    files = {graph.nodes[name].file for name in affected}
    print(f"Affected: {len(affected)} functions across {len(files)} files\n")

    by_depth = defaultdict(list)
    for name, d in affected.items():
        by_depth[d].append(name)

    for d in sorted(by_depth):
        kind = "Direct impact" if d == 1 else "Indirect impact"
        print(f"{kind} (depth {d}):")
        for name in sorted(by_depth[d]):
            print(f"  {label(graph, name)}  calls {via[name]}")


if __name__ == "__main__":
    main()