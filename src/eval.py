"""Score an extraction CSV against the expected values.

Reports accuracy per field, per document (all fields right) and for the
review flag. Run extract.py first to produce the CSV.

Usage:
    python src/eval.py output/invoices.csv samples/expected.json
"""

import argparse
import csv
import json
import sys
from pathlib import Path

NUMERIC = {"subtotal", "vat_amount", "total"}


def same(field: str, got: str, want) -> bool:
    if want is None:
        return got == ""
    if field == "needs_review":
        return got == str(want)
    if field in NUMERIC:
        try:
            return abs(float(got) - want) <= 0.01
        except ValueError:
            return False
    return got.strip().casefold() == str(want).strip().casefold()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("results", type=Path)
    parser.add_argument("expected", type=Path)
    args = parser.parse_args()

    expected = json.loads(args.expected.read_text(encoding="utf-8"))
    with args.results.open(encoding="utf-8") as fh:
        rows = {row["file"]: row for row in csv.DictReader(fh)}

    fields = [f for f in next(iter(expected.values())) if f != "needs_review"]
    hits = {f: 0 for f in fields}
    flag_hits = docs_ok = 0
    misses = []

    for name, want in expected.items():
        row = rows.get(name)
        if row is None:
            misses.append(f"{name}: no result")
            continue
        wrong = [f for f in fields if not same(f, row[f], want[f])]
        for f in fields:
            hits[f] += f not in wrong
        docs_ok += not wrong
        flag_hits += same("needs_review", row["needs_review"], want["needs_review"])
        misses += [f"{name}: {f} = {row[f]!r}, expected {want[f]!r}" for f in wrong]

    n = len(expected)
    print(f"{'field':<16}accuracy")
    for f in fields:
        print(f"{f:<16}{hits[f]}/{n}")
    total_fields = sum(hits.values())
    print(f"\nfields        {total_fields}/{n * len(fields)} = {total_fields / (n * len(fields)):.1%}")
    print(f"documents     {docs_ok}/{n} fully correct")
    print(f"review flag   {flag_hits}/{n} correct")
    if misses:
        print("\nmisses:\n  " + "\n  ".join(misses))
    return 0


if __name__ == "__main__":
    sys.exit(main())
