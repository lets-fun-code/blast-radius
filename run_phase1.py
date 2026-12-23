import argparse

from blast_radius.parser import scan_project


def main():
    ap = argparse.ArgumentParser(description="Phase 1: list functions and calls")
    ap.add_argument("path", help="folder containing Python code to scan")
    args = ap.parse_args()

    functions, calls, _imports, n_files = scan_project(args.path)

    print(f"Scanned {n_files} files\n")

    print(f"FUNCTIONS ({len(functions)})")
    for f in functions:
        print(f"  {f.qualname}  ({f.file}:{f.line})")

    print(f"\nCALLS ({len(calls)})")
    for c in calls:
        print(f"  {c.caller} -> {c.callee}  ({c.file}:{c.line})")


if __name__ == "__main__":
    main()