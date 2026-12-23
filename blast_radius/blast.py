"""Blast-radius computation: reverse breadth-first search on the call graph."""

from collections import deque


def blast_radius(graph, changed):
    """Everything that can reach `changed` by following 'called by' edges.

    Returns (dist, via):
      dist[node] = how many hops from the changed function (0 = the function itself)
      via[node]  = the next function on the path back toward the changed one
    """
    dist = {c: 0 for c in changed}
    via = {}
    queue = deque(changed)

    while queue:
        node = queue.popleft()
        for caller in sorted(graph.callers.get(node, ())):
            if caller not in dist:            # the visited check handles cycles
                dist[caller] = dist[node] + 1
                via[caller] = node
                queue.append(caller)
    return dist, via


def find_targets(graph, query):
    """Match a full qualname, or a short name like 'get_rate'."""
    if query in graph.nodes:
        return [query]
    suffix = "." + query
    return sorted(q for q in graph.nodes if q.endswith(suffix))