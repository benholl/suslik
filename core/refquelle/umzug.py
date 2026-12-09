"""Der Umzug der Referenz-Quelle: der heutige Bestand (Ist 1 des Bauplans) wird einmalig zu Saetzen und Katalogzeilen.

Teil des Pakets core/refquelle (Kopf dort). Bauplan analysen/bauplan_refquelle_einbau.md, Stufe E4 Punkt 2 (Bauauftrag
E4-2), Entscheide 13, 14, 15, 19, 21, I9, I11, I12, I14, I15, V1, V2, J7; offene Liste O556 b, O577 f, O578 b und c,
O586 (2) und (4). Der Eigentuemer 06.10.2026 19:32:37: „wir müssen aber es auch so bauen, das wir die alten "gesichter"
nicht löschen falls mal etwas bei der migration schief geht". Der Umzug kopiert ins Archiv und loescht nie. Gruen
schreibt die Fertig-Marke; die alten Orte bleiben am alten Ort, damit 0.1.1.010 auf demselben Datenordner wieder laeuft;
die gepruefte Kopie liegt im Archiv (Bauplan analysen/bauplan_rueckweg_010.md, R-E1 und R-E2).

DIE VIER SCHRITTE (migrate), in dieser Reihenfolge:
  (0) Bauauftrag I5: nach der Pruefung der Fertig-Marke und vor dem Lesen, liegt ein Ort des aelteren Aufbaus
      (basis.OLDER_LAYOUT, altbestand.older_layout), die Uebernahme altbestand.adopt_older_layout: nur os.rename im
      selben data_dir, nichts geloescht; ein Ziel mit Inhalt laesst die Quelle liegen, sie bleibt eine Stoerung des
      Altbestands (laut, nicht rot). Die Zahlen stehen unter basis.OLDER_ADOPTION_KEY in den Zahlen des Ergebnisses.
      Ohne alten Ort aendert sich nichts am Ablauf.
  (1) Soll festhalten: SOLL_FILE unter dem Archiv <data_dir>/state/archiv/vor_refquelle_<Datum>/ (basis.MOVE_ARCHIVE_PREFIX)
      mit den Personen, der Zahl der Matrix-Zeilen je Person, je (Person, Datei) ref_id, Pruefsumme der Datei,
      Pruefsumme des Fingerabdrucks (float32-Bytes), Status und Rolle, dem erwarteten Katalog je ref_id und den
      Konflikten; danach die Kopie aller Bestaende aus Ist 1 (COPY_STORES) nach <Archiv>/COPY_DIR, Datei fuer Datei
      gegen die Quelle geprueft. Ein zweiter Lauf findet beides (den Archivpfad nennt die Standdatei) und schreibt es
      nicht neu. Erst danach wird etwas Neues geschrieben.
  (2) Saetze schreiben ueber den zweiten Schreibweg satz.write_legacy_set (reine Dateiarbeit, keine Modellrechnung); die
      Statuszeile je ref_id ist die Marke, eine schon vorhandene wird uebersprungen (wieder aufnehmbar, mehrfach
      ausfuehrbar). Ein Satz einer inaktiven Bindung wandert danach ins Archiv der Saetze (ablage.archive, I1).
  (3) Ist gegen Soll ueber Lese-Stufe a (Matrix ohne Zustandsurteil) und b (Katalog), dazu Profilbild und Fingerabdruck
      jedes Satzes gegen ihre Pruefsumme im Soll; jede Abweichung steht in der Liste, das Ergebnis ist dann rot.
  (4) Gruen: Fertig-Marke basis.MOVE_DONE_MARK (Zeit, Zahlen, Archivpfad, verschoben und nicht_verschoben als leere
      Listen). Die alten Orte (Personenordner mit Katalog alt und Messwerten, QS-Datei, Matrizen-Datei, Sync-Merker,
      alte Lauf-Ordner unter state/lernlauf/) bleiben am alten Ort, damit 0.1.1.010 auf demselben Datenordner wieder
      laeuft; die gepruefte Kopie aus Schritt 1 liegt im Archiv (Bauplan analysen/bauplan_rueckweg_010.md, R-E1). Rot:
      keine Marke.
  Der Stand je Schritt steht in STAND_FILE, das Ergebnis in RESULT_FILE (beide unter state/, fuer /health in E4-3).
  Liegt die Fertig-Marke, liest migrate den Altbestand nicht mehr (O586 (2)) und gibt „schon umgezogen" zurueck.

DIENST-ANSCHLUSS (Bauauftrag E4-3, V2, Entscheid 6, O587 (1) und (2)):
  - migration_state liest allein Fertig-Marke, STAND_FILE und RESULT_FILE und liefert die Phase (gruen, laeuft, rot,
    ausstehend, kein_altbestand) mit Stand und gekuerzter Kurzfassung (migration_summary) fuer Log und /health; die
    Standdatei traegt die pid des Prozesses, der den Umzug rechnet, damit ein toter Lauf nicht als „laeuft" gilt.
  - legacy_matrix_rows liefert fuer den Fall V2 (altbestand.migration_pending) die Matrix des Alt-Lesers in der Form,
    die der zweite Schreibweg als Saetze schreibt (Kennung _engine an einer Stelle); lesen.read_matrix ruft sie.
  - Schritt 2 liest den Katalog einmal (_known_ids) und reicht den Index an den zweiten Schreibweg; seit E4-4c je
    ref_id auch die schon vorhandenen Zeilen, damit eine Wiederaufnahme keine Zeile doppelt schreibt (B3).
  - Seit E4-4c stehen die Stoerungen des Altbestands (Alt-Leser, dieselben Zahlen wie der Pruefmodus) in den Zahlen
    des Ergebnisses, in der Kurzfassung und im Zustand; ein gruener Umzug mit Stoerungen sagt es mit einer WARNING (B1).
  - Eine Katalogzeile ohne Satz traegt den Nachtrag basis.NO_SET_THEME; Lese-Stufe b meldet sie nicht als fehlend.
  - Bei gruen schreibt _finish die Fertig-Marke und ruft danach ablage.build_person_folders; solange der Katalog alt in
    faces/ liegt, baut es dort nichts und sagt es einmal je Prozess mit einer INFO-Zeile (Bauplan
    analysen/bauplan_rueckweg_010.md, R-E2); die Marke traegt dann personenordner gebaut falsch mit dem Grund.
  - Fix 0.1.1.013 Stufe F5: der Umzug rechnet nichts; Saetze mit Profilbild ohne Fingerabdruck bleiben nicht_ueberfuehrt,
    bis der Rechenschritt des Migrationsskripts (core/rechenschritt.py) sie nach der Fertig-Marke vervollstaendigt.
    migration_state zeigt ihn als Teil rechnung (allein aus der Standdatei basis.COMPUTE_STATE_FILE, seit F5 Punkt 6
    ohne Katalog-Auswahl); die Phase des Umzugs selbst bleibt davon unberuehrt.

ZUORDNUNG (Plan): je ref_id (Entscheid 21, aus dem Alt-Leser) ein Satz. Byte-gleiche Dateien (O577 f): die erste nach
_rank (aktive zuerst, dann die aelteste erste Zeile) bekommt den Satz und die Bindung mit ihrem alten Dateinamen (I9); die
anderen derselben Person stehen als Nachtrag NAMES_THEME am Satz, die einer anderen Person als Konflikt im Soll und im
Ergebnis (laut, nicht rot). Ein Eintrag ohne Datei und ohne Fingerabdruck bekommt keinen Satz, nur die Katalogzeilen
unter dem Schluessel catalog_key (Person und alter Dateiname). Matrizen-Zeilen ohne Eintrag werden gemeldet, nicht
aufgenommen.

KATALOGZEILEN je ref_id: bindung (Person, aktiv, alter Dateiname, Grund), urteil (Thema vom Aufrufer, die Marken des
alten QS-Befunds), nachtrag MEASURE_THEME (die Zeile der alten Messwerte), nachtrag mit dem Vorrats-Thema des Aufrufers
nur fuer herkunft vorrat (so hiess Vorrat im alten Aufbau; sync_refs.py liest den Vorrat seit E3b-3a am Nachtrag),
nachtrag NAMES_THEME, export (Merker exportiert mit ziel, person, ts; „nochmal anbieten" als derselbe Merker mit der
Marke zurueckgenommen; abwahl; ablehnung), status zuletzt (altbestand oder nicht_ueberfuehrt mit Gruenden).

NAMEN (names): die Themen gehoeren ihren Modulen (anlernen.QS_THEMA, core.vorrat.NACHTRAG_THEMA,
core.harvest_set.ART_FRIGATE_IMPORT), der Aufrufer reicht sie herein (NAME_KEYS); caller_names liest sie an einer
Stelle fuer den Unterbefehl umzug (seit Fix 0.1.1.013 Stufe F1 das Migrationsskript, das der Dienst beim Start als
eigenen Prozess vor dem Worker faehrt) und den Worker-Auftrag (Jobart umzug, Nachtrag E4-3; seit F1 ruft ihn niemand).
Die Merker-Namen des Exports (EXPORT_NAME_KEYS) liest _check_names aus sync_refs (nur die Namen; anlernen.py darf
sync_refs nicht importieren).

EHRLICHE GRENZEN:
  - Die Katalogzeilen ohne Satz (catalog_key) sind fuer Lese-Stufe b ein Eintrag ohne Ordner mit dem Nachtrag
    basis.NO_SET_THEME (E4-3); Zeilen, die ein Umzug vor E4-3 geschrieben hat, tragen ihn nicht.
  - Der Zustand erkennt einen toten Lauf an der pid; wird eine pid inzwischen von einem anderen Prozess benutzt,
    gilt der Lauf faelschlich als „laeuft", bis der naechste Lauf die Standdatei neu schreibt.
  - Der Export-Bericht (basis.LEGACY_EXPORT_REPORT) ist ein Laufprotokoll des Exports (I3): er wird kopiert, nicht
    verschoben und nicht in den Katalog uebernommen.
  - Ein liegengebliebener Hilfsordner der Kopie (.kopie-neu-*) bleibt liegen, er wird nicht geloescht.
"""
import collections
import json
import os
import shutil
import tempfile
import time

