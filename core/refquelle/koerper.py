"""Die Schublade der Koerperbilder: Bilder je Person mit Zustand, Umbenennen, Entfernen, Sicherung und Alterung.

Teil des Pakets core/refquelle (Kopf dort). HERKUNFT: Bauplan analysen/bauplan_koerperweg_neu.md (Fassung 6, abgenommen vom
Eigentuemer 20.11.2026 17:25:28), Stufe KW2 Punkte 1 bis 3; Konzept analysen/konzept_koerperbilder_extralauf.md Abschnitt 4
(ein eigener Teil der Referenz-Quelle, unsichtbar fuer die Gesichter) mit Entscheid A (hoechstens koerper_max_je_person
Bilder je Person, Eigentuemer 20.11.2026 16:45:29). Das Modul rechnet nichts: Bild und Fingerabdruck liefert der Aufrufer
(Stufe KW3 schneidet auf die Eingangsgroesse des Fingerabdrucks).

AUFBAU AUF DER PLATTE (Namen in basis.py, BODY_DIR und BODY_FILE):
    refquelle/<BODY_DIR>/<bild_id>.png      ein Koerperbild; bild_id = sha256 der PNG-Bytes (Muster ref_id)
    refquelle/<BODY_DIR>/<BODY_FILE>        anhaengende Zeilen, je Zeile ein Schreibvorgang mit fsync
    state/archiv/refquelle/<BODY_DIR>/      die Bilder einer entfernten Person (nichts geloescht)
    papierkorb/<Tag>/refquelle/<BODY_DIR>/  gealterte Bilder; ihre Zeilen in papierkorb/<Tag>/<Stamm>_entfernt.jsonl
Der Ordnername passt nicht zu basis.REF_ID_RE: set_folders und set_place sehen ihn nicht, Matrix, Personenliste,
Personenordner und Export bleiben unberuehrt.

DIE ZEILEN (JSON; ts und art setzt das Modul):
  bild       bild_id und die Felder des Aufrufers (FIELDS): person, ereignis, zeit (Bildzeit, Sekunden seit 1970),
             bildnummer, ansicht (aus der Pose), anker (Wert der Anker-Pruefung), fingerabdruck (die Zahlen, gespeichert
             als float32 in kuerzester eindeutiger Schreibweise), dazu zustand (einer aus basis.BODY_STATES, ab Werk offen)
  aenderung  bild_id und eines von zustand, person oder ort (archiv), dazu grund
  ereignis   ereignis, person, grund, zeit (Zeit der Bearbeitung): ein bearbeitetes Ereignis ohne Bild; das Umbenennen
             schreibt nur ereignis und person
Je bild_id und je ereignis gilt die letzte Zeile Feld fuer Feld (Muster Katalog). Eine Zeile ohne Zeilenende zaehlt nicht.

LESEN ohne Sperre aus genau einer Datei (body_read, body_events; body_image dazu das eine PNG): eine unlesbare Zeile ist eine
Stoerung (WARNING) und wird uebergangen. EIN BILD ENTFERNEN (body_remove, Stufe KW4 Punkt 4): wie body_remove_person fuer
ein einzelnes Bild, PNG ins Archiv und eine Zeile ort archiv mit Grund. SCHREIBEN unter basis.locked: erst das PNG
atomar, dann die Zeile; die Zeile ist die Wahrheit, ein PNG ohne Zeile ist fuer jeden Leser unsichtbar und geht mit der
naechsten Alterung in den Papierkorb (verwaist).

ALTERUNG body_age (der Wartungsschritt „data cleanup" des Dienstes): Bilder mit Bildzeit aelter als koerper_max_tage und je
Person die Bilder der Schublade ueber koerper_max_je_person (aelteste zuerst, Zustand egal) verlassen sie: ihre Zeilen
Byte fuer Byte in den Papierkorb, die Datei ohne sie neu (atomar), dann die PNG in den Papierkorb; ebenso Ereigniszeilen
aelter als koerper_max_tage. Ein Ereignis, das nur durch den Deckel alle Bilder verliert und juenger als koerper_max_tage
ist, bekommt eine Ereigniszeile, damit body_events es weiter kennt. Unlesbare Zeilen bleiben Byte fuer Byte stehen.

EHRLICHE GRENZEN:
  - Die Sperre ist die der Saetze (basis.locked); jedes Schreiben liest dafuer die ganze Datei einmal.
  - Ein Abbruch zwischen Neuschreiben der Datei und Verschieben der PNG laesst verwaiste PNG liegen; die naechste
    Alterung legt sie in den Papierkorb, nicht ins Archiv. Ein Abbruch beim Entfernen einer Person nach dem Verschieben
    eines PNG und vor seiner Zeile laesst das Bild ohne Datei sichtbar, bis die Person noch einmal entfernt wird.
  - Ob das PNG ein Koerperbild in der verlangten Groesse ist, prueft das Modul nicht; es prueft den PNG-Kopf.
"""
import json
import math
import os
import re
import time

