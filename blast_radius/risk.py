import subprocess
from collections import deque
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Risk:
    name: str
    depth: int
    fan_in: int
    commits: int
    untested: bool
    score: float


def is_test_file(path):
    p = Path(path)
    return p.name.startswith("test_") or p.name.endswith("_test.py") or "tests" in p.parts


def tested_nodes(graph):
    starts = [name for name, node in graph.nodes.items() if is_test_file(node.file)]
    seen = set(starts)
    queue = deque(starts)
    while queue:
        node = queue.popleft()
        for callee in graph.callees.get(node, ()):
            if callee not in seen:
                seen.add(callee)
                queue.append(callee)
    return seen


def commit_count(root, file, cache):
    if file not in cache:
        result = subprocess.run(
            ["git", "-C", str(root), "log", "--format=%h", "-n", "100", "--", file],
            capture_output=True, text=True,
        )
        cache[file] = len(result.stdout.split()) if result.returncode == 0 else 0
    return cache[file]


def score_nodes(graph, dist, changed, root):
    covered = tested_nodes(graph)
    cache = {}
    rows = []
    for name, depth in dist.items():
        if name in changed:
            continue
        node = graph.nodes[name]
        fan_in = len(graph.callers.get(name, ()))
        commits = commit_count(root, node.file, cache)
        untested = name not in covered
        score = (4 / depth
                 + min(fan_in, 10) * 0.3
                 + min(commits, 20) / 20 * 2
                 + (2 if untested else 0))
        rows.append(Risk(name, depth, fan_in, commits, untested, round(score, 1)))
    rows.sort(key=lambda r: (-r.score, r.name))
    return rows


def overall_level(rows):
    if not rows:
        return "LOW"
    top = rows[0].score
    if top >= 7:
        return "HIGH"
    if top >= 5:
        return "MEDIUM"
    return "LOW"