"""Der Alt-Leser der Referenz-Quelle (liest den heutigen Bestand, schreibt nichts) und der Pruefmodus.

Teil des Pakets core/refquelle (Kopf dort). Bauplan analysen/bauplan_refquelle_einbau.md, Stufe E4 Punkt 1
(Bauauftrag E4-1), Entscheide 13, 14, 21, I9, I11, I12, I14, I15, V1; die Felder der Bestaende stehen in
analysen/refquelle_inventur.md Tabelle 2 (Abschnitte 2.1 bis 2.6). Nach Entscheid 13 kennt nur dieser Teil den alten
Aufbau; ihn benutzen der Umzug (E4-2), der Fall V2 (E4-3), der Pruefmodus und bis E4-3 der Zwischenweg der
Namens-Gates (lesen.gate_names).

GELESEN WIRD (die Namen stehen einmal in basis.py, Pfade relativ zum data_dir):
  faces/<Person>/<Datei>          Bilddateien (2.1)
  basis.LEGACY_CATALOG            Katalog alt, anhaengend (2.2)
  basis.LEGACY_MEASURES           Messwerte bilder[Person][Datei] (2.3)
  basis.LEGACY_QS                 QS-Befund: Karten je Person und Datei, Listen (2.4)
  basis.LEGACY_MATRICES           Matrizen-Datei: ein Array je Person, Block §meta (aelter: meta) mit §modell, §rows (2.5)
  basis.LEGACY_DESELECTED, basis.LEGACY_REJECTED, basis.LEGACY_EXPORT_REPORT   Export-Merker (2.6)

LESEREGELN:
  I15  Personenordner ist nur ein Unterordner von faces/ ohne fuehrenden Punkt und ausserhalb von
       core/umbenennen.RESERVIERT; Referenzdatei nur eine Datei mit Endung aus core.registry.BILD_ENDUNGEN. Ein
       Zwischenordner .rename-* wird als Stoerung gemeldet und nicht uebernommen.
  I11  Alle Zeilen des Katalogs alt je (Person, Datei) werden zusammengefuehrt, entlang der Umbenenn-Kette: eine Zeile
       mit umbenannt_von <alt> unter dem neuen Namen fuehrt die Zeilen von (<alt>, Datei) fort; die Schliesszeile des
       alten Namens (Feld nach) gehoert zur Kette, nicht zum Eintrag. Herkunft und Messwerte von damals je Feld aus der
       ersten Zeile, die sie traegt; der Fingerabdruck aus der letzten Zeile mit emb (Modellname emb_modell); aktiv
       und Grund aus der letzten Zeile, ohne Feld aktiv gilt aktiv. Die Export-Zeile (herkunft export, Inventur N4)
       und die Zeile „nochmal anbieten" (grund offer-again) ueberdecken nichts: sie sind Export-Merker. erste_zeit ist
       ts der ersten Zeile (fuer den Umzug: bei byte-gleichen Dateien bekommt die aelteste den Satz, E4-2).
  I14  Ohne Fingerabdruck im Katalog alt gilt die Zeile der Matrizen-Datei nach §rows, Modellname aus §modell,
       Quelle FP_FROM_MATRICES (bitgleich float32).
  I12  Ein Eintrag ohne Bilddatei traegt keine Bytes und den Grund basis.FILE_MISSING_REASON; ein Fingerabdruck
       bleibt.
  21   ref_id = sha256 der Dateibytes; ohne Datei sha256 der Bytes des Fingerabdrucks (512 float32, little endian);
       ohne beides keine.
Messwerte, QS-Urteil und Export-Merker landen ueber (Person, Datei) am Eintrag, auch ueber einen alten Namen der
Kette; was keinem Eintrag zufaellt, ist eine Stoerung des Bestands (ohne Eintrag).

AELTERER AUFBAU (I5, Bauauftrag I5): den flachen Aufbau vor dem 22.07.2026 (basis.OLDER_LAYOUT, refs/ statt faces/ und
so fort) erkennt older_layout lesend; read_legacy meldet jeden liegenden alten Ort als Stoerung, der Pruefmodus zaehlt
sie. Die einzige schreibende Funktion dieses Teils ist adopt_older_layout (nur vom Umzug gerufen, Schritt 0): sie
benennt die alten Orte um, sie loescht nichts.

PRUEFMODUS (legacy_check): ruft den Alt-Leser und schreibt genau eine Datei, CHECK_REPORT unter state/: Zahlen je
Bestand, Personen nur gezaehlt, Status, den der Umzug vergibt (planned_status), Referenzen ohne Fingerabdruck und ohne
Datei, unlesbare Dateien und Zeilen, doppelte ref_id, Stoerungen je Bestand, Groesse von refquelle/ und der Sicherung
(V1) mit Rechenweg. Keine Personennamen und keine Dateinamen im Bericht.

EHRLICHE GRENZEN:
  - Der Alt-Leser haelt alle Bilddateien im Speicher (Prod 16,3 MB, Bauplan Ist 1); sehr grosse Bestaende kosten
    entsprechend Speicher.
  - Nach dem Umzug baut das Modul faces/ als abgeleitete Ausgabe neu (Entscheid 6); der Alt-Leser saehe diese Kopien
    als Altbestand. Ob er lesen darf, entscheidet der Aufrufer (Fertig-Marke des Umzugs, E4-2 und E4-3).
  - Die Groesse von quelle.json und der Katalogzeilen ist geschaetzt (SOURCE_JSON_ESTIMATE, CATALOG_LINE_ESTIMATE),
    die Dateibytes und die Fingerabdruck-Datei sind genau.
  - Eine Matrizen-Zeile ohne passende Zeilenkarte (§rows fehlt oder hat eine andere Laenge) ist keiner Datei
    zuzuordnen; sie wird gezaehlt und gemeldet, nicht geraten.
"""
import collections
import io
import json
import os
import time
import zipfile