import numpy as np

from core import atomar as _atomar
from core import logbuch as _logbuch
from core.refquelle import basis as _b
from core.refquelle import katalog as _katalog
from core.refquelle import papierkorb as _papierkorb
from core.refquelle import satz as _satz

_log = _logbuch.logger(__name__)

FIELDS = ("person", "ereignis", "zeit", "bildnummer", "ansicht", "anker", "fingerabdruck")
STATE_FIELD = "zustand"
FIRST_STATE = _b.BODY_STATES[0]              # offen: neue Bilder warten auf die Sichtpruefung
BACKUP_STATES = _b.BODY_STATES[:2]           # offen und gueltig gehen in die Sicherung, verworfen nicht
IMAGE, CHANGE, EVENT = "bild", "aenderung", "ereignis"
PNG_SUFFIX = ".png"
_PNG_RE = re.compile(r"([0-9a-f]{64})" + re.escape(PNG_SUFFIX))
RENAMED_REASON = "umbenannt"
REMOVED_REASON = "Person entfernt"
CAP_REASON = "Bilder ueber der Hoechstzahl je Person im Papierkorb"
MAX_DAYS_KEY, MAX_PER_PERSON_KEY = "koerper_max_tage", "koerper_max_je_person"
TRASH_NAME = os.path.splitext(_b.BODY_FILE)[0]       # <Stamm>_entfernt.jsonl im Tagesordner des Papierkorbs


def _places(cfg):
    """-> (paths der Referenz-Quelle, Ordner der Schublade, Zeilen-Datei, Archiv der Schublade)"""
    p = _b.paths(cfg)
    drawer = os.path.join(p["base"], _b.BODY_DIR)
    return p, drawer, os.path.join(drawer, _b.BODY_FILE), os.path.join(p["archive"], _b.BODY_DIR)


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _text(v):
    return isinstance(v, str) and bool(v.strip())


def _fingerprint(value):
    """Die Zahlen des Fingerabdrucks als float32 in kuerzester eindeutiger Schreibweise. -> Liste oder None (ungueltig)"""
    if isinstance(value, np.ndarray):
        ok = value.dtype.kind == "f" and value.ndim == 1
    else:
        ok = isinstance(value, (list, tuple)) and all(_number(x) for x in value)
    arr = np.asarray(value, dtype=np.float32) if ok else None
    if arr is None or not arr.size or not np.all(np.isfinite(arr)):
        return None
    return [float(str(x)) for x in arr]