import numpy as np

from core import atomar as _atomar
from core import logbuch as _logbuch
from core.refquelle import ablage as _ablage
from core.refquelle import altbestand as _alt
from core.refquelle import basis as _b
from core.refquelle import katalog as _katalog
from core.refquelle import lesen as _lesen
from core.refquelle import satz as _satz

_log = _logbuch.logger(__name__)

STAND_FILE = os.path.join("state", "refquelle_umzug_stand.json")       # Stand je Schritt (E4-3 liest ihn fuer /health)
RESULT_FILE = os.path.join("state", "refquelle_umzug_ergebnis.json")   # Ergebnis gruen oder rot mit Liste
SOLL_FILE = "soll.json"
COPY_DIR = "kopie"
COPY_HELPER_PREFIX = ".kopie-neu-"
COPY_STORES = (_b.PERSON_DIR, _b.LEGACY_QS, _b.LEGACY_MATRICES, _b.LEGACY_DESELECTED, _b.LEGACY_REJECTED,
               _b.LEGACY_EXPORT_REPORT)                                # Ist 1; Katalog alt und Messwerte liegen in faces/
MEASURE_THEME = "altbestand_mess"           # Nachtrag mit der Zeile der alten Messwerte
NAMES_THEME = "weitere_dateinamen"          # Nachtrag mit den weiteren alten Dateinamen byte-gleicher Dateien
NAME_KEYS = ("urteil", "vorrat", "frigate_import")      # vom Aufrufer
EXPORT_NAME_KEYS = ("exportiert", "abwahl", "ablehnung", "zurueckgenommen", "wieder_anbieten")   # aus sync_refs
PROGRESS_EVERY = 50                         # Standdatei alle so viele Eintraege in Schritt 2
GREEN, RED, DONE_BEFORE, NO_LEGACY = "gruen", "rot", "schon_umgezogen", "kein_altbestand"
PENDING, RUNNING = "ausstehend", "laeuft"    # Phasen des Zustands (migration_state) neben GREEN, RED, NO_LEGACY
STATE_LIST_MAX = 10                         # so viele Abweichungen und Fehler zeigt der Zustand, die Zahl steht daneben
ROLE_SET, ROLE_CATALOG, ROLE_NAME, ROLE_CONFLICT = "satz", "nur_katalog", "weiterer_name", "konflikt"
SCHEMA = 1


# ------------------------------------------------------------------ kleine Helfer
def _read_json(path):
    """-> der Inhalt einer JSON-Datei oder None (fehlt oder unlesbar)"""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _fp_sha(vec):
    """-> sha256 der float32-Bytes eines Fingerabdrucks (little endian) oder None"""
    return None if vec is None else _b.sha256(np.asarray(vec, dtype=np.float32).astype("<f4").tobytes())


def _store_name(rel):
    """-> der Name eines alten Bestands ohne Ordner und Endung (wie altbestand.FP_FROM_CATALOG)"""
    return os.path.splitext(os.path.basename(rel))[0]


def _kennung(rel):
    """-> die Kennung einer Katalogzeile aus dem Altbestand: die Marke und der Name des alten Bestands"""
    return {_b.LEGACY_FIELD: _b.LEGACY_MARK, _b.LEGACY_ORIGIN_FIELD: _store_name(rel)}


def _text(value):
    """-> der Wert, wenn er ein nicht leerer Text ist, sonst None (Katalogzeilen nehmen nur Text)"""
    return value if isinstance(value, str) and value.strip() else None


def catalog_key(person, datei):
    """Der Schluessel der Katalogzeilen eines Eintrags ohne Datei und ohne Fingerabdruck (Entscheid 21: kein Satz, nur die
    Katalogzeile mit Person und altem Dateinamen): sha256 von „Person/alter Dateiname" in UTF-8.
    -> 64 Hex-Zeichen wie eine ref_id"""
    return _b.sha256(f"{person}/{datei}".encode("utf-8"))