import numpy as np

from core import atomar as _atomar
from core import logbuch as _logbuch
from core.registry import BILD_ENDUNGEN as _BILD_ENDUNGEN
from core.refquelle import basis as _b

_log = _logbuch.logger(__name__)

CHECK_REPORT = os.path.join("state", "refquelle_pruefmodus.json")   # der eine Bericht des Pruefmodus

# Werte des alten Formats (eingefroren; Inventur 2.2, alte Fassungen von sync_refs.py und core/umbenennen.py).
OLD_EXPORT = "export"                    # herkunft der Export-Zeile
OLD_OFFER_AGAIN = "offer-again"          # grund der Zeile „nochmal anbieten"
OLD_FRIGATE_IMPORT = "frigate-import"    # Anfang von herkunft beim Import (auch frigate-import-initial)
OLD_VORRAT = "vorrat"                    # herkunft einer Vorrats-Referenz (alte Klasse vorrat_lokal des Exports, E4-2)
OLD_RENAMED_FROM, OLD_RENAMED_TO = "umbenannt_von", "nach"
ORIGIN_FIELDS = ("herkunft", "weg", "eid", "camera", "lauf_id", "anker", "datei_v")
ORIGIN_KIND = "herkunftsart"             # das Feld herkunft heisst im Eintrag so (Satz quelle.json, Konzept 2 d)
MEASURE_FIELDS = ("kante", "sharp", "norm", "pose", "fiqa_t", "empf")
QS_MAPS = ("stufen", "normen", "blick", "pruefung")          # Karten je Person und Datei
QS_ROWS = ("ungeeignet", "doppel")                           # Listen mit person und datei
QS_NAMES = ("vorrat_refs", "norm_traegt")                    # Listen nur mit Dateinamen
QS_PAIRS, QS_DUPLICATES = "paare", "dubletten"
MATRIX_META_KEYS = ("§meta", "meta")                         # neu, dann die aeltere Fassung
MATRIX_MODEL, MATRIX_ROWS = "§modell", "§rows"
REPORT_LISTS = (("exportiert_liste", "hochgeladen"), ("uebersprungen", "abgelehnt"))
EXPORT_SLOTS = ("exportiert", "wieder_anbieten", "abwahl", "ablehnung", "bericht")

# Quelle des Fingerabdrucks (das eigene Herkunftsfeld der Kennung, Entscheid 14 Klarstellung): der Name des Bestands.
FP_FROM_CATALOG = os.path.splitext(os.path.basename(_b.LEGACY_CATALOG))[0]
FP_FROM_MATRICES = os.path.splitext(os.path.basename(_b.LEGACY_MATRICES))[0]
REASON_NO_FINGERPRINT = _b.REASON_NO_FINGERPRINT      # der Grund steht seit Fix 0.1.1.013 F5 in basis.py
REASON_UNREADABLE_FILE = "Datei unlesbar"

# Arten der Stoerungen je Bestand
K_UNREADABLE = "unlesbar"                # Datei oder Bestand nicht lesbar
K_BAD_LINE = "zeile_unlesbar"            # Zeile ohne JSON, ohne Person oder ohne Datei
K_RENAME_DIR = "zwischenordner"          # .rename-* unter faces/ (I15)
K_FILE_NO_LINE = "datei_ohne_zeile"
K_LINE_NO_FILE = "zeile_ohne_datei"      # aktive Zeile ohne Bilddatei (I12)
K_MATRIX_NO_FILE = "matrix_ohne_datei"
K_MATRIX_NO_MAP = "matrix_ohne_zeilenkarte"
K_BAD_FINGERPRINT = "fingerabdruck_unlesbar"
K_CHAIN_HIT = "kette_trifft_eintrag"     # Umbenennen auf einen schon belegten (Person, Datei)
K_NO_ENTRY = "ohne_eintrag"              # Messwert, Urteil oder Merker ohne Eintrag

# Schaetzungen fuer die Groesse (Pruefmodus, V1), am 10.10.2026 gemessen an Saetzen der Probe rq_refquelle:
SOURCE_JSON_ESTIMATE = 2048              # quelle.json eines vollen Satzes 1826 Byte, aufgerundet
CATALOG_LINE_ESTIMATE = 256              # Statuszeile 144 Byte, Bindung mit altem Dateinamen 207 Byte, aufgerundet
BASE_LINES = 2                           # je Eintrag mindestens Status und Bindung


def _note(dist, store, kind, person=None, datei=None, text=""):
    dist.append({"bestand": store, "art": kind, "person": person, "datei": datei, "text": text})


def _person_dir_ok(persons, name):
    """Zaehlt der Unterordner nach I15 als Personenordner? -> bool"""
    from core.umbenennen import RESERVIERT               # noqa: PLC0415  spaet wie katalog._person_ok
    return (not name.startswith(".") and name not in RESERVIERT
            and os.path.isdir(os.path.join(persons, name)))


def person_dirs(p):
    """Die Personenordner des Altbestands nach I15 (der Zwischenweg der Namens-Gates liest sie hier).
    -> sortierte Liste der Ordnernamen; fehlt faces/, OSError."""
    return sorted(n for n in os.listdir(p["persons"]) if _person_dir_ok(p["persons"], n))


def catalog_present(p):
    """Liegt der Katalog alt (der Altbestand vor dem Umzug)?
    -> bool"""
    return os.path.isfile(os.path.join(p["data"], _b.LEGACY_CATALOG))


