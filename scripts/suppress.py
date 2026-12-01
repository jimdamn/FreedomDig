"""Small-cell suppression for count tables.

suppress(table, row_totals=True, col_totals=True) where table is
{row: {col: int}}. Totals ("Total" column per row / "Total" row) are added
when requested and are treated as ordinary cells of their row/column.

Primary: every cell (totals included) with a count of 1..10 is suppressed; 0 is shown.
Complementary: any row or column (totals row/column included) holding exactly one
suppressed cell gets its smallest non-zero unsuppressed cell suppressed too
(ties: first in row/column order). Repeats until nothing changes.
Limitation: this is the standard "no lone suppressed cell" rule; it does not
solve the full linear-programming disclosure problem.

CLI: python scripts/suppress.py --csv in.csv --out out.csv [--no-row-totals] [--no-col-totals]
Input: first column = row label, header = column labels, interior counts only.
"""
import argparse
import csv
import sys

TOTAL = "Total"
LO, HI = 1, 10


def _with_totals(table, row_totals, col_totals):
    rows = list(table)
    cols = []
    for r in rows:
        for c in table[r]:
            if c not in cols:
                cols.append(c)
    full = {r: {c: int(table[r].get(c, 0)) for c in cols} for r in rows}
    if any(v < 0 for r in full for v in full[r].values()):
        raise ValueError("counts must be non-negative")
    if row_totals:
        for r in rows:
            full[r][TOTAL] = sum(full[r][c] for c in cols)
        cols.append(TOTAL)
    if col_totals:
        full[TOTAL] = {c: sum(full[r][c] for r in rows) for c in cols}
        rows.append(TOTAL)
    return full, rows, cols


def suppression_mask(table, row_totals=True, col_totals=True):
    """Return (full_table, rows, cols, set of suppressed (row, col))."""
    full, rows, cols = _with_totals(table, row_totals, col_totals)
    sup = {(r, c) for r in rows for c in cols if LO <= full[r][c] <= HI}
    lines = [[(r, c) for c in cols] for r in rows] + [[(r, c) for r in rows] for c in cols]
    changed = True
    while changed:
        changed = False
        for line in lines:
            if sum(cell in sup for cell in line) != 1:
                continue
            cands = [cell for cell in line if cell not in sup and full[cell[0]][cell[1]] > 0]
            if cands:
                sup.add(min(cands, key=lambda cell: full[cell[0]][cell[1]]))
                changed = True
    return full, rows, cols, sup


def suppress(table, row_totals=True, col_totals=True):
    """Return {row: {col: int or "*"}} including any totals."""
    full, rows, cols, sup = suppression_mask(table, row_totals, col_totals)
    return {r: {c: ("*" if (r, c) in sup else full[r][c]) for c in cols} for r in rows}


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        table = {}
        for row in reader:
            if not row:
                continue
            table[row[0]] = {c: int(v) for c, v in zip(header[1:], row[1:])}
    return header[0], table


def main(argv=None):
    ap = argparse.ArgumentParser(description="Primary + complementary suppression of count tables")
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-row-totals", action="store_true")
    ap.add_argument("--no-col-totals", action="store_true")
    a = ap.parse_args(argv)
    try:
        corner, table = read_csv(a.csv)
        out = suppress(table, not a.no_row_totals, not a.no_col_totals)
    except (ValueError, OSError, StopIteration) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    cols = list(next(iter(out.values())).keys()) if out else []
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([corner] + cols)
        for r, vals in out.items():
            w.writerow([r] + [vals[c] for c in cols])
    n = sum(v == "*" for vals in out.values() for v in vals.values())
    print(f"suppressed {n} cells -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
