"""Resolve call sites to real functions and build the call graph."""

from collections import defaultdict

from .parser import FunctionDef


class CallGraph:
    def __init__(self):
        self.nodes = {}                    # qualname -> FunctionDef
        self.callees = defaultdict(set)    # A -> {functions A calls}
        self.callers = defaultdict(set)    # B -> {functions that call B}
        self.unresolved = []               # calls we could not match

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
    """Turns raw call text like 'calculate_tax' into 'billing.tax.calculate_tax'."""

    def __init__(self, functions, imports):
        self.known = {f.qualname for f in functions}
        self.aliases = defaultdict(dict)   # module -> {alias: target}
        for imp in imports:
            self.aliases[imp.module][imp.alias] = imp.target

    def _lookup(self, name, depth=0):
        """Find a real function for a dotted name, following re-exports."""
        if name in self.known:
            return name
        if name + ".__init__" in self.known:      # calling a class -> its __init__
            return name + ".__init__"
        if depth >= 5:                            # guard against import loops
            return None
        module, _, short = name.rpartition(".")
        target = self.aliases.get(module, {}).get(short)
        if target and target != name:
            return self._lookup(target, depth + 1)
        return None

    def resolve(self, call):
        callee, module = call.callee, call.module
        head, _, rest = callee.partition(".")

        # 1. self.method() / cls.method(): look in the enclosing class(es)
        if head in ("self", "cls") and rest:
            parts = call.caller.split(".")
            module_len = len(module.split("."))
            for i in range(len(parts) - 1, module_len, -1):
                hit = self._lookup(".".join(parts[:i]) + "." + rest)
                if hit:
                    return hit
            return None

        # 2. defined (or imported by name) in the same module
        hit = self._lookup(f"{module}.{callee}")
        if hit:
            return hit

        # 3. accessed through an imported name, e.g. tax.get_rate()
        local = self.aliases.get(module, {})
        if head in local:
            full = local[head] + ("." + rest if rest else "")
            return self._lookup(full)

        return None


def build_graph(functions, calls, imports):
    graph = CallGraph()
    for f in functions:
        graph.add_node(f.qualname, f.file, f.line)

    resolver = Resolver(functions, imports)
    for c in calls:
        target = resolver.resolve(c)
        if target is None:
            graph.unresolved.append(c)
            continue
        graph.add_node(c.caller, c.file, c.line)   # adds "<module>" pseudo-nodes
        graph.add_edge(c.caller, target)
    return graph