def still_legacy(p):
    """Ist der Referenzbestand noch alt (Bauplan analysen/bauplan_fix_0113.md Entscheid 1, X1, X6)? Wahr genau dann, wenn
    die Fertig-Marke des Umzugs fehlt und ein alter Bestand liegt: der Katalog alt oder der aeltere Personenordner
    basis.OLDER_PERSON_DIR. Weder eine Bilddatei ohne Pruefsummen-Namen im Personenordner noch die Matrizen-Datei
    basis.LEGACY_MATRICES allein zaehlen (Eigentuemer 12.10.2026 12:55:10 und 13:38:29, Nachtraege zu Entscheid 1). Ob
    der neue Katalog liegt, zaehlt nicht (Eigentuemer 12.10.2026 10:19:38): nach einem Frist-Abbruch bleibt der Bestand
    alt, der naechste Start nimmt den Umzug wieder auf. Die eine Funktion fuer Boot, /health und V2.
    -> bool; nur Dateien unter dem data_dir, kein Zustand im Speicher"""
    if os.path.isfile(os.path.join(p["data"], _b.MOVE_DONE_MARK)):
        return False
    return catalog_present(p) or os.path.isdir(os.path.join(p["data"], _b.OLDER_PERSON_DIR))


def migration_pending(p):
    """Steht der Umzug aus oder ist er rot (Bauauftrag E4-3, V2)? Seit Fix 0.1.1.013 Stufe F1 genau die Antwort von
    still_legacy (ein Weg, keine zweite Aufzaehlung der Bestaende).
    -> bool"""
    return still_legacy(p)


# ------------------------------------------------------------------ Aelterer Aufbau (I5)
def _only_empty_dirs(path):
    """Ist path ein Ordner (kein Link), der nichts als leere Ordner enthaelt (die Basisordner, die der Dienst anlegt)?
    -> bool"""
    if os.path.islink(path) or not os.path.isdir(path):
        return False
    for base, dirs, files in os.walk(path):
        if files or any(os.path.islink(os.path.join(base, d)) for d in dirs):
            return False
    return True


def older_layout(p):
    """Die Orte des aelteren Aufbaus (basis.OLDER_LAYOUT), die am data_dir liegen; liest nur. Blockiert ist ein Ort,
    dessen heutiger Ort schon liegt und mehr ist als ein Ordner aus leeren Ordnern.
    -> Liste dict alt, neu, ziel_da, blockiert (in der Reihenfolge der Tabelle)"""
    found = []
    for old, new in _b.OLDER_LAYOUT:
        if not os.path.lexists(os.path.join(p["data"], old)):
            continue
        target = os.path.join(p["data"], new)
        there = os.path.lexists(target)
        found.append({"alt": old, "neu": new, "ziel_da": there, "blockiert": there and not _only_empty_dirs(target)})
    return found


def _remove_empty_dirs(path):
    """Einen Ordner aus nichts als leeren Ordnern von innen nach aussen mit os.rmdir entfernen (rmdir nimmt nur leere
    Ordner; liegt inzwischen etwas darin, bricht es mit OSError ab). -> Zahl der entfernten Ordner"""
    n = 0
    for base, dirs, _files in os.walk(path, topdown=False):
        for d in dirs:
            os.rmdir(os.path.join(base, d))
            n += 1
    os.rmdir(path)
    return n + 1


def _adopt_one(p, old, new):
    """Einen alten Ort an seinen heutigen Ort umbenennen (os.rename im selben data_dir, kein Kopieren).
    -> None, wenn verschoben; sonst der Grund, warum die Quelle liegen bleibt"""
    src, dst = os.path.join(p["data"], old), os.path.join(p["data"], new)
    try:
        if os.path.lexists(dst):
            if not _only_empty_dirs(dst):
                _log.warning(f"reference source: older layout — {old} left in place, target exists ({new})")
                return "target exists"
            n = _remove_empty_dirs(dst)
            _log.info(f"reference source: older layout — {n} empty folder(s) at {new} removed with rmdir to make room "
                      f"for {old} (empty base folders made by the service at start, no data deleted)")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.rename(src, dst)
    except OSError as exc:
        reason = f"{type(exc).__name__}: {exc.strerror}"
        _log.warning(f"reference source: older layout — {old} left in place ({reason})")
        return reason
    _log.info(f"reference source: older layout — {old} moved to {new}")
    return None


def adopt_older_layout(p):
    """Die Uebernahme des aelteren Aufbaus (I5), die einzige schreibende Funktion des Alt-Lesers, nur vom Umzug gerufen
    (Schritt 0): je liegendem alten Ort in der Reihenfolge von basis.OLDER_LAYOUT os.rename an den heutigen Ort; ein Ziel
    aus nichts als leeren Ordnern weicht vorher (os.rmdir), ein Ziel mit Inhalt oder als Datei laesst die Quelle liegen
    (WARNING, die Erkennung zaehlt den Ort danach als blockiert). Nichts wird geloescht oder ueberschrieben; ein zweiter
    Aufruf findet nichts mehr zu tun.
    -> dict verschoben (Liste [alt, neu]), nicht_verschoben (Liste dict alt, neu, grund)"""
    moved, left = [], []
    for old, new in _b.OLDER_LAYOUT:
        if not os.path.lexists(os.path.join(p["data"], old)):
            continue
        reason = _adopt_one(p, old, new)
        if reason is None:
            moved.append([old, new])
        else:
            left.append({"alt": old, "neu": new, "grund": reason})
    return {"verschoben": moved, "nicht_verschoben": left}


def _read_file(path):
    """-> (Bytes oder None, Grund oder None)"""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        return None, f"{type(e).__name__}: {e}"
    return (data, None) if data else (None, "empty file")