def _field_errors(fields):
    """Die Pruefung der Felder eines Bilds (Kopf, DIE ZEILEN). -> Liste der Fehler"""
    if not isinstance(fields, dict):
        return ["fields (object)"]
    errs = [f"{k} (unknown)" for k in fields if k not in FIELDS + (STATE_FIELD,)]
    errs += [k for k in FIELDS if fields.get(k) is None]
    checks = (("person", _katalog._person_ok, "not a valid person name"), ("ereignis", _text, "text"),
              ("ansicht", _text, "text"), ("zeit", _number, "number"), ("anker", _number, "number"),
              ("bildnummer", lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 0, "whole number from 0"),
              ("fingerabdruck", lambda v: _fingerprint(v) is not None, "non-empty list of finite numbers"))
    errs += [f"{k} ({what})" for k, ok, what in checks if fields.get(k) is not None and not ok(fields[k])]
    if fields.get(STATE_FIELD, FIRST_STATE) not in _b.BODY_STATES:
        errs.append(f"{STATE_FIELD} (one of {', '.join(_b.BODY_STATES)})")
    return errs


def _readable(raw):
    """Eine Zeile, wenn sie lesbar ist: JSON-Objekt mit bekannter Art und Schluessel. -> dict oder None"""
    try:
        line = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(line, dict):
        return None
    art = line.get("art")
    if art in (IMAGE, CHANGE) and isinstance(line.get("bild_id"), str) and _b.REF_ID_RE.fullmatch(line["bild_id"]):
        return line
    return line if art == EVENT and _text(line.get("ereignis")) else None


def _rows(p, path):
    """Die Zeilen der Datei, je (Zeile oder None, Bytes ohne Zeilenende); unlesbare gemeldet (WARNING).
    -> (Liste, angefangene Schlusszeile als Bytes); fehlt die Datei, None"""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return None
    end = data.rfind(b"\n") + 1
    rows = []
    for no, raw in enumerate(data[:end].splitlines(), 1):
        line = _readable(raw)
        if line is None:
            _b.report(p, _b.BODY_FILE, f"line {no}", "unreadable", "body image line is not readable and is skipped")
        rows.append((line, raw))
    return rows, data[end:]


def _merge(rows):
    """Die Zeilen je bild_id und je ereignis zusammenfuehren (letzte Zeile je Feld gilt).
    -> (Bilder {bild_id: Eintrag mit ort}, Ereignisse {ereignis: Eintrag})"""
    images, events = {}, {}
    for line, _raw in rows:
        if line is None:
            continue
        fields = {k: v for k, v in line.items() if k != "art"}
        if line["art"] == EVENT:
            events.setdefault(line["ereignis"], {}).update(fields)
        else:
            images.setdefault(line["bild_id"], {"ort": _b.PLACE_SOURCE}).update(fields)
    return {b: e for b, e in images.items() if "ereignis" in e}, events


def _state(p, path):
    """-> (Bilder, Ereignisse) wie _merge; ohne Datei zwei leere"""
    got = _rows(p, path)
    return _merge(got[0]) if got is not None else ({}, {})


