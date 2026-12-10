"""Une varios CSV del mismo tipo (uno por set analizado) en uno solo para el panel.

    python -m mtg_analyst.combine output/trk/dashboard.csv output/xyz/dashboard.csv -o output/panel.csv
    python -m mtg_analyst.combine output/trk-precons/precon_decks.csv output/mkm-precons/precon_decks.csv -o output/precon_decks.csv

Todos los ficheros deben tener las mismas columnas. La primera columna es el set
(`set` o `set_principal`): si un set aparece en varios ficheros, se queda el último indicado.
"""
import argparse
import csv
import sys
from pathlib import Path


def combine(paths, out):
    by_set, fields = {}, None
    for path in paths:
        with Path(path).open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if fields is None:
                fields = reader.fieldnames
            elif reader.fieldnames != fields:
                raise ValueError(f"{path}: columnas distintas a las de {paths[0]}; vuelve a generarlo con la versión actual")
            rows = list(reader)
        key = fields[0]
        for code in {r[key] for r in rows}:
            by_set[code] = [r for r in rows if r[key] == code]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with Path(out).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for code in sorted(by_set):
            writer.writerows(by_set[code])
    return {code: len(rows) for code, rows in sorted(by_set.items())}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Une varios dashboard.csv en uno")
    parser.add_argument("paths", nargs="+", help="Ficheros dashboard.csv")
    parser.add_argument("-o", "--out", required=True, help="CSV combinado de salida")
    args = parser.parse_args(argv)
    try:
        counts = combine(args.paths, args.out)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(f"{args.out}: " + ", ".join(f"{code} {n} filas" for code, n in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