def _scan_faces(p, dist):
    """Personenordner und Bilddateien nach I15 lesen. -> ({(Person, Datei): Datei-Angaben}, Zahlen)"""
    info = {"da": os.path.isdir(p["persons"]), "personenordner": 0, "dateien": 0, "unlesbar": 0, "bytes": 0,
            "zwischenordner": 0, "uebergangen": 0, "fremde_endung": 0}
    files = {}
    if not info["da"]:
        return files, info
    for name in sorted(os.listdir(p["persons"])):
        if not os.path.isdir(os.path.join(p["persons"], name)):
            continue
        if name.startswith(_b.LEGACY_RENAME_PREFIX):
            info["zwischenordner"] += 1
            _note(dist, _b.PERSON_DIR, K_RENAME_DIR, text="left-over rename folder, not taken over (I15)")
            continue
        if not _person_dir_ok(p["persons"], name):
            info["uebergangen"] += 1
            continue
        info["personenordner"] += 1
        folder = os.path.join(p["persons"], name)
        for datei in sorted(os.listdir(folder)):
            path = os.path.join(folder, datei)
            if not os.path.isfile(path):
                continue
            ext = os.path.splitext(datei)[1].lower()
            if ext not in _BILD_ENDUNGEN:
                info["fremde_endung"] += 1
                continue
            data, problem = _read_file(path)
            info["dateien"] += 1
            if problem is not None:
                info["unlesbar"] += 1
                _note(dist, _b.PERSON_DIR, K_UNREADABLE, name, datei, problem)
            else:
                info["bytes"] += len(data)
            files[(name, datei)] = {"daten": data, "endung": ext, "fehler": problem}
    return files, info


def _read_json(p, rel, dist):
    """Einen JSON-Bestand ganz lesen. -> (Inhalt oder None, Zahlen {da, unlesbar})"""
    path = os.path.join(p["data"], rel)
    info = {"da": os.path.isfile(path), "unlesbar": False}
    if not info["da"]:
        return None, info
    try:
        with open(path, encoding="utf-8") as f:
            obj = json.load(f)
        if not isinstance(obj, dict):
            raise ValueError(f"top level is {type(obj).__name__}, not an object")
    except (OSError, ValueError) as e:
        info["unlesbar"] = True
        _note(dist, rel, K_UNREADABLE, text=f"{type(e).__name__}: {e}")
        return None, info
    return obj, info


def _key_ok(person, datei):
    return isinstance(person, str) and bool(person) and isinstance(datei, str) and bool(datei)


def _catalog_lines(p, dist):
    """Den Katalog alt Zeile fuer Zeile lesen. -> (gueltige Zeilen als dict, Zahlen)"""
    path = os.path.join(p["data"], _b.LEGACY_CATALOG)
    info = {"da": os.path.isfile(path), "zeilen": 0, "unlesbar": 0, "eintraege": 0}
    lines = []
    if not info["da"]:
        return lines, info
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            raw = f.read().splitlines()
    except OSError as e:
        _note(dist, _b.LEGACY_CATALOG, K_UNREADABLE, text=f"{type(e).__name__}: {e}")
        return lines, info
    for no, text in enumerate(raw, 1):
        if not text.strip():
            continue
        info["zeilen"] += 1
        try:
            line = json.loads(text)
        except ValueError:
            line = None
        if not (isinstance(line, dict) and _key_ok(line.get("person"), line.get("datei"))):
            info["unlesbar"] += 1
            _note(dist, _b.LEGACY_CATALOG, K_BAD_LINE, text=f"line {no}")
            continue
        lines.append(line)
    return lines, info


def _group(lines, dist):
    """Die Zeilen je (Person, Datei) entlang der Umbenenn-Kette gruppieren (I11).
    -> Liste von Gruppen {key, aliases, lines}"""
    groups, current = [], {}
    for line in lines:
        key = (line["person"], line["datei"])
        at = current.get(key)
        if line.get(OLD_RENAMED_TO) is not None and at is not None and groups[at]["key"] != key:
            del current[key]                    # Schliesszeile des alten Namens: gehoert zur Kette
            continue
        old = line.get(OLD_RENAMED_FROM)
        source = current.get((old, key[1])) if isinstance(old, str) else None
        if source is not None and at is not None and source != at:
            _note(dist, _b.LEGACY_CATALOG, K_CHAIN_HIT, key[0], key[1],
                  "a rename points at a file that already has lines; the chains stay apart")
        elif source is not None and at is None:
            groups[source]["key"] = key
            groups[source]["aliases"].add(key)
            current[key] = source
        if key not in current:
            current[key] = len(groups)
            groups.append({"key": key, "aliases": {key}, "lines": []})
        groups[current[key]]["lines"].append(line)
    return groups


def _vector(value):
    """Einen Fingerabdruck aus einer Zeile lesen. -> float32 (512) oder None"""
    try:
        vec = np.asarray(value, dtype=np.float32)
    except (TypeError, ValueError):
        return None
    if vec.shape != (_b.FINGERPRINT_DIM,) or not np.all(np.isfinite(vec)):
        return None
    return vec


def _blank():
    """Ein leerer Eintrag ohne Zeile (Datei ohne Zeile: ohne Feld aktiv gilt aktiv). -> dict"""
    return {"aktiv": True, "grund": None, "zeilen": 0, "erste_zeit": None, "kette": [], "frigate": None,
            "herkunft": {(ORIGIN_KIND if k == "herkunft" else k): None for k in ORIGIN_FIELDS},
            "messwerte": {"katalog": {}, "mess": None}, "qs": {},
            "export": dict.fromkeys(EXPORT_SLOTS),
            "fingerabdruck": None, "fingerabdruck_quelle": None, "modell": None, "fingerabdruck_matrix": None}


def _take_origin(entry, line):
    """Herkunft und Messwerte von damals je Feld aus der ersten Zeile, die sie traegt (I11). -> None"""
    for k in ORIGIN_FIELDS:
        slot = ORIGIN_KIND if k == "herkunft" else k
        if entry["herkunft"][slot] is None and line.get(k) not in (None, ""):
            entry["herkunft"][slot] = line[k]
            if k == "herkunft" and str(line[k]).startswith(OLD_FRIGATE_IMPORT):
                entry["frigate"] = {"person": line["person"], "datei": line["datei"]}
    for k in MEASURE_FIELDS:
        if k not in entry["messwerte"]["katalog"] and line.get(k) is not None:
            entry["messwerte"]["katalog"][k] = line[k]