def caller_names():
    """Die Themen-Namen der Aufrufer nach NAME_KEYS aus ihren Modulen, spaet importiert (eine Stelle, Nachtrag E4-3).
    -> dict urteil, vorrat, frigate_import"""
    import anlernen as _al                               # noqa: PLC0415
    from core import vorrat as _vor                      # noqa: PLC0415
    from core.harvest_set import ART_FRIGATE_IMPORT      # noqa: PLC0415
    return dict(zip(NAME_KEYS, (_al.QS_THEMA, _vor.NACHTRAG_THEMA, ART_FRIGATE_IMPORT)))   # Reihenfolge wie NAME_KEYS


def _check_names(names):
    """Die Namen des Aufrufers pruefen und die Merker-Namen des Exports dazunehmen.
    -> dict mit NAME_KEYS und EXPORT_NAME_KEYS; fehlt ein Name des Aufrufers, laut abgelehnt"""
    missing = [k for k in NAME_KEYS if not _text((names or {}).get(k) if isinstance(names, dict) else None)]
    if missing:
        _b.fail(f"reference source: migration needs the names {', '.join(missing)} from the caller — nothing done")
    # Die Merker-Namen stehen einmal im Frigate-Abgleich (Art export, E3b-3a); nur die Namen werden gelesen, kein
    # Frigate-Zugriff. anlernen.py darf sync_refs nicht importieren (Probe rq_altwege Fall a), deshalb hier spaet.
    import sync_refs as _sr                              # noqa: PLC0415
    export = dict(zip(EXPORT_NAME_KEYS, (_sr.MERKER_EXPORT, _sr.MERKER_ABWAHL, _sr.MERKER_ABLEHNUNG, _sr.ZURUECK,
                                         _sr.GRUND_WIEDER_ANBIETEN)))   # Reihenfolge wie EXPORT_NAME_KEYS
    return {**{k: names[k] for k in NAME_KEYS}, **export}


def _write_stand(p, stand, **fields):
    """Die Standdatei schreiben (Schritt, Zahlen, Archiv, Zeit). -> None"""
    stand.update(fields, zeit=time.time())
    _atomar.json_schreiben(os.path.join(p["data"], STAND_FILE), stand)


# ------------------------------------------------------------------ Plan
def _rank(entry):
    """Reihenfolge byte-gleicher Eintraege: aktive zuerst, dann die aelteste erste Zeile, dann Person und Datei."""
    t = entry["erste_zeit"]
    return (not entry["aktiv"], t is None, t or 0.0, entry["person"], entry["datei"])


def _plan(legacy):
    """Je ref_id der Eintrag, der den Satz bekommt; byte-gleiche derselben Person als weitere Namen, einer anderen Person
    als Konflikt (O577 f). -> (Plaene, Konflikte, {(Person, Datei): (ref_id, Rolle)})"""
    by_id = collections.defaultdict(list)
    for e in legacy["eintraege"]:
        by_id[e["ref_id"] or catalog_key(e["person"], e["datei"])].append(e)
    plans, conflicts, roles = [], [], {}
    for rid, group in sorted(by_id.items()):
        group = sorted(group, key=_rank)
        head = group[0]
        same = [e for e in group[1:] if e["person"] == head["person"]]
        other = [e for e in group[1:] if e["person"] != head["person"]]
        plans.append({"ref_id": rid, "eintrag": head, "weitere": [e["datei"] for e in same]})
        roles[(head["person"], head["datei"])] = (rid, ROLE_SET if head["ref_id"] else ROLE_CATALOG)
        roles.update({(e["person"], e["datei"]): (rid, ROLE_NAME) for e in same})
        roles.update({(e["person"], e["datei"]): (rid, ROLE_CONFLICT) for e in other})
        if other:
            conflicts.append({"ref_id": rid, "satz_an": [head["person"], head["datei"]],
                              "andere": [[e["person"], e["datei"]] for e in other]})
    return plans, conflicts, roles


def _export_lines(e, names):
    """Die Export-Merker eines Eintrags als Katalogzeilen (O578 b). -> [(Art, Felder)]"""
    ex, out = e["export"], []
    if isinstance(ex["exportiert"], dict):
        out.append(("export", {"merker": names["exportiert"], "werte": {
            "ziel": ex["exportiert"].get("ziel"), "person": e["person"], "ts": ex["exportiert"].get("ts")}}))
    if isinstance(ex["wieder_anbieten"], dict):
        out.append(("export", {"merker": names["exportiert"], "werte": {
            names["zurueckgenommen"]: True, "grund": names["wieder_anbieten"], "ts": ex["wieder_anbieten"].get("ts")}}))
    if isinstance(ex["abwahl"], dict):
        out.append(("export", {"merker": names["abwahl"], "werte": {"an": True, "ts": ex["abwahl"].get("ts")}}))
    if isinstance(ex["ablehnung"], dict):
        old = ex["ablehnung"]
        out.append(("export", {"merker": names["ablehnung"], "werte": {
            "fehler": old.get("fehler"), "art": old.get("art"), "ts": old.get("ts")}}))
    return out


def _lines(plan, names):
    """Die Katalogzeilen eines Plans, die Statuszeile zuletzt (Kopf dieser Datei). -> [(Art, Felder)]"""
    e = plan["eintrag"]
    lines = [("bindung", {"person": e["person"], "aktiv": e["aktiv"], "alter_dateiname": e["datei"],
                          "grund": _text(e["grund"])})]
    if e["qs"]:
        lines.append(("urteil", {"thema": names["urteil"], "werte": e["qs"], "kennung": _kennung(_b.LEGACY_QS)}))
    if isinstance(e["messwerte"]["mess"], dict):
        lines.append(("nachtrag", {"thema": MEASURE_THEME, "werte": e["messwerte"]["mess"],
                                   "kennung": _kennung(_b.LEGACY_MEASURES)}))
    if e["herkunft"][_alt.ORIGIN_KIND] == _alt.OLD_VORRAT:
        lines.append(("nachtrag", {"thema": names["vorrat"], "werte": {_alt.ORIGIN_KIND: _alt.OLD_VORRAT},
                                   "kennung": _kennung(_b.LEGACY_CATALOG)}))
    if plan["weitere"]:
        lines.append(("nachtrag", {"thema": NAMES_THEME, "werte": {"dateinamen": plan["weitere"]},
                                   "kennung": _kennung(_b.PERSON_DIR)}))
    lines += _export_lines(e, names)
    if e["daten"] is None and e["fingerabdruck"] is None:   # E4-3 (O587 (1)): Katalogzeile ohne Satz mit Absicht
        lines.append(("nachtrag", {"thema": _b.NO_SET_THEME, "werte": {"gruende": e["status_gruende"]},
                                   "kennung": _kennung(_b.LEGACY_CATALOG)}))
    lines.append(("status", {"status": e["status"], "grund": "; ".join(e["status_gruende"]) or None}))
    return lines


def _engine(e):
    """Die Rechenwerk-Kennung eines Altbestand-Eintrags: die Marke des Altbestands, Modellname, Herkunftsfeld, sonst
    unbekannt (Entscheid 14, O556 b). Eine Stelle fuer den zweiten Schreibweg und die Matrix im Fall V2 (E4-3).
    -> dict"""
    engine = dict.fromkeys(_b.ENGINE_FIELDS, _b.LEGACY_UNKNOWN)
    engine.update({"modell": e["modell"] or _b.LEGACY_UNKNOWN, _b.LEGACY_FIELD: _b.LEGACY_MARK})
    if e["fingerabdruck_quelle"]:
        engine[_b.LEGACY_ORIGIN_FIELD] = e["fingerabdruck_quelle"]
    return engine


