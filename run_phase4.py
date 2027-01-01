import argparse
import sys
from collections import defaultdict

from blast_radius.blast import blast_radius, find_targets
from blast_radius.diff import git_diff, map_changes_to_functions, parse_diff
from blast_radius.export import MAX_NODES, export
from blast_radius.graph import build_graph
from blast_radius.parser import scan_project
from blast_radius.risk import is_test_file, overall_level, score_nodes


def plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def label(graph, qualname):
    n = graph.nodes[qualname]
    return f"{qualname}  ({n.file}:{n.line})"


def print_summary(graph, n_files, n_functions, n_calls):
    kinds = graph.unresolved_kinds
    resolved = n_calls - len(graph.unresolved)
    candidates = resolved + kinds["unknown"]
    rate = 100 * resolved / candidates if candidates else 0
    print(f"Scanned {plural(n_files, 'file')}, {plural(n_functions, 'function')}, {n_calls} call sites")
    print(f"  resolved to code in the repo: {resolved}")
    print(f"  builtin: {kinds['builtin']}  external library: {kinds['external']}  "
          f"unknown or dynamic: {kinds['unknown']}")
    print(f"  resolution rate for calls that could be in the repo: {rate:.0f}%")
    print(f"Graph: {len(graph.nodes)} nodes, {graph.edge_count} edges\n")


def most_depended(graph):
    print("Most depended-on functions (by direct callers):")
    ranked = sorted(graph.callers.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    for name, callers in ranked[:10]:
        print(f"  {len(callers):3d}  {name}")
    print("\nPass a function name, or use --diff, to see a blast radius.")


def changed_from_target(graph, target):
    matches = find_targets(graph, target)
    if not matches:
        print(f"No function matching '{target}' found.")
        sys.exit(1)
    if len(matches) > 1:
        print(f"'{target}' is ambiguous. Use one of these full names:")
        for m in matches:
            print(f"  {label(graph, m)}")
        sys.exit(1)
    return {matches[0]}


def changed_from_diff(graph, path, revs):
    try:
        text = git_diff(path, revs)
    except RuntimeError as err:
        print(f"git error: {err}")
        sys.exit(1)

    changes = {f: l for f, l in parse_diff(text).items() if f.endswith(".py")}
    print(f"Diff against: {' '.join(revs)}")
    print(f"Changed Python files: {len(changes)}")
    if not changes:
        print("No Python changes found. Edit a file, or try --rev HEAD~1 HEAD.")
        return set()

    changed, module_level, skipped = map_changes_to_functions(graph, changes, path)
    if skipped:
        print(f"Ignored {plural(skipped, 'changed line')} that were only comments, "
              f"docstrings or blank lines.")
    for file, lines in module_level.items():
        print(f"Note: {len(lines)} changed line(s) in {file} are outside any function. "
              f"Not modeled yet.")
    if not changed:
        print("No changed functions found, so the blast radius is empty.")
    print()
    return changed


def report(graph, changed, args):
    print(f"Changed functions ({len(changed)}):")
    for name in sorted(changed):
        print(f"  {label(graph, name)}")

    dist, via = blast_radius(graph, sorted(changed))
    affected = {n: d for n, d in dist.items() if n not in changed}
    if not affected:
        print("\nNothing else in the scanned code calls these functions.")
        return

    files = {graph.nodes[n].file for n in affected}
    rows = score_nodes(graph, dist, changed, args.path)
    print(f"\nAffected: {plural(len(affected), 'function')} across {plural(len(files), 'file')}")
    print(f"Overall risk: {overall_level(rows)}\n")

    by_depth = defaultdict(list)
    for name, d in affected.items():
        by_depth[d].append(name)
    for d in sorted(by_depth):
        print(f"{'Direct impact' if d == 1 else 'Indirect impact'} (depth {d}):")
        for name in sorted(by_depth[d]):
            print(f"  {label(graph, name)}  calls {via[name]}")

    print("\nTop risks:")
    for r in rows[:5]:
        status = "no test reaches it" if r.untested else "reached by a test"
        print(f"  {r.score:4.1f}  {r.name}")
        print(f"        depth {r.depth}, {plural(r.fan_in, 'caller')}, "
              f"{plural(r.commits, 'commit')} touching its file, {status}")

    tests = sorted(f for f in files if is_test_file(f))
    if tests:
        print("\nTests to run first:")
        for t in tests:
            print(f"  {t}")

    if args.graph:
        print()
        if len(dist) > MAX_NODES:
            print(f"Graph shows the {MAX_NODES} closest of {len(dist)} functions.")
        print(export(graph, dist, args.graph))


def main():
    ap = argparse.ArgumentParser(description="Blast-radius mapper")
    ap.add_argument("path", help="folder containing Python code (inside a git repo for --diff)")
    ap.add_argument("target", nargs="?", help="function name, short or fully qualified")
    ap.add_argument("--diff", action="store_true", help="use the git diff instead of a function name")
    ap.add_argument("--rev", nargs="+", default=["HEAD"],
                    help="revisions to diff, e.g. --rev HEAD~1 HEAD (default: HEAD)")
    ap.add_argument("--graph", metavar="FILE", help="write the graph to FILE (.png, .svg, .pdf or .dot)")
    args = ap.parse_args()

    functions, calls, imports, n_files = scan_project(args.path)
    graph = build_graph(functions, calls, imports)
    print_summary(graph, n_files, len(functions), len(calls))

    if args.diff:
        changed = changed_from_diff(graph, args.path, args.rev)
    elif args.target:
        changed = changed_from_target(graph, args.target)
    else:
        most_depended(graph)
        return

    if changed:
        report(graph, changed, args)


if __name__ == "__main__":
    main()