def _merge(group, dist):
    """Die Zeilen einer Gruppe zu einem Eintrag zusammenfuehren (I11). -> Eintrag ohne Datei"""
    entry = _blank()
    entry["zeilen"] = len(group["lines"])
    first_ts = group["lines"][0].get("ts")          # E4-2: die aelteste Zeile bekommt bei Byte-Gleichheit den Satz
    entry["erste_zeit"] = first_ts if isinstance(first_ts, (int, float)) and not isinstance(first_ts, bool) else None
    for line in group["lines"]:
        offer = line.get("grund") == OLD_OFFER_AGAIN
        if offer:
            entry["export"]["wieder_anbieten"] = {"ts": line.get("ts")}
        elif line.get("herkunft") == OLD_EXPORT:
            entry["export"]["exportiert"] = {"ziel": line.get("ziel"), "ts": line.get("ts")}
            entry["export"]["wieder_anbieten"] = None     # ein spaeterer Export nimmt „nochmal anbieten" zurueck
        else:
            _take_origin(entry, line)
            entry["aktiv"] = bool(line.get("aktiv", True))
            entry["grund"] = line.get("grund")
        if isinstance(line.get(OLD_RENAMED_FROM), str):
            entry["kette"].append(line[OLD_RENAMED_FROM])
        if "emb" in line:
            vec = _vector(line["emb"])
            if vec is None:
                _note(dist, _b.LEGACY_CATALOG, K_BAD_FINGERPRINT, line["person"], line["datei"],
                      "emb is no list of 512 finite numbers")
            else:
                entry["fingerabdruck"], entry["modell"] = vec, line.get("emb_modell")
                entry["fingerabdruck_quelle"] = FP_FROM_CATALOG
    return entry


def _load_matrices(path):
    """-> (Meta-Block als dict, {Person: Array}); wirft bei unlesbarer Datei"""
    with np.load(path, allow_pickle=False) as z:
        names = list(z.files)
        meta_key = next((k for k in MATRIX_META_KEYS if k in names), None)
        meta = json.loads(str(z[meta_key])) if meta_key else {}
        arrays = {k: np.asarray(z[k]) for k in names if k not in MATRIX_META_KEYS and not k.startswith("§")}
    return (meta if isinstance(meta, dict) else {}), arrays


def _matrices(p, dist):
    """Die Matrizen-Datei lesen und ihre Zeilen nach §rows einer Datei zuordnen (I14).
    -> ({(Person, Datei): float32}, Modellname, Zahlen)"""
    path = os.path.join(p["data"], _b.LEGACY_MATRICES)
    info = {"da": os.path.isfile(path), "unlesbar": False, "personen": 0, "zeilen": 0, "ohne_karte": 0,
            "modell": None}
    rows = {}
    if not info["da"]:
        return rows, None, info
    try:
        meta, arrays = _load_matrices(path)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
        info["unlesbar"] = True
        _note(dist, _b.LEGACY_MATRICES, K_UNREADABLE, text=f"{type(e).__name__}: {e}")
        return rows, None, info
    info["modell"] = meta.get(MATRIX_MODEL)
    row_map = meta.get(MATRIX_ROWS) if isinstance(meta.get(MATRIX_ROWS), dict) else {}
    for person, matrix in sorted(arrays.items()):
        info["personen"] += 1
        if matrix.ndim != 2 or matrix.shape[1] != _b.FINGERPRINT_DIM:
            _note(dist, _b.LEGACY_MATRICES, K_UNREADABLE, person, None, f"array form {matrix.shape}")
            continue
        info["zeilen"] += len(matrix)
        names = row_map.get(person)
        if not (isinstance(names, list) and len(names) == len(matrix)):
            info["ohne_karte"] += len(matrix)
            _note(dist, _b.LEGACY_MATRICES, K_MATRIX_NO_MAP, person, None,
                  f"{len(matrix)} row(s) without a fitting row map ({MATRIX_ROWS})")
            continue
        for datei, vec in zip(names, matrix):
            rows[(person, str(datei))] = np.array(vec, dtype=np.float32)
    return rows, info["modell"], info


def _keyed(obj, rel, dist):
    """Einen Merker-Bestand {„Person/Datei": Wert} je (Person, Datei) lesen. -> dict"""
    out = {}
    for key, value in (obj or {}).items():
        person, _sep, datei = str(key).partition("/")
        if isinstance(value, dict):
            person, datei = value.get("person") or person, value.get("datei") or datei
        if not _key_ok(person, datei):
            _note(dist, rel, K_BAD_LINE, text="key without person or file")
            continue
        out[(person, datei)] = value
    return out


def _report_marks(obj, dist):
    """Hochgeladen oder abgelehnt je Bild aus dem Export-Bericht. -> {(Person, Datei): Merker}"""
    out = {}
    for field, result in REPORT_LISTS:
        for row in (obj or {}).get(field) or []:
            if not (isinstance(row, dict) and _key_ok(row.get("person"), row.get("datei"))):
                _note(dist, _b.LEGACY_EXPORT_REPORT, K_BAD_LINE, text=f"row of {field}")
                continue
            out[(row["person"], row["datei"])] = {"ergebnis": result, "fehler": row.get("fehler"),
                                                  "ts": obj.get("ts")}
    return out