def _source(e, names):
    """quelle.json-Teile eines Altbestand-Satzes: Kennung mit Marke und Herkunftsfeld, Herkunft, Geometrie unbekannt,
    Messwerte von damals mit Kennung (Entscheid 14, O556 b, O578 b). -> dict"""
    h = e["herkunft"]
    engine = _engine(e)
    kind = h[_alt.ORIGIN_KIND]
    origin = {"herkunftsart": names["frigate_import"] if e["frigate"] else (kind or _b.LEGACY_UNKNOWN),
              "herkunftsart_alt": kind if e["frigate"] else None, "quelle": _b.LEGACY_UNKNOWN,
              "gemessen_an": _b.LEGACY_UNKNOWN, "software_version": _b.LEGACY_UNKNOWN, "ereignis_id": h["eid"],
              "kamera": h["camera"], "lauf_id": h["lauf_id"], "anker": h["anker"], "datei_v": h["datei_v"],
              "weg": h["weg"], "frigate": e["frigate"]}
    measures = {k: {"wert": v, "kennung": _kennung(_b.LEGACY_CATALOG)} for k, v in e["messwerte"]["katalog"].items()}
    return {"rechenwerk": engine, "herkunft": {k: v for k, v in origin.items() if v is not None},
            "geometrie": {"box": _b.LEGACY_UNKNOWN, "punkte": _b.LEGACY_UNKNOWN}, "messwerte": measures}


def _parts(e):
    """Die vorhandenen Teile eines Altbestand-Satzes (Profilbild in Original-Bytes, Fingerabdruck float32). -> dict"""
    parts = {}
    if e["daten"] is not None:
        parts.update(profil=e["daten"], profil_endung=e["endung"])
    if e["fingerabdruck"] is not None:
        parts["fingerabdruck"] = np.asarray(e["fingerabdruck"], dtype=np.float32)
    if parts:
        parts["person_fehlt"] = _b.NO_CROP_REASON
    return parts


# ------------------------------------------------------------------ Schritt 1: Soll und Kopie
def _final(lines, art, key):
    """-> {Thema oder Merker: Werte der letzten Zeile} einer Art (wie katalog.merge)"""
    return {fields[key]: fields["werte"] for kind, fields in lines if kind == art}


def _expected(plan, names):
    """Was der Katalog fuer einen Plan nach dem Umzug tragen muss. -> dict"""
    e, lines = plan["eintrag"], _lines(plan, names)
    has_set = e["daten"] is not None or e["fingerabdruck"] is not None
    return {"person": e["person"], "aktiv": e["aktiv"], "alter_dateiname": e["datei"], "status": e["status"],
            "satz": has_set, "ort": (_b.PLACE_SOURCE if e["aktiv"] else _b.PLACE_ARCHIVE) if has_set else None,
            "matrix": e["status"] == "altbestand" and e["aktiv"],
            "profil_sha256": _b.sha256(e["daten"]) if e["daten"] is not None else None,
            "fingerabdruck_sha256": _fp_sha(e["fingerabdruck"]),
            "urteil": _final(lines, "urteil", "thema"), "nachtrag": _final(lines, "nachtrag", "thema"),
            "export": _final(lines, "export", "merker")}


def _soll_entries(legacy, roles):
    """Je (Person, Datei) des Altbestands ref_id, Pruefsummen, Status und Rolle. -> Liste"""
    out = []
    for e in legacy["eintraege"]:
        rid, role = roles[(e["person"], e["datei"])]
        out.append({"person": e["person"], "datei": e["datei"], "ref_id": rid, "ref_id_aus": e["ref_id_aus"] or "name",
                    "rolle": role, "aktiv": e["aktiv"], "status": e["status"], "gruende": e["status_gruende"],
                    "datei_sha256": _b.sha256(e["daten"]) if e["daten"] is not None else None,
                    "fingerabdruck_sha256": _fp_sha(e["fingerabdruck"])})
    return out


def _soll(legacy, plans, conflicts, roles, names, archive_rel):
    """Das Soll des Umzugs aus dem Alt-Leser (Schritt 1). -> dict fuer SOLL_FILE"""
    expected = {pl["ref_id"]: _expected(pl, names) for pl in plans}
    matrix = collections.Counter(x["person"] for x in expected.values() if x["matrix"])
    old_rows = collections.Counter(e["person"] for e in legacy["eintraege"] if e["fingerabdruck_matrix"] is not None)
    old_rows.update(o["person"] for o in legacy["matrix_ohne_eintrag"])
    return {"schema": SCHEMA, "zeit": time.time(), "archiv": archive_rel, "modell": legacy["matrix_modell"],
            "personen": sorted(matrix), "matrix_je_person": dict(sorted(matrix.items())),
            "matrix_alt_je_person": dict(sorted(old_rows.items())), "eintraege": _soll_entries(legacy, roles),
            "erwartet": expected, "konflikte": conflicts,
            "matrix_ohne_eintrag": [{"person": o["person"], "datei": o["datei"],
                                     "fingerabdruck_sha256": _fp_sha(o["fingerabdruck"])}
                                    for o in legacy["matrix_ohne_eintrag"]],
            "bestaende": legacy["bestaende"],
            "stoerungen": dict(collections.Counter(f"{d['bestand']}: {d['art']}" for d in legacy["stoerungen"]))}


def _tree_sums(root):
    """-> {relativer Pfad: sha256} aller Dateien unter root (eine Datei: {"": sha256})"""
    if os.path.isfile(root):
        with open(root, "rb") as f:
            return {"": _b.sha256(f.read())}
    sums = {}
    for base, _dirs, files in os.walk(root):
        for name in files:
            path = os.path.join(base, name)
            if os.path.isfile(path) and not os.path.islink(path):
                with open(path, "rb") as f:
                    sums[os.path.relpath(path, root)] = _b.sha256(f.read())
    return sums


def _copy_stores(p, folder):
    """Die Kopie aller Bestaende aus Ist 1 nach <Archiv>/COPY_DIR, ueber einen Hilfsordner, jede Datei gegen die Quelle
    geprueft. -> Zahl der kopierten Dateien; None, wenn die Kopie schon lag (nicht neu geschrieben)"""
    target = os.path.join(folder, COPY_DIR)
    if os.path.isdir(target):
        return None
    helper = tempfile.mkdtemp(prefix=COPY_HELPER_PREFIX, dir=folder)
    n = 0
    for rel in COPY_STORES:
        src, dst = os.path.join(p["data"], rel), os.path.join(helper, rel)
        if not os.path.lexists(src):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.isdir(src):
            shutil.copytree(src, dst, symlinks=True)
        else:
            shutil.copy2(src, dst)
        want, got = _tree_sums(src), _tree_sums(dst)
        if want != got:
            _b.fail(f"reference source: migration — the copy of {rel} differs from its source "
                    f"({len(want)} file(s) there, {len(got)} here); nothing new written, helper folder left in place")
        n += len(got)
    os.chmod(helper, 0o755)
    os.rename(helper, target)
    return n


