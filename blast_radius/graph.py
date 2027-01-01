import builtins
from collections import Counter, defaultdict

from .parser import FunctionDef

BUILTIN_NAMES = set(dir(builtins))


class CallGraph:
    def __init__(self):
        self.nodes = {}
        self.callees = defaultdict(set)
        self.callers = defaultdict(set)
        self.unresolved = []
        self.unresolved_kinds = Counter()

    def add_node(self, qualname, file, line):
        if qualname not in self.nodes:
            self.nodes[qualname] = FunctionDef(qualname, file, line)

    def add_edge(self, caller, callee):
        self.callees[caller].add(callee)
        self.callers[callee].add(caller)

    @property
    def edge_count(self):
        return sum(len(v) for v in self.callees.values())


class Resolver:
    def __init__(self, functions, imports):
        self.known = {f.qualname for f in functions}
        self.tops = {q.split(".")[0] for q in self.known}
        self.aliases = defaultdict(dict)
        for imp in imports:
            self.aliases[imp.module][imp.alias] = imp.target

    def _lookup(self, name, depth=0):
        if name in self.known:
            return name
        if name + ".__init__" in self.known:
            return name + ".__init__"
        if depth >= 5:
            return None
        module, _, short = name.rpartition(".")
        target = self.aliases.get(module, {}).get(short)
        if target and target != name:
            return self._lookup(target, depth + 1)
        return None

    def resolve(self, call):
        callee, module = call.callee, call.module
        head, _, rest = callee.partition(".")

        if head in ("self", "cls") and rest:
            parts = call.caller.split(".")
            module_len = len(module.split("."))
            for i in range(len(parts) - 1, module_len, -1):
                hit = self._lookup(".".join(parts[:i]) + "." + rest)
                if hit:
                    return hit
            return None

        hit = self._lookup(f"{module}.{callee}")
        if hit:
            return hit

        local = self.aliases.get(module, {})
        if head in local:
            full = local[head] + ("." + rest if rest else "")
            return self._lookup(full)

        return None

    def classify(self, call):
        head = call.callee.split(".")[0]
        local = self.aliases.get(call.module, {})
        if head in local:
            top = local[head].split(".")[0]
            return "unknown" if top in self.tops else "external"
        if head in BUILTIN_NAMES:
            return "builtin"
        return "unknown"


def build_graph(functions, calls, imports):
    graph = CallGraph()
    for f in functions:
        graph.nodes.setdefault(f.qualname, f)

    resolver = Resolver(functions, imports)
    for c in calls:
        target = resolver.resolve(c)
        if target is None:
            graph.unresolved.append(c)
            graph.unresolved_kinds[resolver.classify(c)] += 1
            continue
        graph.add_node(c.caller, c.file, c.line)
        graph.add_edge(c.caller, target)
    return graph