def _append(path, lines):
    """Zeilen anhaengen und synchronisieren; eine angefangene Schlusszeile bekommt vorher ihr Zeilenende (sonst klebte
    die neue Zeile an ihr). Der Aufrufer haelt die Sperre. -> None"""
    data = b"".join((json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
                    for x in lines)
    fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        size = os.fstat(fd).st_size
        if size and os.pread(fd, 1, size - 1) != b"\n":
            data = b"\n" + data
        while data:
            data = data[os.write(fd, data):]
        os.fsync(fd)
    finally:
        os.close(fd)


def body_add(cfg, image, fields):
    """Ein Koerperbild in die Schublade legen: PNG unter <bild_id>.png (bild_id = sha256 der Bytes), dann eine Zeile mit
    den Feldern (Kopf, DIE ZEILEN). -> {"bild_id", "neu"}; neu falsch heisst schon da, nichts geschrieben; laut abgelehnt"""
    errs = ([] if _satz._png_size(image) is not None else ["image (PNG)"]) + _field_errors(fields)
    if errs:
        _b.fail(f"reference source: body image not written, missing or invalid: {', '.join(errs)}")
    bild_id = _b.sha256(image)
    line = {"ts": time.time(), "art": IMAGE, "bild_id": bild_id, **{k: fields[k] for k in FIELDS},
            "fingerabdruck": _fingerprint(fields["fingerabdruck"]), STATE_FIELD: fields.get(STATE_FIELD, FIRST_STATE)}
    try:
        json.dumps(line, allow_nan=False)
    except (TypeError, ValueError):
        _b.fail("reference source: body image not written, values not storable as JSON")
    p, drawer, path, _archive = _places(cfg)
    with _b.locked(p):
        if bild_id in _state(p, path)[0]:
            _log.info(f"reference source: body image {bild_id} is already there — nothing written")
            return {"bild_id": bild_id, "neu": False}
        os.makedirs(drawer, exist_ok=True)
        _atomar.bytes_schreiben(os.path.join(drawer, bild_id + PNG_SUFFIX), image)
        _append(path, [line])
    _log.info(f"reference source: body image {bild_id} added (state {line[STATE_FIELD]})")
    return {"bild_id": bild_id, "neu": True}


def body_state(cfg, bild_id, state, reason=None):
    """Den Zustand eines Bilds der Schublade setzen (eine angehaengte Zeile, die letzte gilt).
    -> dict der Zeile; unbekanntes Bild, Bild im Archiv, unbekannter Zustand oder leerer Grund: laut abgelehnt"""
    if state not in _b.BODY_STATES:
        _b.fail(f"reference source: body image state '{state}' is unknown ({', '.join(_b.BODY_STATES)})")
    if reason is not None and not _text(reason):
        _b.fail("reference source: body image state not written, the reason is empty")
    p, _drawer, path, _archive = _places(cfg)
    line = {"ts": time.time(), "art": CHANGE, "bild_id": bild_id, STATE_FIELD: state}
    if reason is not None:
        line["grund"] = reason
    with _b.locked(p):
        entry = _state(p, path)[0].get(bild_id)
        if entry is None or entry["ort"] != _b.PLACE_SOURCE:
            _b.fail(f"reference source: no body image {bild_id} in the drawer — state not written")
        _append(path, [line])
    _log.info(f"reference source: body image {bild_id} set to state {state}")
    return line


def body_read(cfg, person=None, states=None):
    """Die Bilder der Schublade aus genau einer Datei, ohne Sperre; wahlweise nur einer Person und nur dieser Zustaende.
    -> Liste der Eintraege (bild_id und alle Felder), aelteste Bildzeit zuerst; Bilder im Archiv nicht"""
    p, _drawer, path, _archive = _places(cfg)
    out = [dict(e, bild_id=b) for b, e in _state(p, path)[0].items() if e["ort"] == _b.PLACE_SOURCE
           and (person is None or e.get("person") == person) and (states is None or e.get(STATE_FIELD) in states)]
    return sorted(out, key=lambda e: (e["zeit"], e["bild_id"]))


def body_event_done(cfg, ereignis, person, grund):
    """Ein bearbeitetes Ereignis festhalten, aus dem kein Bild entstand (eine Zeile ohne Bild).
    -> dict der Zeile; leeres Ereignis, ungueltiger Name oder leerer Grund: laut abgelehnt"""
    errs = [k for k, ok in (("ereignis", _text(ereignis)), ("person", _katalog._person_ok(person)),
                            ("grund", _text(grund))) if not ok]
    if errs:
        _b.fail(f"reference source: processed event not written, missing or invalid: {', '.join(errs)}")
    p, drawer, path, _archive = _places(cfg)
    now = time.time()
    line = {"ts": now, "art": EVENT, "ereignis": ereignis, "person": person, "grund": grund, "zeit": now}
    with _b.locked(p):
        os.makedirs(drawer, exist_ok=True)
        _append(path, [line])
    _log.info("reference source: processed event without a body image noted")
    return line


def body_events(cfg):
    """Alle bearbeiteten Ereignisse, mit Bild (auch im Archiv) und ohne Bild, aus genau einer Datei.
    -> {ereignis: {"person", "bilder" (Zahl), "grund" (Text oder None)}}"""
    p, _drawer, path, _archive = _places(cfg)
    images, events = _state(p, path)
    out = {e: {"person": v.get("person"), "bilder": 0, "grund": v.get("grund")} for e, v in events.items()}
    for entry in images.values():
        out.setdefault(entry["ereignis"], {"person": entry.get("person"), "bilder": 0, "grund": None})["bilder"] += 1
    return out


def body_rename(cfg, old, new):
    """Bilder und bearbeitete Ereignisse einer Person an den neuen Namen binden (je Eintrag eine Zeile), unter der Sperre.
    -> Zahl der Zeilen; ungueltiger neuer Name: laut abgelehnt"""
    if not _katalog._person_ok(new):
        _b.fail("reference source: body images not renamed, not a valid person name")
    p, _drawer, path, _archive = _places(cfg)
    now = time.time()
    with _b.locked(p):
        images, events = _state(p, path)
        lines = [{"ts": now, "art": CHANGE, "bild_id": b, "person": new, "grund": RENAMED_REASON}
                 for b, e in sorted(images.items()) if e.get("person") == old]
        lines += [{"ts": now, "art": EVENT, "ereignis": e, "person": new}
                  for e, v in sorted(events.items()) if v.get("person") == old]
        if lines:
            _append(path, lines)
    if lines:
        _log.info(f"reference source: {len(lines)} body image or event line(s) bound to the new name (renamed)")
    return len(lines)


def _free_name(folder, name):
    """Ein freier Dateiname im Ordner; liegt schon einer, ein Zaehler vor der Endung (nie ueberschreiben). -> Pfad"""
    stem, ext = os.path.splitext(name)
    target, n = os.path.join(folder, name), 1
    while os.path.lexists(target):
        n += 1
        target = os.path.join(folder, f"{stem}.{n}{ext}")
    return target


def body_remove_person(cfg, person):
    """Die Bilder einer Person aus der Schublade ins Archiv state/archiv/refquelle/<BODY_DIR>/ verschieben, je Bild eine
    Zeile ort archiv; nichts geloescht. -> dict bilder (verschoben), fehlend (Bild ohne Datei, nur die Zeile)"""
    p, drawer, path, archive = _places(cfg)
    moved = missing = 0
    with _b.locked(p):
        own = [b for b, e in sorted(_state(p, path)[0].items()) if e["ort"] == _b.PLACE_SOURCE
               and e.get("person") == person]
        for bild_id in own:
            src = os.path.join(drawer, bild_id + PNG_SUFFIX)
            if os.path.exists(src):
                os.makedirs(archive, exist_ok=True)
                os.rename(src, _free_name(archive, bild_id + PNG_SUFFIX))
                moved += 1
            else:
                missing += 1
            _append(path, [{"ts": time.time(), "art": CHANGE, "bild_id": bild_id, "ort": _b.PLACE_ARCHIVE,
                            "grund": REMOVED_REASON}])
    if own:
        _log.info(f"reference source: {moved} body image(s) of a removed person moved to the archive "
                  f"({missing} without a file)")
    return {"bilder": moved, "fehlend": missing}


def body_image(cfg, bild_id):
    """Die PNG-Bytes eines Bilds der Schublade, ohne Sperre (Stufe KW4 Punkt 4); ein Bild im Archiv liefert sie nicht.
    -> bytes oder None (unbekannt, im Archiv, ungueltige Kennung; fehlt die Datei eines Bilds, WARNING)"""
    if not (isinstance(bild_id, str) and _b.REF_ID_RE.fullmatch(bild_id)):
        return None
    p, drawer, path, _archive = _places(cfg)
    entry = _state(p, path)[0].get(bild_id)
    if entry is None or entry["ort"] != _b.PLACE_SOURCE:
        return None
    # S3: realpath-Containment gegen das Schubladen-Verzeichnis, damit ein
    # URL-abgeleiteter bild_id (oder ein Symlink im Ordner) nicht aus dem
    # refquelle-Baum ausbrechen kann.
    basis = os.path.realpath(drawer)
    ziel = os.path.realpath(os.path.join(drawer, bild_id + PNG_SUFFIX))
    if not (ziel == basis or ziel.startswith(basis + os.sep)):
        return None
    try:
        target_st = os.stat(ziel)
    except FileNotFoundError:
        _b.report(p, bild_id, PNG_SUFFIX, "missing", "body image has a line but no file")
        return None
    except OSError:
        return None
    fd = -1
    try:
        fd = os.open(ziel, os.O_RDONLY | os.O_NOFOLLOW)
        fd_st = os.fstat(fd)
        if (fd_st.st_dev, fd_st.st_ino) != (target_st.st_dev, target_st.st_ino):
            return None
        with os.fdopen(fd, "rb") as f:
            fd = -1
            return f.read()
    except FileNotFoundError:
        _b.report(p, bild_id, PNG_SUFFIX, "missing", "body image has a line but no file")
        return None
    except OSError:
        return None
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass


def body_remove(cfg, bild_id, grund):
    """Ein einzelnes Bild der Schublade ins Archiv state/archiv/refquelle/<BODY_DIR>/ verschieben, eine Zeile ort archiv mit
    Grund (Stufe KW4 Punkt 4, wie body_remove_person); nichts geloescht. -> dict bild (verschoben ja/nein, ohne Datei nein);
    unbekanntes Bild, Bild im Archiv oder leerer Grund: laut abgelehnt"""
    if not _text(grund):
        _b.fail("reference source: body image not removed, the reason is empty")
    p, drawer, path, archive = _places(cfg)
    with _b.locked(p):
        entry = _state(p, path)[0].get(bild_id)
        if entry is None or entry["ort"] != _b.PLACE_SOURCE:
            _b.fail(f"reference source: no body image {bild_id} in the drawer — nothing removed")
        src = os.path.join(drawer, bild_id + PNG_SUFFIX)
        moved = os.path.exists(src)
        if moved:
            os.makedirs(archive, exist_ok=True)
            os.rename(src, _free_name(archive, bild_id + PNG_SUFFIX))
        _append(path, [{"ts": time.time(), "art": CHANGE, "bild_id": bild_id, "ort": _b.PLACE_ARCHIVE, "grund": grund}])
    _log.info(f"reference source: body image {bild_id} moved to the archive" + ("" if moved else " (without a file)"))
    return {"bild": moved}


def backup_rel(cfg):
    """Die Teile der Schublade fuer die Sicherungs-Auswahl (ablage.backup_paths): die Zeilen-Datei und die Bilder der
    Schublade mit Zustand offen oder gueltig. -> Liste von Pfaden relativ zum data_dir; ohne Datei leer"""
    p, _drawer, path, _archive = _places(cfg)
    if not os.path.exists(path):
        return []
    rel = os.path.join(_b.SOURCE_DIR, _b.BODY_DIR)
    out = [os.path.join(rel, _b.BODY_FILE)]
    for bild_id, e in sorted(_state(p, path)[0].items()):
        if e["ort"] == _b.PLACE_SOURCE and e.get(STATE_FIELD) in BACKUP_STATES:
            out.append(os.path.join(rel, bild_id + PNG_SUFFIX))
    return out


def _limits(cfg):
    """Die zwei Grenzen der Alterung aus der Config (ohne eigenen Werkswert). -> (Tage, Bilder je Person)"""
    days, cap = _b.config_value(cfg, MAX_DAYS_KEY), _b.config_value(cfg, MAX_PER_PERSON_KEY)
    for key, v in ((MAX_DAYS_KEY, days), (MAX_PER_PERSON_KEY, cap)):
        if not (isinstance(v, int) and not isinstance(v, bool) and v >= 1):
            _b.fail(f"reference source: config key '{key}' is not a whole number from 1 — body images not aged")
    return days, cap


def _age_choice(images, events, limit, cap):
    """Die Auswahl der Alterung (Kopf, ALTERUNG). -> (alt, deckel, alte Ereignisse, neue Ereigniszeilen)"""
    old = {b for b, e in images.items() if e["zeit"] < limit}
    capped, per_person = set(), {}
    for b, e in images.items():
        if e["ort"] == _b.PLACE_SOURCE and b not in old:
            per_person.setdefault(e.get("person"), []).append((e["zeit"], b))
    for items in per_person.values():
        capped.update(b for _z, b in sorted(items, reverse=True)[cap:])
    old_events = {e for e, v in events.items() if _number(v.get("zeit")) and v["zeit"] < limit}
    left = {images[b]["ereignis"] for b in images if b not in old | capped}
    keep, now = {}, time.time()
    for b in sorted(capped):
        e = images[b]
        if e["ereignis"] not in left and e["ereignis"] not in events:
            got = keep.setdefault(e["ereignis"], {"ts": now, "art": EVENT, "ereignis": e["ereignis"],
                                                  "person": e.get("person"), "grund": CAP_REASON, "zeit": e["zeit"]})
            got["zeit"] = max(got["zeit"], e["zeit"])
    return old, capped, old_events, list(keep.values())


def _to_trash(drawer, target, names):
    """PNG der Schublade in den Papierkorb umbenennen (nie ueberschreiben). -> Zahl der verschobenen Dateien"""
    n = 0
    for name in names:
        src = os.path.join(drawer, name)
        if os.path.exists(src):
            os.makedirs(target, exist_ok=True)
            os.rename(src, _free_name(target, name))
            n += 1
    return n


def body_age(cfg, now):
    """Die Alterung der Schublade (Kopf, ALTERUNG); cfg traegt data_dir, koerper_max_tage und koerper_max_je_person, now
    in Sekunden seit 1970. -> dict tag, bilder, alter, deckel, zeilen, ereignisse, dateien, verwaist; ohne Datei None"""
    p, drawer, path, _archive = _places(cfg)
    if not os.path.exists(path):
        return None
    days, cap = _limits(cfg)
    day = _papierkorb.trash_dir(cfg, now)[1]
    target = os.path.join(day, _b.SOURCE_DIR, _b.BODY_DIR)
    with _b.locked(p):
        rows, tail = _rows(p, path)
        images, events = _merge(rows)
        old, capped, old_events, new = _age_choice(images, events, now - days * _b.DAY_S, cap)
        gone = old | capped
        drop = [line is not None and (line.get("bild_id") in gone or (line["art"] == EVENT
                                                                    and line["ereignis"] in old_events))
                for line, _raw in rows]
        out_rows = [raw for (_line, raw), d in zip(rows, drop) if d]
        if out_rows or new:
            _papierkorb.trash_lines(cfg, now, TRASH_NAME, out_rows)
            kept = b"".join(raw + b"\n" for (_line, raw), d in zip(rows, drop) if not d)
            added = b"".join((json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
                             for x in new)
            _atomar.schreiben(path, lambda f: f.write(kept + added + tail), binaer=True)
        living = {b for b, e in images.items() if e["ort"] == _b.PLACE_SOURCE and b not in gone}
        names = sorted(n for n in os.listdir(drawer) if _PNG_RE.fullmatch(n) and n[:-len(PNG_SUFFIX)] not in living)
        orphans = sum(1 for n in names if n[:-len(PNG_SUFFIX)] not in images)
        files = _to_trash(drawer, target, names)
        _satz._fsync_dir(drawer)
    return {"tag": os.path.basename(day), "bilder": len(gone), "alter": len(old), "deckel": len(capped),
            "zeilen": len(out_rows), "ereignisse": len(old_events), "dateien": files, "verwaist": orphans}