def _archive_rel(p, today):
    """Der Archivordner dieses Umzugs: aus der Standdatei, wenn dort ein Soll liegt, sonst neu mit Datum (Entscheid 15).
    -> Pfad relativ zum data_dir"""
    rel = (_read_json(os.path.join(p["data"], STAND_FILE)) or {}).get("archiv")
    if isinstance(rel, str) and os.path.isfile(os.path.join(p["data"], rel, SOLL_FILE)):
        return rel
    return _b.MOVE_ARCHIVE_PREFIX + today


def _step_soll(p, legacy, plan, names, today, stand):
    """Schritt 1: Soll und Kopie ins Archiv; liegen sie schon, werden sie nicht neu geschrieben.
    -> (Archiv relativ, Soll, Soll neu geschrieben, Zahl der kopierten Dateien oder None)"""
    rel = _archive_rel(p, today)
    _write_stand(p, stand, schritt=1, archiv=rel)
    folder = os.path.join(p["data"], rel)
    os.makedirs(folder, exist_ok=True)
    soll_path = os.path.join(folder, SOLL_FILE)
    fresh = not os.path.isfile(soll_path)
    if fresh:
        _atomar.json_schreiben(soll_path, _soll(legacy, *plan, names, rel))
    copied = _copy_stores(p, folder)
    soll = _read_json(soll_path)
    if not isinstance(soll, dict) or "erwartet" not in soll:
        _b.fail(f"reference source: migration — {SOLL_FILE} in {rel} is not readable; nothing new written")
    _log.info(f"reference source: migration step 1 — target state {'written' if fresh else 'found'}, copy "
              f"{'of ' + str(copied) + ' file(s) made' if copied is not None else 'found'} in {rel}")
    return rel, soll, fresh, copied


# ------------------------------------------------------------------ Schritt 2: Saetze schreiben
def _archive_reason(e):
    """-> der Grund, mit dem ein Satz einer inaktiven Bindung ins Archiv geht"""
    return _text(e["grund"]) or _b.LEGACY_REMOVED_REASON


def _known_ids(cfg):
    """Der Index fuer Schritt 2 (O587 (2); B3 der Bilanz E4-4b): der Katalog einmal gelesen, Zeile fuer Zeile (ohne
    Zustandsurteil; eine unlesbare Zeile meldet Lese-Stufe b, hier zaehlt sie nicht). Je ref_id die Zahl der Zeilen
    je (Art, Schluessel nach katalog.KEYED oder None), damit ein halb geschriebener Eintrag nur die fehlenden bekommt.
    -> (Menge der ref_ids mit Statuszeile, {ref_id ohne Statuszeile: {(Art, Schluessel): Zahl}})"""
    seen = collections.defaultdict(collections.Counter)
    data = _katalog.read_bytes(_b.paths(cfg))
    for raw in data[:data.rfind(b"\n") + 1].splitlines():
        try:
            line = json.loads(raw)
            seen[line["ref_id"]][(line["art"], line.get(_katalog.KEYED.get(line["art"])))] += 1
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    known = {rid for rid, kinds in seen.items() if kinds[("status", None)]}
    return known, {rid: dict(kinds) for rid, kinds in seen.items() if rid not in known}


def _step_write(cfg, p, plans, names, stand, index):
    """Schritt 2: je Plan der zweite Schreibweg mit dem Index aus _known_ids (jede geschriebene ref_id wird in known
    nachgetragen; die vorhandenen Zeilen eines halb geschriebenen Eintrags reicht present herein), schon vorhandene
    uebersprungen; Saetze inaktiver Bindungen ins Archiv. Je Eintrag nur DEBUG, INFO im Takt der Standdatei und am Ende.
    -> Zahlen und Fehlerliste"""
    known, present = index
    counts = {"geschrieben": 0, "uebersprungen": 0, "nur_katalog": 0, "archiviert": 0, "fehler": []}
    _write_stand(p, stand, schritt=2, gesamt=len(plans), erledigt=0)
    for i, plan in enumerate(plans, 1):
        e, rid = plan["eintrag"], plan["ref_id"]
        try:
            res = _satz.write_legacy_set(cfg, rid, _parts(e), _source(e, names), _lines(plan, names), known=known,
                                         present=present.get(rid))
            known.add(rid)
            counts["geschrieben" if res["neu"] else "uebersprungen"] += 1
            counts["nur_katalog"] += not res["satz"]
            if res["satz"] and not e["aktiv"] and _b.set_place(p, rid)[1] == _b.PLACE_SOURCE:
                _ablage.archive(cfg, rid, _archive_reason(e))
                counts["archiviert"] += 1
        except (_b.RefquelleError, OSError) as exc:
            counts["fehler"].append({"ref_id": rid, "fehler": f"{type(exc).__name__}: {exc}"})
        if i % PROGRESS_EVERY == 0 or i == len(plans):
            _write_stand(p, stand, erledigt=i)
            if i < len(plans):
                _log.info(f"reference source: migration step 2 — {i} of {len(plans)} entries done")
    level = _log.warning if counts["fehler"] else _log.info
    level(f"reference source: migration step 2 — {counts['geschrieben']} written, {counts['uebersprungen']} already "
          f"there, {counts['nur_katalog']} catalog-only, {counts['archiviert']} moved to the set archive, "
          f"{len(counts['fehler'])} failed")
    return counts


# ------------------------------------------------------------------ Schritt 3: Ist gegen Soll
def _dev(out, kind, ref_id=None, **more):
    """Eine Abweichung festhalten (ohne Personennamen: Personen als Stelle in soll.personen). -> None"""
    out.append({"art": kind, "ref_id": ref_id, **more})


def _legacy_rows(cfg):
    """Die Zeilen der Matrix (Lese-Stufe a ohne Zustandsurteil) mit der Marke des Altbestands, je Person.
    -> ({Person: {ref_id: Pruefsumme des Fingerabdrucks}}, Lesung, Zahl der Zeilen ohne die Marke)"""
    res = _lesen._set_matrix(cfg, None, None, None, copy=False)   # aus den Saetzen, nie der Fall V2 (E4-3), nie aus der
    #                                                                Lese-Kopie (Bauplan lesen_drei_dateien E7)
    rows, others = collections.defaultdict(dict), 0
    for person, rid, vec, own in zip(res["personen"], res["ref_ids"], res["matrix"], res["kennungen"]):
        if (own or {}).get(_b.LEGACY_FIELD) != _b.LEGACY_MARK:
            others += 1
            continue
        rows[person][rid] = _fp_sha(vec)
    return rows, res, others