def _qs_marks(obj):
    """Das QS-Urteil je (Person, Datei): Karten, Listen und Gruppen als Marken (Inventur 2.4).
    -> ({(Person, Datei): Marken}, {Feld: Menge der Dateinamen})"""
    marks = collections.defaultdict(dict)
    obj = obj if isinstance(obj, dict) else {}
    for field in QS_MAPS:
        for person, files in (obj.get(field) or {}).items() if isinstance(obj.get(field), dict) else ():
            for datei, value in (files.items() if isinstance(files, dict) else ()):
                marks[(person, datei)][field] = value
    for field in QS_ROWS:
        for row in obj.get(field) or []:
            if isinstance(row, dict) and _key_ok(row.get("person"), row.get("datei")):
                marks[(row["person"], row["datei"])][field] = row
    for row in obj.get(QS_PAIRS) or []:
        for side in ("a", "b"):
            if isinstance(row, dict) and _key_ok(row.get(f"{side}_person"), row.get(f"{side}_datei")):
                marks[(row[f"{side}_person"], row[f"{side}_datei"])].setdefault(QS_PAIRS, []).append(row)
    for group in obj.get(QS_DUPLICATES) or []:
        if not isinstance(group, dict):
            continue
        for role, names in (("behalten", [group.get("behalten")]), ("weg", group.get("weg") or [])):
            for datei in names:
                if _key_ok(group.get("person"), datei):
                    marks[(group["person"], datei)][QS_DUPLICATES] = {"rolle": role, "md5": group.get("md5")}
    by_name = {f: {d for d in (obj.get(f) or []) if isinstance(d, str)} for f in QS_NAMES}
    return dict(marks), by_name


def _attach(entries, index, items, store, dist, setter):
    """Werte je (Person, Datei) an die Eintraege haengen (auch ueber alte Namen der Kette).
    -> Zahl der angehaengten"""
    n = 0
    for key, value in items.items():
        target = index.get(key)
        if target is None:
            _note(dist, store, K_NO_ENTRY, key[0], key[1], "no file and no catalog line for this value")
            continue
        setter(entries[target], value)
        n += 1
    return n


def _build(files, groups, dist):
    """Eintraege aus Dateien und Zeilengruppen bauen. -> ({(Person, Datei): Eintrag}, Index alter Schluessel)"""
    entries = {}
    for group in groups:
        if group["key"] in entries:
            _note(dist, _b.LEGACY_CATALOG, K_CHAIN_HIT, *group["key"], "two line chains end at the same file")
            continue
        entries[group["key"]] = _merge(group, dist)
    for key in files:
        if key not in entries:
            entries[key] = _blank()
            _note(dist, _b.PERSON_DIR, K_FILE_NO_LINE, *key, "picture file without a catalog line")
    for key, entry in entries.items():
        found = files.get(key)
        entry.update({"person": key[0], "datei": key[1], "daten": (found or {}).get("daten"),
                      "endung": (found or {}).get("endung") or (os.path.splitext(key[1])[1].lower() or None),
                      "datei_da": found is not None})
        entry["datei_fehlt"] = (None if entry["daten"] is not None else
                                _b.FILE_MISSING_REASON if found is None else REASON_UNREADABLE_FILE)
        if found is None and entry["aktiv"]:
            _note(dist, _b.LEGACY_CATALOG, K_LINE_NO_FILE, *key, _b.FILE_MISSING_REASON)
    index = {key: key for key in entries}
    for group in groups:
        for alias in group["aliases"]:
            index.setdefault(alias, group["key"])
    return entries, index


def _attach_matrices(entries, index, rows, model, dist):
    """Zeilen der Matrizen-Datei an die Eintraege (Fingerabdruck nach I14, wenn der Katalog alt keinen traegt).
    -> Liste der Zeilen ohne Eintrag"""
    orphans = []
    for key, vec in sorted(rows.items()):
        target = index.get(key)
        entry = entries.get(target) if target is not None else None
        if entry is None or entry["daten"] is None:
            _note(dist, _b.LEGACY_MATRICES, K_MATRIX_NO_FILE, *key, "matrix row without a picture file")
        if entry is None:
            orphans.append({"person": key[0], "datei": key[1], "fingerabdruck": vec})
            continue
        entry["fingerabdruck_matrix"] = vec
        if entry["fingerabdruck"] is None:
            entry["fingerabdruck"], entry["modell"] = vec, model
            entry["fingerabdruck_quelle"] = FP_FROM_MATRICES
    return orphans


def _finish(entry):
    """ref_id nach Entscheid 21 und Status nach planned_status setzen. -> None"""
    if entry["daten"] is not None:
        entry["ref_id"], entry["ref_id_aus"] = _b.sha256(entry["daten"]), "datei"
    elif entry["fingerabdruck"] is not None:
        entry["ref_id"] = _b.sha256(entry["fingerabdruck"].astype("<f4").tobytes())
        entry["ref_id_aus"] = "fingerabdruck"
    else:
        entry["ref_id"], entry["ref_id_aus"] = None, None
    entry["status"], entry["status_gruende"] = planned_status(entry)


def planned_status(entry):
    """Der Status, den der Umzug einem Eintrag gibt: altbestand mit Datei und Fingerabdruck, sonst nicht_ueberfuehrt.
    -> (Status, Liste der Gruende)"""
    reasons = []
    if entry["daten"] is None:
        reasons.append(entry["datei_fehlt"])
    if entry["fingerabdruck"] is None:
        reasons.append(REASON_NO_FINGERPRINT)
    return ("nicht_ueberfuehrt" if reasons else "altbestand"), reasons


def _duplicates(entries):
    """Byte-gleiche Eintraege (dieselbe ref_id) als Gruppen (O577 f). -> Liste {ref_id, schluessel, personen}"""
    by_id = collections.defaultdict(list)
    for key, entry in sorted(entries.items()):
        if entry["ref_id"] is not None:
            by_id[entry["ref_id"]].append(key)
    return [{"ref_id": rid, "schluessel": keys, "personen": len({k[0] for k in keys})}
            for rid, keys in sorted(by_id.items()) if len(keys) > 1]


