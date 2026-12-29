from collections import deque


def blast_radius(graph, changed):
    dist = {c: 0 for c in changed}
    via = {}
    queue = deque(changed)

    while queue:
        node = queue.popleft()
        for caller in sorted(graph.callers.get(node, ())):
            if caller not in dist:
                dist[caller] = dist[node] + 1
                via[caller] = node
                queue.append(caller)
    return dist, via


def find_targets(graph, query):
    if query in graph.nodes:
        return [query]
    suffix = "." + query
    return sorted(q for q in graph.nodes if q.endswith(suffix))