def _compare_matrix(cfg, soll, out):
    """Dieselben Personen, dieselbe Zahl je Person, jede erwartete Zeile mit bitgleichem Fingerabdruck.
    -> Zahl der Matrix-Zeilen ohne die Marke des Altbestands (nicht Teil des Vergleichs)"""
    rows, res, others = _legacy_rows(cfg)
    index = {name: i for i, name in enumerate(soll["personen"])}
    for name, i in index.items():
        if name not in rows:
            _dev(out, "person_fehlt", person=i)
        elif len(rows[name]) != soll["matrix_je_person"][name]:
            _dev(out, "zahl", person=i, soll=soll["matrix_je_person"][name], ist=len(rows[name]))
    for name, ids in rows.items():
        if name not in index:
            _dev(out, "person_unerwartet", ref_ids=sorted(ids))
    for rid, x in soll["erwartet"].items():
        got = rows.get(x["person"], {}).get(rid) if x["matrix"] else None
        if x["matrix"] and got is None:
            _dev(out, "zeile_fehlt", rid)
        elif x["matrix"] and got != x["fingerabdruck_sha256"]:
            _dev(out, "fingerabdruck", rid)
    for ids in rows.values():
        for rid in ids:
            if not (soll["erwartet"].get(rid) or {}).get("matrix"):
                _dev(out, "zeile_unerwartet", rid)
    for left in res["ausgelassen"]:
        _dev(out, "ausgelassen", left["ref_id"], grund=left["grund"])
    return others


def _compare_set(p, rid, x, out):
    """Profilbild und Fingerabdruck eines Satzes gegen das Soll (Lese-Stufe d und c ohne Stoerung). -> None"""
    path, _place, top = _lesen.head(p, rid, quiet=True)
    if path is None or top is None:
        _dev(out, "satz_fehlt", rid)
        return
    name = (top.get("teile") or {}).get("profil")
    if x["profil_sha256"] is not None:
        data, problem = _lesen._checked(p, rid, path, top, name, quiet=True) if name else (None, "missing")
        if problem is not None or _b.sha256(data or b"") != x["profil_sha256"]:
            _dev(out, "profilbild", rid, grund=problem or "checksum")
    if x["fingerabdruck_sha256"] is not None:
        vec, problem = _lesen._fingerprint(p, rid, path, top, quiet=True)
        if problem is not None or _fp_sha(vec) != x["fingerabdruck_sha256"]:
            _dev(out, "fingerabdruck", rid, grund=problem or "checksum")


def _compare_catalog(cfg, p, soll, out):
    """Jede erwartete Katalogzeile wieder da (Bindung, Status, Ort, Urteil, Nachtraege, Merker), jeder Satz mit seinen
    Pruefsummen. -> None"""
    entries = _lesen.catalog_entries(cfg, quiet=True)[1]
    for rid, x in sorted(soll["erwartet"].items()):
        got = entries.get(rid)
        if got is None:
            _dev(out, "katalog_fehlt", rid)
            continue
        b = got["bindung"]
        if (b.get("person"), b.get("aktiv"), b.get("alter_dateiname")) != (x["person"], x["aktiv"],
                                                                         x["alter_dateiname"]):
            _dev(out, "bindung", rid)
        if got["status"].get("status") != x["status"]:
            _dev(out, "status", rid, soll=x["status"], ist=got["status"].get("status"))
        if got.get("ort") != x["ort"]:
            _dev(out, "ort", rid, soll=x["ort"], ist=got.get("ort"))
        for art in ("urteil", "nachtrag", "export"):
            for key, werte in x[art].items():
                if (got[art].get(key) or {}).get("werte") != werte:
                    _dev(out, art, rid, thema=key)
        if x["satz"]:
            _compare_set(p, rid, x, out)


def _step_compare(cfg, p, soll):
    """Schritt 3: Ist gegen Soll. -> (Liste der Abweichungen, Zahl der Matrix-Zeilen ohne die Marke)"""
    out = []
    others = _compare_matrix(cfg, soll, out)
    _compare_catalog(cfg, p, soll, out)
    return out, others


# ------------------------------------------------------------------ der Umzug
def _person_folders(cfg):
    """Nach gruen der abgeleitete Personenordner (Entscheid 6, E4-3) ueber ablage.build_person_folders; dort sitzt die
    Sperre, solange der Katalog alt in faces/ liegt, mit ihrer INFO-Zeile (Bauplan analysen/bauplan_rueckweg_010.md,
    R-E2). Fehlertexte ohne Pfad (keine Namen).
    -> dict gebaut, Zahlen oder grund"""
    try:
        r = _ablage.build_person_folders(cfg)
    except (_b.RefquelleError, OSError) as exc:
        grund = f"{type(exc).__name__}: {getattr(exc, 'strerror', None) or 'refused'}"
        _log.error(f"reference source: migration — the derived person folder was not built ({grund})")
        return {"gebaut": False, "grund": grund}
    if r.get("abgelehnt"):
        return {"gebaut": False, "grund": r["abgelehnt"]}
    return {"gebaut": True, "geschrieben": len(r["geschrieben"]), "unveraendert": r["unveraendert"],
            "archiviert": len(r["archiviert"]), "ausgelassen": len(r["ausgelassen"])}


def _done_before(cfg, p, mark, start):
    """Die Fertig-Marke liegt: kein zweiter Umzug; nur der nach der Marke fehlende Personenordner wird nachgeholt. Es
    wird nie verschoben, auch nicht bei einer Marke mit verschoben None (ein Umzug von 0.1.1.011 bis 0.1.1.019, der
    zwischen Marke und Verschieben abbrach): der alte Bestand bleibt liegen (Bauplan analysen/bauplan_rueckweg_010.md,
    R-E1). -> Ergebnis „schon umgezogen\""""
    if mark.get("personenordner") is None:
        mark["personenordner"] = _person_folders(cfg)
        _atomar.json_schreiben(os.path.join(p["data"], _b.MOVE_DONE_MARK), mark)
    _log.info(f"reference source: migration already done ({_b.MOVE_DONE_MARK}, archive {mark.get('archiv')}) — "
              "the legacy stock is not read again")
    return {"ergebnis": DONE_BEFORE, "archiv": mark.get("archiv"), "zahlen": mark.get("zahlen") or {},
            "abweichungen": [], "konflikte": [], "fehler": [], "verschoben": [], "nicht_verschoben": [],
            "personenordner": mark["personenordner"], "dauer_s": round(time.monotonic() - start, 3)}


def _numbers(legacy, plans, conflicts, counts, soll, others):
    """Die Zahlen des Ergebnisses; stoerungen (E4-4c, B1): die Stoerungen des Alt-Lesers als Summe, je Art und je
    Bestand und Art (dieselbe Zaehlung wie der Pruefmodus-Bericht), ohne Namen; uebernahme (I5): Schritt 0 als Zahlen
    verschoben und nicht_verschoben (migrate legt sie am gelesenen Altbestand ab). -> dict"""
    dist = legacy["stoerungen"]
    return {"stoerungen": {"summe": len(dist), "je_art": dict(sorted(collections.Counter(d["art"] for d in dist).items())),
                           "je_bestand": _alt._disturbance_counts(dist)},
            _b.OLDER_ADOPTION_KEY: legacy[_b.OLDER_ADOPTION_KEY],     # I5: Schritt 0, verschoben und nicht_verschoben
            "eintraege": len(legacy["eintraege"]), "saetze": sum(x["satz"] for x in soll["erwartet"].values()),
            "nur_katalog": sum(not x["satz"] for x in soll["erwartet"].values()), "ref_ids": len(plans),
            "weitere_namen": sum(len(pl["weitere"]) for pl in plans), "konflikte": len(conflicts),
            "matrix_soll": sum(soll["matrix_je_person"].values()), "personen": len(soll["personen"]),
            "matrix_ohne_eintrag": len(legacy["matrix_ohne_eintrag"]), "matrix_zeilen_neu": others,
            **{k: v for k, v in counts.items() if k != "fehler"}, "fehler": len(counts["fehler"]),
            "status": dict(collections.Counter(x["status"] for x in soll["erwartet"].values())),
            "gruende": dict(collections.Counter(g for x in soll["eintraege"] if x["rolle"] in (ROLE_SET, ROLE_CATALOG)
                                                for g in x["gruende"]))}