def read_legacy(cfg):
    """Der Alt-Leser: liest alle Bestaende aus Ist 1 und fuehrt sie je (Person, Datei) zusammen, schreibt nichts. Je
    liegendem Ort des aelteren Aufbaus (I5, older_layout) eine Stoerung (Bestand = der alte Ort, Art basis.OLDER_KIND
    oder basis.OLDER_KIND_BLOCKED); vorhanden ist auch wahr, wenn der aeltere Personenordner liegt.
    -> dict vorhanden, eintraege (Liste, sortiert), bestaende (Zahlen je Bestand), stoerungen, doppelte,
    matrix_ohne_eintrag, personenordner, dazu unter basis.OLDER_REPORT_KEY die Liste aus older_layout"""
    p = _b.paths(cfg)
    if not os.path.isdir(p["data"]):
        _b.fail(f"reference source: legacy reader — data folder {p['data']} is missing")
    dist = []
    older = older_layout(p)
    for o in older:
        _note(dist, o["alt"], _b.OLDER_KIND_BLOCKED if o["blockiert"] else _b.OLDER_KIND,
              text=f"older layout: {o['alt']} still lies in the data folder (today {o['neu']})"
                   + (", its target already holds data" if o["blockiert"] else ""))
    files, faces_info = _scan_faces(p, dist)
    lines, cat_info = _catalog_lines(p, dist)
    groups = _group(lines, dist)
    cat_info["eintraege"] = len(groups)
    entries, index = _build(files, groups, dist)
    rows, model, mat_info = _matrices(p, dist)
    orphans = _attach_matrices(entries, index, rows, model, dist)
    stores = {_b.PERSON_DIR: faces_info, _b.LEGACY_CATALOG: cat_info, _b.LEGACY_MATRICES: mat_info}
    _attach_json_stores(p, entries, index, stores, dist)
    for entry in entries.values():
        _finish(entry)
    present = bool(cat_info["da"] or mat_info["da"] or files or any(o["alt"] == _b.OLDER_PERSON_DIR for o in older))
    return {"vorhanden": present, "eintraege": [entries[k] for k in sorted(entries)], "bestaende": stores,
            "stoerungen": dist, "doppelte": _duplicates(entries), "matrix_ohne_eintrag": orphans,
            "personenordner": sorted({k[0] for k in files}), "matrix_modell": model, _b.OLDER_REPORT_KEY: older}


def _set(slot, field=None):
    """Ein Setter fuer _attach: Wert in entry[slot] (oder entry[slot][field]). -> Funktion"""
    def setter(entry, value):
        if field is None:
            entry[slot].update(value)
        else:
            entry[slot][field] = value
    return setter


def _attach_json_stores(p, entries, index, stores, dist):
    """Messwerte, QS-Befund und Export-Merker lesen und an die Eintraege haengen. -> None"""
    mess, info = _read_json(p, _b.LEGACY_MEASURES, dist)
    images = (mess or {}).get("bilder") if isinstance((mess or {}).get("bilder"), dict) else {}
    flat = {(person, datei): row for person, rows in images.items() if isinstance(rows, dict)
            for datei, row in rows.items()}
    info["eintraege"] = _attach(entries, index, flat, _b.LEGACY_MEASURES, dist, _set("messwerte", "mess"))
    stores[_b.LEGACY_MEASURES] = info
    qs, info = _read_json(p, _b.LEGACY_QS, dist)
    marks, by_name = _qs_marks(qs)
    info["eintraege"] = _attach(entries, index, marks, _b.LEGACY_QS, dist, _set("qs"))
    for entry in entries.values():
        for field, names in by_name.items():
            if entry["datei"] in names:
                entry["qs"][field] = True
    stores[_b.LEGACY_QS] = info
    for rel, slot in ((_b.LEGACY_DESELECTED, "abwahl"), (_b.LEGACY_REJECTED, "ablehnung")):
        obj, info = _read_json(p, rel, dist)
        info["eintraege"] = _attach(entries, index, _keyed(obj, rel, dist), rel, dist, _set("export", slot))
        stores[rel] = info
    obj, info = _read_json(p, _b.LEGACY_EXPORT_REPORT, dist)
    info["eintraege"] = _attach(entries, index, _report_marks(obj, dist), _b.LEGACY_EXPORT_REPORT, dist,
                                _set("export", "bericht"))
    stores[_b.LEGACY_EXPORT_REPORT] = info


# ------------------------------------------------------------------ Pruefmodus
def _fingerprint_file_bytes():
    """Groesse einer fingerabdruck.npy (512 float32 mit Kopf), genau gerechnet. -> Byte"""
    buf = io.BytesIO()
    np.save(buf, np.zeros(_b.FINGERPRINT_DIM, np.float32), allow_pickle=False)
    return len(buf.getvalue())


def _catalog_lines_estimate(entry):
    """Wie viele Katalogzeilen der Umzug fuer einen Eintrag schreibt (geschaetzt). -> Zahl"""
    return (BASE_LINES + bool(entry["qs"]) + bool(entry["messwerte"]["mess"] or entry["messwerte"]["katalog"])
            + sum(entry["export"][s] is not None for s in EXPORT_SLOTS))


