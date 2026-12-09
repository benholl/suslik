"""Kommandozeilen-Einstieg der Referenz-Quelle fuer die Shell-Werkzeuge (eine Stelle).

HERKUNFT: Bauplan analysen/bauplan_refquelle_einbau.md, Stufe E3 Punkt 3, Entscheid I7; Bauauftrag E3c-3. Der
Quelltext-Export, das Datenschutz-Gate der Stufe 3 und das Image-Audit sind Shell-Werkzeuge; sie lesen die
Personennamen hier, die Leitlinien-Pruefung ruft dieselbe Funktion (gate_names) direkt.

AUFRUF (aus der Projektwurzel):  python3 -m core.refquelle --personen <data_dir>
  Standardausgabe: je Name eine Zeile (Datenkanal, keine Log-Zeilen). Meldungen des Moduls gehen ueber
  core/logbuch auf die Fehlerausgabe. Rueckgabe 0; ein fehlender oder unlesbarer Datenordner ist Rueckgabe 2 mit
  Grund. Kein weiterer Befehl.

EHRLICHE GRENZE: ein leerer Datenordner (kein Katalog, kein Altbestand) ist Rueckgabe 0 ohne Zeile; ob das reicht,
entscheidet der Aufrufer.
"""
import argparse
import os
import sys

from core import logbuch as _logbuch
from core.refquelle import basis as _b
from core.refquelle import lesen as _lesen

_log = _logbuch.logger(__name__)
PROCESS = "refquelle"                # Prozessfeld im Kopf der Log-Zeilen dieses Einstiegs


def main(argv):
    """Die Personennamen der Namens-Gates eines Datenordners auf die Standardausgabe schreiben.
    -> 0 (Namen geschrieben, auch keiner) oder 2 (Datenordner fehlt oder ist unlesbar)."""
    parser = argparse.ArgumentParser(prog="python3 -m core.refquelle",
                                     description="reference source: person names for the name gates")
    parser.add_argument("--personen", required=True, metavar="DATA_DIR",
                        help="data folder; prints one person name per line")
    args = parser.parse_args(argv)
    _logbuch.einrichten(PROCESS, 2)
    data = args.personen
    if not (os.path.isdir(data) and os.access(data, os.R_OK | os.X_OK)):
        _log.error(f"reference source: data folder {data} is missing or not readable — no names")
        return 2
    try:
        names = _lesen.gate_names({"data_dir": data})
    except (OSError, _b.RefquelleError) as e:
        _log.error(f"reference source: names of {data} not readable — {type(e).__name__}: {e}")
        return 2
    sys.stdout.write("".join(f"{name}\n" for name in names))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