def _finish(cfg, p, result, rel, stand):
    """Bei gruen Fertig-Marke (verschoben und nicht_verschoben leer, kein alter Ort wird angefasst; Bauplan
    analysen/bauplan_rueckweg_010.md, R-E1) und der abgeleitete Personenordner, dann Ergebnis- und Standdatei, Log.
    -> das Ergebnis"""
    if result["ergebnis"] == GREEN:
        mark = {"zeit": time.time(), "archiv": rel, "zahlen": result["zahlen"], "verschoben": [],
                "nicht_verschoben": [], "personenordner": None}
        _atomar.json_schreiben(os.path.join(p["data"], _b.MOVE_DONE_MARK), mark)
        result["personenordner"] = mark["personenordner"] = _person_folders(cfg)
        _atomar.json_schreiben(os.path.join(p["data"], _b.MOVE_DONE_MARK), mark)
    _atomar.json_schreiben(os.path.join(p["data"], RESULT_FILE), result)
    _write_stand(p, stand, schritt=4, ergebnis=result["ergebnis"])
    z = result["zahlen"]
    if z["status"].get("nicht_ueberfuehrt"):
        _log.warning(f"reference source: migration — {z['status']['nicht_ueberfuehrt']} legacy reference(s) not taken "
                     f"over into the matrix ({', '.join(f'{k} {v}' for k, v in sorted(z['gruende'].items()))}); they "
                     "stay as catalog lines, a set without a fingerprint cannot recognise")
    dist = z.get("stoerungen") or {}
    if result["ergebnis"] == GREEN and dist.get("summe"):     # E4-4c (B1): gruen, aber laut
        _log.warning(f"reference source: migration green with {dist['summe']} disturbance(s) of the legacy stock "
                     f"({', '.join(f'{k} {v}' for k, v in dist['je_art'].items())}) — an unreadable line and a value "
                     f"without an entry are not taken over; numbers per store without names in the legacy check "
                     f"report {_alt.CHECK_REPORT}, the unchanged files lie in {os.path.join(rel, COPY_DIR)}")
    adopted = z.get(_b.OLDER_ADOPTION_KEY) or {}
    text =(f"reference source: migration {result['ergebnis']} — {z['saetze']} set(s), {z['nur_katalog']} "
            f"catalog-only, matrix {z['matrix_soll']} row(s) of {z['personen']} person(s), {z['konflikte']} "
            f"conflict(s), {len(result['abweichungen'])} deviation(s), {result['dauer_s']} s; archive {rel}"
            + (f"; older layout adopted: {adopted['verschoben']} moved, {adopted['nicht_verschoben']} left in place"
               if any(adopted.values()) else ""))
    (_log.info if result["ergebnis"] == GREEN else _log.error)(text)
    return result


def migrate(cfg, names, today=None):
    """Der Umzug (Kopf dieser Datei): Schritt 0 (I5, der aeltere Aufbau), Soll und Kopie, Saetze, Ist gegen Soll, bei
    gruen Fertig-Marke (die alten Orte bleiben liegen, R-E1). names: die Themen-Namen aus NAME_KEYS vom Aufrufer; today: Datum des Archivordners (Text, sonst heute).
    -> dict ergebnis (gruen, rot, schon_umgezogen, kein_altbestand), zahlen, abweichungen, konflikte, fehler, archiv,
    verschoben, nicht_verschoben, dauer_s"""
    start = time.monotonic()
    names = _check_names(names)
    p = _b.paths(cfg)
    if not os.path.isdir(p["data"]):
        _b.fail(f"reference source: migration — data folder {p['data']} is missing")
    mark = _read_json(os.path.join(p["data"], _b.MOVE_DONE_MARK))
    if isinstance(mark, dict):
        return _done_before(cfg, p, mark, start)
    adoption = {"verschoben": 0, "nicht_verschoben": 0}
    if _alt.older_layout(p):              # Schritt 0 (I5): der aeltere Aufbau zuerst an die heutigen Orte, nur os.rename
        moved = _alt.adopt_older_layout(p)
        adoption = {k: len(v) for k, v in moved.items()}
        _log.info(f"reference source: migration step 0 — older layout adopted: {adoption['verschoben']} moved, "
                  f"{adoption['nicht_verschoben']} left in place")
    legacy = _alt.read_legacy(cfg)
    legacy[_b.OLDER_ADOPTION_KEY] = adoption     # fuer die Zahlen des Ergebnisses (_numbers)
    if not legacy["vorhanden"]:
        _log.warning("reference source: migration — no legacy stock found, nothing done")
        return {"ergebnis": NO_LEGACY, "zahlen": {_b.OLDER_ADOPTION_KEY: adoption} if any(adoption.values()) else {},
                "abweichungen": [], "konflikte": [], "fehler": [],
                "archiv": None, "verschoben": [], "nicht_verschoben": [],
                "dauer_s": round(time.monotonic() - start, 3)}
    stand = {"laeuft": True, "beginn": time.time(), "pid": os.getpid()}   # E4-3: der Zustand prueft die pid
    try:
        return _run(cfg, p, legacy, names, today, stand, start)
    except BaseException as exc:
        # E4-3: ein Abbruch (Ausnahme) laesst keinen Stand „laeuft" liegen; der Zustand ist dann „ausstehend", der
        # naechste Aufruf nimmt den Umzug wieder auf (Schritt 1 und 2 sind wieder aufnehmbar).
        _write_stand(p, stand, laeuft=False, abgebrochen=type(exc).__name__)
        raise


def _run(cfg, p, legacy, names, today, stand, start):
    """Die vier Schritte des Umzugs mit dem gelesenen Altbestand (aus migrate). -> das Ergebnis"""
    plan = _plan(legacy)
    rel, soll, fresh, copied = _step_soll(p, legacy, plan, names, today or time.strftime("%Y%m%d"), stand)
    counts = _step_write(cfg, p, plan[0], names, stand, _known_ids(cfg))
    _write_stand(p, stand, schritt=3)
    deviations, others = _step_compare(cfg, p, soll)
    if plan[1] or legacy["matrix_ohne_eintrag"]:
        _log.warning(f"reference source: migration — {len(plan[1])} byte-equal file group(s) across persons (set to "
                     f"the first, the others listed as conflicts) and {len(legacy['matrix_ohne_eintrag'])} matrix "
                     "row(s) without an entry (not taken over); both are in the target state")
    result = {"ergebnis": GREEN if not deviations and not counts["fehler"] else RED, "archiv": rel,
              "soll_neu": fresh, "kopie_dateien": copied,
              "zahlen": _numbers(legacy, plan[0], plan[1], counts, soll, others), "abweichungen": deviations,
              "konflikte": [{"ref_id": c["ref_id"], "andere": len(c["andere"])} for c in soll["konflikte"]],
              "fehler": counts["fehler"], "verschoben": [], "nicht_verschoben": [],
              "dauer_s": round(time.monotonic() - start, 3)}
    stand["laeuft"] = False
    return _finish(cfg, p, result, rel, stand)