def _sizes(entries):
    """Groesse des kuenftigen refquelle/ und der Sicherung (V1) mit Rechenweg. -> dict"""
    npy = _fingerprint_file_bytes()
    per_set, legacy_ids = {}, set()
    for entry in entries:
        if entry["ref_id"] is None:              # ohne Datei und ohne Fingerabdruck: kein Satz (Entscheid 21)
            continue
        size = (len(entry["daten"]) if entry["daten"] is not None else 0) + SOURCE_JSON_ESTIMATE
        size += npy if entry["fingerabdruck"] is not None else 0
        per_set[entry["ref_id"]] = max(size, per_set.get(entry["ref_id"], 0))
        if entry["status"] in _b.BACKUP_STATUS:  # Nachtrag E4-3 (V1, O588 (19)): auch nicht_ueberfuehrt mit Satz
            legacy_ids.add(entry["ref_id"])
    lines = sum(_catalog_lines_estimate(e) for e in entries)
    catalog = lines * CATALOG_LINE_ESTIMATE
    return {"refquelle_bytes": sum(per_set.values()) + catalog,
            "sicherung_bytes": sum(per_set[r] for r in legacy_ids) + catalog,
            "saetze": len(per_set), "saetze_sicherung": len(legacy_ids), "katalog_zeilen": lines,
            "katalog_bytes": catalog,
            "rechenweg": (f"refquelle/ = je ref_id einmal (Dateibytes + {npy} Byte fingerabdruck.npy, wenn ein "
                          f"Fingerabdruck da ist, + {SOURCE_JSON_ESTIMATE} Byte geschaetzt je quelle.json) + Katalog "
                          f"({lines} Zeilen geschaetzt x {CATALOG_LINE_ESTIMATE} Byte); Sicherung (V1) = dieselbe "
                          f"Summe nur ueber die Saetze mit Status {', '.join(_b.BACKUP_STATUS)} (altbestand; "
                          "nicht_ueberfuehrt nur mit Datei oder Fingerabdruck, ohne beides kein Satz) + Katalog")}


def _counts_per_person(entries):
    """Referenzen je Person, ohne Namen: Liste der Zahlen, groesste zuerst. -> Liste von dict"""
    per = collections.defaultdict(lambda: {"eintraege": 0, "dateien": 0, "mit_fingerabdruck": 0, "aktiv": 0})
    for e in entries:
        c = per[e["person"]]
        c["eintraege"] += 1
        c["dateien"] += e["daten"] is not None
        c["mit_fingerabdruck"] += e["fingerabdruck"] is not None
        c["aktiv"] += e["aktiv"]
    return sorted(per.values(), key=lambda c: (-c["eintraege"], -c["dateien"]))


def _disturbance_counts(dist):
    """Stoerungen je Bestand und Art, nur gezaehlt. -> {Bestand: {Art: Zahl}}"""
    out = collections.defaultdict(collections.Counter)
    for d in dist:
        out[d["bestand"]][d["art"]] += 1
    return {store: dict(c) for store, c in sorted(out.items())}


def _check_report(result):
    """Der Bericht des Pruefmodus aus dem Ergebnis des Alt-Lesers, ohne Namen. -> dict"""
    entries = result["eintraege"]
    dups = result["doppelte"]
    older = result[_b.OLDER_REPORT_KEY]
    stores = {k: {f: v for f, v in info.items()} for k, info in result["bestaende"].items()}
    return {
        "zeit": time.time(), "bericht": CHECK_REPORT, "altbestand": result["vorhanden"], "bestaende": stores,
        "personen": {"ordner": len(result["personenordner"]), "eintraege": len({e["person"] for e in entries}),
                     "je_person": _counts_per_person(entries)},
        "eintraege": len(entries), "aktiv": sum(e["aktiv"] for e in entries),
        "status": dict(collections.Counter(e["status"] for e in entries)),
        "status_gruende": dict(collections.Counter(g for e in entries for g in e["status_gruende"])),
        "ohne_fingerabdruck": sum(e["fingerabdruck"] is None for e in entries),
        "ohne_fingerabdruck_aktiv": sum(e["fingerabdruck"] is None and e["aktiv"] for e in entries),
        "ohne_datei": sum(e["datei_fehlt"] == _b.FILE_MISSING_REASON for e in entries),
        "ohne_datei_aktiv": sum(e["datei_fehlt"] == _b.FILE_MISSING_REASON and e["aktiv"] for e in entries),
        "unlesbare_dateien": result["bestaende"][_b.PERSON_DIR]["unlesbar"],
        "unlesbare_zeilen": result["bestaende"][_b.LEGACY_CATALOG]["unlesbar"],
        "ohne_ref_id": sum(e["ref_id"] is None for e in entries),
        "fingerabdruck_quelle": dict(collections.Counter(e["fingerabdruck_quelle"] for e in entries
                                                         if e["fingerabdruck_quelle"])),
        "modelle": dict(collections.Counter(e["modell"] for e in entries if e["fingerabdruck"] is not None)),
        "matrix_ohne_eintrag": len(result["matrix_ohne_eintrag"]),
        "doppelte_ref_id": {"gruppen": len(dups), "dateien": sum(len(g["schluessel"]) for g in dups),
                            "gruppen_mehrere_personen": sum(g["personen"] > 1 for g in dups),
                            "personen": len({k[0] for g in dups for k in g["schluessel"]})},
        "stoerungen": _disturbance_counts(result["stoerungen"]),
        "groesse": _sizes(entries),
        _b.OLDER_REPORT_KEY: {"orte": len(older), "blockiert": sum(o["blockiert"] for o in older),   # I5, ohne Namen
                              "liste": [dict(o) for o in older]},
    }


def legacy_check(cfg):
    """Der Pruefmodus: liest den Altbestand ueber den Alt-Leser und schreibt allein den Bericht CHECK_REPORT.
    -> das Bericht-Objekt (dict, ohne Personen- und Dateinamen)"""
    p = _b.paths(cfg)
    report = _check_report(read_legacy(cfg))
    _atomar.json_schreiben(os.path.join(p["data"], CHECK_REPORT), report)
    level = _log.info if report["altbestand"] else _log.warning
    older = report[_b.OLDER_REPORT_KEY]
    level(f"reference source: legacy check — {report['eintraege']} entries "
          f"({', '.join(f'{k} {v}' for k, v in sorted(report['status'].items())) or 'none'}), "
          f"{report['ohne_fingerabdruck']} without fingerprint, {report['ohne_datei']} without file, "
          f"{report['doppelte_ref_id']['gruppen']} duplicate ref_id group(s)"
          + (f", {older['orte']} place(s) of the older layout ({older['blockiert']} blocked), adopted by the "
             f"migration" if older["orte"] else "")
          + f"; report {CHECK_REPORT}" + ("" if report["altbestand"] else " (no legacy stock found)"))
    return report
