# Blast-Radius Mapper

A static-analysis tool that answers one question: **"If I change this function, what else might break?"**

Point it at a Python codebase and a function (or a `git diff`). It builds a cross-file call graph, walks it backwards from the changed code, and lists every function that depends on it, how many hops away each one is, and how risky the change looks.

![Blast radius of Blueprint.record_once in Flask](docs/record_once.png)

*Blast radius of `Blueprint.record_once` in Flask. Red is the changed function, orange is a direct caller, yellow is two hops away.*

## Why this exists

In a large legacy codebase, nobody knows what a small change will touch. Engineers grep, read code and guess, and wrong guesses become production incidents. This tool automates that impact analysis using plain algorithms, with no AI in the core.

## Quick start

```bash
git clone https://github.com/lets-fun-code/blast-radius.git
cd blast-radius
python3 -m venv .venv && source .venv/bin/activate
```

Only the Python standard library is needed. Graphviz is optional and only used for the image export (`brew install graphviz` on macOS).

**Blast radius of a function:**

```bash
python3 run_phase4.py sample_project get_rate
```

**Blast radius of your uncommitted changes:**

```bash
python3 run_phase4.py path/to/repo --diff
```

**Blast radius of the last commit, with a graph image:**

```bash
python3 run_phase4.py path/to/repo --diff --rev HEAD~1 HEAD --graph blast.png
```

**No target:** lists the most depended-on functions, which is a good way to find something interesting to try.

```bash
python3 run_phase4.py path/to/repo
```

## Example output

On the bundled sample project, changing `get_rate`:

```
Changed functions (1):
  billing.tax.get_rate  (billing/tax.py:1)

Affected: 5 functions across 3 files

Direct impact (depth 1):
  billing.tax.calculate_tax  (billing/tax.py:5)  calls billing.tax.get_rate
Indirect impact (depth 2):
  orders.process_order  (orders.py:9)  calls billing.tax.calculate_tax
  orders.send_invoice  (orders.py:4)  calls billing.tax.calculate_tax
Indirect impact (depth 3):
  main.main  (main.py:4)  calls orders.process_order
Indirect impact (depth 4):
  main.<module>  (main.py:9)  calls main.main
```

## Tested on Flask

| Metric | Result |
|---|---|
| Files scanned | 24 |
| Functions found | 389 |
| Call sites | 1,203 |
| Resolved to code inside the repo | 170 |
| Builtin / external library / unknown | 285 / 249 / 499 |
| Resolution rate for calls that could be in the repo | 25% |
| Graph size | 366 nodes, 164 edges |
| Scan time | 0.12 s |

Example: changing `Blueprint.record_once` affects **at least 16 functions** in `flask/sansio/blueprints.py`: 10 direct callers (the `before_app_request`, `after_app_request`, `app_errorhandler` family) and 6 more one hop further out.

These counts are lower bounds. See the limitations below.

## How it works

1. **Parse.** `parser.py` reads every `.py` file with Python's `ast` module and records function definitions (with start and end lines), calls, and imports. A stack tracks which function each call sits inside.
2. **Resolve.** `graph.py` matches raw call text such as `calculate_tax` to a real function such as `billing.tax.calculate_tax`, using each module's import table. It handles relative imports, re-exports through `__init__.py`, `self.method()` calls and class construction. Calls it cannot resolve are classified as builtin, external library, or unknown.
3. **Graph.** Each resolved call becomes an edge, stored in both directions so "who calls me?" is a constant-time lookup.
4. **Search.** `blast.py` runs a reverse breadth-first search from the changed functions. BFS gives the shortest distance, so "depth 1" means a direct caller. The distance map doubles as the visited set, so recursion and circular calls cannot loop.
5. **Diff input.** `diff.py` runs `git diff -U0`, reads the changed line ranges, and maps them to the functions containing them. Lines that only change comments, docstrings or blank lines are ignored.
6. **Score.** `risk.py` ranks each affected function and gives an overall HIGH, MEDIUM or LOW.
7. **Export.** `export.py` draws the result with Graphviz.

### Risk score

Each affected function gets a score from four parts:

| Part | Formula | Max |
|---|---|---|
| Closeness | `4 / depth` | 4 |
| Fan-in | `0.3 x callers`, capped at 10 callers | 3 |
| Churn | `commits / 20 x 2`, from the last 100 commits touching its file | 2 |
| Untested | `+2` if no test function reaches it in the graph | 2 |

The overall level comes from the top score: 7 or more is HIGH, 5 or more is MEDIUM, otherwise LOW. These weights are my own heuristics, not validated against real incidents.

## Project layout

```
blast_radius/
  parser.py    source code -> functions, calls, imports
  graph.py     call resolution and the two-way graph
  blast.py     reverse BFS
  diff.py      git diff -> changed functions
  risk.py      risk scoring
  export.py    Graphviz export
run_phase4.py  command-line entry point
sample_project/  small demo codebase
tests/         unit tests
```

`run_phase1.py` to `run_phase3.py` are earlier entry points kept for the project history.

## Tests

```bash
python3 -m unittest discover tests -v
```

## Limitations

This is static analysis, so it only sees what is visible in the source.

| Limitation | Why |
|---|---|
| `obj.method()` on a variable is unresolved | Needs type inference, which this tool does not have. |
| Dynamic calls are invisible | `getattr`, monkey-patching, decorators that rewrite functions, and callbacks are decided at runtime. |
| Inheritance is ignored | `self.save()` will not find a `save` defined in a parent class. |
| External libraries are not scanned | Calls into them are counted as external. |
| Imports inside functions | All imports in a file share one table. |
| Module-level changes are reported but not traced | Edits to imports or constants affect everything that imports the module, which the graph does not model. |
| Deleted or renamed functions are not detected | Only the new version of each file is parsed. |
| "Reached by a test" means graph reachability | A test calls it through the graph. It does not prove any assertion checks it. |
| Churn is per file, not per function | |
| Risk weights are heuristics | See above. |

Because of these gaps, affected counts are **lower bounds**.

## Roadmap

- [x] Phase 1: AST parser for functions and calls
- [x] Phase 2: import resolution, call graph, reverse BFS
- [x] Phase 3: `git diff` input
- [x] Phase 4: risk scoring, comment/docstring filter, call classification, Graphviz export
- [ ] Phase 5: larger real-world benchmarks, `--depth` and `--json` options
- [ ] Detect deleted and renamed functions
- [ ] Rewrite the graph engine in C++ and benchmark it
- [ ] GitHub Action that comments the blast radius on pull requests
- [ ] Optional AI layer to explain why each function is affected