# ------------------------------------------------------------------ Zustand, Kurzfassung, Matrix im Fall V2 (E4-3)
def _alive(pid):
    """Lebt der Prozess, der den Stand schreibt (gleicher Prozessraum: Dienst, Worker, Unterbefehl im Container)?
    -> True, False oder None (keine pid im Stand)"""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _brief(items):
    """-> {"n": Zahl, "erste": die ersten STATE_LIST_MAX Eintraege}"""
    items = list(items or [])
    return {"n": len(items), "erste": items[:STATE_LIST_MAX]}


def migration_summary(result):
    """Ein Ergebnis von migrate gekuerzt (fuer /health und die Job-Antwort), ohne Personennamen.
    -> dict ergebnis, zahlen, stoerungen (E4-4c: Summe, je Art, je Bestand des Altbestands oder None, wenn das
    Ergebnis sie nicht traegt), uebernahme (I5: Schritt 0 als Zahlen verschoben und nicht_verschoben, sonst None),
    abweichungen und fehler und nicht_verschoben je {n, erste}, konflikte und verschoben als Zahl, archiv,
    personenordner, dauer_s"""
    r = result if isinstance(result, dict) else {}
    return {"ergebnis": r.get("ergebnis"), "zahlen": r.get("zahlen") or {},
            "stoerungen": (r.get("zahlen") or {}).get("stoerungen"),
            _b.OLDER_ADOPTION_KEY: (r.get("zahlen") or {}).get(_b.OLDER_ADOPTION_KEY),
            "abweichungen": _brief(r.get("abweichungen")),
            "fehler": _brief(r.get("fehler")), "konflikte": len(r.get("konflikte") or []),
            "verschoben": len(r.get("verschoben") or []), "nicht_verschoben": _brief(r.get("nicht_verschoben")),
            "archiv": r.get("archiv"), "personenordner": r.get("personenordner"), "dauer_s": r.get("dauer_s")}


def migration_state(cfg):
    """Der Zustand des Umzugs allein aus den Dateien unter state/ (Fertig-Marke, STAND_FILE, RESULT_FILE), fuer Log,
    /health und die Ampel: gruen (Marke liegt), laeuft (Stand laeuft, sein Prozess lebt), rot (letztes Ergebnis rot),
    ausstehend (der Bestand ist noch alt nach altbestand.still_legacy, auch nach einem Abbruch; Fix 0.1.1.013 F1, X6),
    kein_altbestand.
    -> dict phase, schritt, stand (gesamt, erledigt, beginn), abgebrochen, ergebnis (Kurzfassung oder None),
    stoerungen (E4-4c: die Stoerungen des Altbestands aus dem Ergebnis, sonst aus der Fertig-Marke, sonst None),
    archiv, zeit, rechnung (Fix 0.1.1.013 F5: der Rechenschritt fuer fehlende Zahlen allein aus basis.COMPUTE_STATE_FILE,
    keine Katalog-Auswahl je Abfrage (Stufe F5 Punkt 6, N6; die Auswahl rechnen der Boot und der Rechenschritt): phase
    laeuft (Stand laeuft, sein Prozess lebt), rot (der letzte Lauf endete an der Engine), fertig (der letzte Lauf kam
    durch), offen (der Stand laeuft ohne lebenden Prozess: abgebrochen), keine (keine Standdatei oder nichts zu rechnen);
    dazu offen (die Zahl der offenen Saetze aus der Standdatei, ohne Datei 0), zahlen, abgebrochen, zeit)"""
    p = _b.paths(cfg)
    mark = _read_json(os.path.join(p["data"], _b.MOVE_DONE_MARK))
    stand = _read_json(os.path.join(p["data"], STAND_FILE))
    stand = stand if isinstance(stand, dict) else {}
    result = _read_json(os.path.join(p["data"], RESULT_FILE))
    comp = _read_json(os.path.join(p["data"], _b.COMPUTE_STATE_FILE))
    comp = comp if isinstance(comp, dict) else {}
    c_running = comp.get("phase") == _b.COMPUTE_RUNNING and _alive(comp.get("pid")) is not False
    c_broken = comp.get("phase") == _b.COMPUTE_RUNNING and not c_running
    c_ended = comp.get("phase") in (_b.COMPUTE_RED, _b.COMPUTE_DONE)
    c_phase = (_b.COMPUTE_RUNNING if c_running else comp["phase"] if c_ended
               else _b.COMPUTE_OPEN if c_broken else _b.COMPUTE_NONE)
    left = comp.get("offen")
    compute = {"phase": c_phase, "offen": left if isinstance(left, int) and not isinstance(left, bool) else 0,
               "abgebrochen": c_broken,
               "zahlen": {k: comp.get(k) for k in ("gesamt", "erledigt", "gerechnet", "ohne_gesicht", "fehler")},
               "zeit": comp.get("zeit")}
    running = stand.get("laeuft") is True and _alive(stand.get("pid")) is not False
    if isinstance(mark, dict):
        phase = GREEN
    elif running:
        phase = RUNNING
    elif isinstance(result, dict) and result.get("ergebnis") == RED:
        phase = RED
    else:
        phase = PENDING if _alt.still_legacy(p) else NO_LEGACY
    return {"phase": phase, "schritt": stand.get("schritt"),
            "stand": {k: stand.get(k) for k in ("gesamt", "erledigt", "beginn")},
            "abgebrochen": (stand.get("laeuft") is True and not running) or stand.get("abgebrochen"),
            "ergebnis": migration_summary(result) if isinstance(result, dict) else None,
            "stoerungen": migration_summary(result if isinstance(result, dict) else mark)["stoerungen"],
            "archiv":(mark or {}).get("archiv") if isinstance(mark, dict) else stand.get("archiv"),
            "zeit": stand.get("zeit") or ((mark or {}).get("zeit") if isinstance(mark, dict) else None),
            "rechnung": compute}


def legacy_matrix_rows(cfg):
    """Die Matrix des Alt-Lesers fuer den Fall V2 (Bauauftrag E4-3): je ref_id der Eintrag nach dem Plan des Umzugs
    (_plan, byte-gleiche Dateien wie dort), nur Status altbestand mit aktiver Bindung, mit der Kennung, die der zweite
    Schreibweg schreibt (_engine). Liest nur, schreibt nichts.
    -> Liste (Person, ref_id, float32-Vektor, Kennung)"""
    rows = []
    for plan in _plan(_alt.read_legacy(cfg))[0]:
        e = plan["eintrag"]
        if e["status"] == "altbestand" and e["aktiv"]:
            rows.append((e["person"], plan["ref_id"], np.asarray(e["fingerabdruck"], dtype=np.float32), _engine(e)))
    return rows
