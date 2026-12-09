"""Einen Satz schreiben: pruefen, Pruefsummen, quelle.json, Hilfsordner, Umbenennen, erste Katalogzeile.

Teil des Pakets core/refquelle (Kopf dort). Bauplan analysen/bauplan_refquelle_einbau.md, Stufe E2
Punkt 1, Entscheide 2, 3, 4, 10, 21; Konzept analysen/konzept_referenzquelle.md Abschnitte 1, 2, 4.

TEILE (parts), vom Aufrufer, fertig gerechnet; das Modul rechnet nichts, es prueft und hasht:
  rechen112       Bytes eines PNG, 112 x 112, 8 Bit, drei Kanaele (Teil a); ref_id = sha256 davon
  fingerabdruck   numpy float32, Form (512,), L2-normiert (Teil a)
  profil          Bytes des Profilbilds (Teil c): auf dem Kamerabild-Weg ein PNG, auf dem
                  Datei-Weg die Originaldatei in Original-Bytes
  profil_endung   Endung des Profilbilds, eine aus core.registry.BILD_ENDUNGEN (Kamerabild: .png)
  person          Bytes eines PNG, der Personenausschnitt (Weg 1, Entscheid 2), oder weglassen und
  person_fehlt    dann als Text den Grund nennen

QUELLE (source), vom Aufrufer; das Modul ergaenzt schema, ref_id, schreibzeit, teile, person_fehlt
und dateien (sha256 jeder Datei des Satzes) und schreibt alles als quelle.json:
  rechenwerk   Pflicht: alle Felder aus basis.ENGINE_FIELDS (Modellname, Pruefsumme der
               Modelldatei, Rechenweg, Image-Variante, Geraet, Rechengenauigkeit, Version der
               Rechenbibliothek, Batch). Sie gilt fuer Fingerabdruck und rechen112.
  herkunft     Pflicht: herkunftsart, quelle ("kamerabild" oder "datei"), gemessen_an ("cpu_bild"
               oder "rechengraph"), software_version; auf dem Kamerabild-Weg dazu ereignis_id und
               kamera. Kann: die uebrigen Felder aus HERKUNFT_FIELDS.
  geometrie    Pflicht: box (vier Kommazahlen), punkte (fuenf Gesichtspunkte als Paare); auf dem
               Kamerabild-Weg dazu versatz (Paar, Versatz im Vollbild). In Koordinaten des
               Profilbilds, auf dem Datei-Weg der Originaldatei (Konzept Abschnitt 2 c).
  datei_weg    auf dem Datei-Weg Pflicht: faktor, verfahren, leinwand.
  messwerte    Kann: je Name {"wert": ..., "kennung": {...}} (Detektion, Guete e und t, Norm,
               Kopfhaltung, Struktur, Helligkeit, Schaerfe, Kopfwinkel); eine Zahl ohne Kennung
               wird abgelehnt (Entscheid 4).
  latten       Kann: die Latten, mit denen der Fund durchkam (Zahlen).
  umfeld       Kann: Umfeld-Zahlen zur Aufnahmezeit; wenn da, mit "kennung" des damaligen Bestands.

WARUM DIESE PFLICHTFELDER: ohne Rechenwerk-Kennung ist der Fingerabdruck nicht nachpruefbar
(Entscheid 4, 8); ohne Quelle, Herkunftsart und Ort ist der Satz nicht zuzuordnen und nicht
exportierbar (Konzept 2 d); ohne Box und Punkte ist der 112er nicht neu zu schneiden (Konzept 2 c);
ohne Faktor, Verfahren und Leinwand fuehrt auf dem Datei-Weg nichts von der Originaldatei zum
112er. Pflicht heisst: der Schluessel ist da und nicht leer; ein bewusstes "unbekannt" ist ein
Wert (eine bekannte Luecke ist laut, ein vergessenes Feld waere still). Unbekannte Schluessel
werden abgelehnt, damit die Felder nur hier definiert sind.

DER ZWEITE SCHREIBWEG write_legacy_set (Stufe E4 Punkt 2, Bauauftrag E4-2, Entscheide 14 und 21, I9, I12, I14): nur der
Umzug schreibt damit Altbestand-Saetze. Die Pflichtpruefung von write_set gilt fuer diesen Weg NICHT, weil der
Altbestand die Teile nicht hat: kein 112er (immer), kein Personenausschnitt (Grund basis.NO_CROP_REASON), Profilbild
(die alte Datei in Original-Bytes) und Fingerabdruck (der alte Wert als float32, ohne L2-Pruefung) je nach Bestand;
fehlende Teile stehen in quelle.json unter teile als None. Geprueft wird hier nur: die Form der vorhandenen Teile, die
ref_id gegen die Bytes (Profildatei, sonst Fingerabdruck, Entscheid 21), die Marke des Altbestands in der
Rechenwerk-Kennung (basis.LEGACY_FIELD) mit allen Feldern aus basis.ENGINE_FIELDS (Luecken als basis.LEGACY_UNKNOWN),
die Statuszeile als letzte der Katalogzeilen. Herkunft, Geometrie und Messwerte baut der Umzug (core/refquelle/umzug.py)
und werden hier nicht gegen HERKUNFT_FIELDS geprueft. Ohne Profilbild und ohne Fingerabdruck entsteht kein Satz, nur
die Katalogzeilen. Die Statuszeile ist die Marke „fertig" je ref_id: liegt sie, ist der Aufruf „schon da" und schreibt
nichts; fehlt sie, werden die Zeilen angehaengt, ein schon liegender Satz-Ordner bleibt (wieder aufnehmbar); seit E4-4c
nur die Zeilen, die der Index present des Aufrufers noch nicht kennt (keine Doppel nach einem Abbruch, B3).
Seit E4-3: die Zeilen einer Katalogzeile ohne Satz tragen den Nachtrag basis.NO_SET_THEME (Lese-Stufe b erkennt daran
den mit Absicht fehlenden Ordner, O587 (1)), die eines Satzes nie; sonst laut abgelehnt. Der wahlfreie Index known
erspart das Lesen des Katalogs je Aufruf (O587 (2)). write_set lehnt ab, solange der Umzug aussteht oder rot ist (V2).

DIE VERVOLLSTAENDIGUNG complete_set und der Vermerk note_no_face (Fix 0.1.1.013 Stufe F5, Bauplan
analysen/bauplan_fix_0113.md Entscheid 5): ein Satz des zweiten Schreibwegs ohne Fingerabdruck bekommt einmal die
Zahlen aus seinem Profilbild, ohne Gesicht einen Vermerk; Reihenfolge und Grenzen im Abschnitt am Ende dieser Datei.
"""
import contextlib
import copy
import io
import json
import math
import os
import shutil
import tempfile
import time

import numpy as np

from core import atomar as _atomar
from core import logbuch as _logbuch
from core.registry import BILD_ENDUNGEN as _BILD_ENDUNGEN
from core.refquelle import altbestand as _alt
from core.refquelle import basis as _b
from core.refquelle import katalog as _katalog
from core.refquelle import kopie as _kopie
from core.refquelle import lesen as _lesen

_log = _logbuch.logger(__name__)

SCHEMA = 1
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SIZE_112 = 112
L2_TOLERANCE = 1e-4          # Formpruefung der Speicherform float32, keine Erkennungs-Latte
SOURCE_KEYS = ("rechenwerk", "herkunft", "geometrie", "datei_weg", "messwerte", "latten", "umfeld")
HERKUNFT_FIELDS = ("ereignis_id", "clip_quelle", "kamera", "ereignis_start", "bildzeit",
                   "bildnummer", "vollbild", "leinwand", "lauf_id", "anker", "herkunftsart",
                   "software_version", "quelle", "gemessen_an", "ausschnitt_name",
                   # E3a-4 (J10): beim Frigate-Import {"person", "datei"} der Gegenstelle; der Import-Abgleich
                   # (sync_refs.diff) liest es ueber Lese-Stufe b
                   "frigate")
FRIGATE_KEYS = ("person", "datei")
HERKUNFT_MUST = ("herkunftsart", "quelle", "gemessen_an", "software_version")
HERKUNFT_CAMERA_MUST = ("ereignis_id", "kamera")
SOURCE_KINDS = ("kamerabild", "datei")
MEASURED_ON = ("cpu_bild", "rechengraph")
FILE_WAY_MUST = ("faktor", "verfahren", "leinwand")
PART_KEYS = ("rechen112", "fingerabdruck", "profil", "profil_endung", "person", "person_fehlt")
# Wiederbelebung (Nachtrag E3a-3, O569 C): ein Satz, der beim Schreiben „schon da" ist und ohne Bindung die
# Statuszeile verworfen traegt (etwa nach dem Raeumen vor einem Nachhol-Neulauf mit denselben 112er-Bytes),
# bekommt die Statuszeile kandidat mit diesem Grund zurueck; geschrieben oder geloescht wird kein Satz.
REVIVED_STATUS = "kandidat"
REVIVED_REASON = "wiedergefunden"


def _numbers(value, n):
    return (isinstance(value, (list, tuple)) and len(value) == n
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
                    for x in value))


def _obj(source, key):
    """-> source[key], wenn es ein Objekt ist, sonst ein leeres (der Typfehler wird extra gemeldet)."""
    value = source.get(key)
    return value if isinstance(value, dict) else {}


def _png_size(data):
    """-> (Breite, Hoehe, Bittiefe, Farbtyp) aus dem IHDR-Kopf oder None."""
    if not isinstance(data, bytes) or len(data) < 26 or not data.startswith(PNG_SIGNATURE):
        return None
    if data[12:16] != b"IHDR":
        return None
    return (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"), data[24], data[25])


def _part_errors(parts, kind):
    if not isinstance(parts, dict):
        return ["parts (object)"]
    errs = [f"parts.{k} (unknown)" for k in parts if k not in PART_KEYS]
    if _png_size(parts.get("rechen112")) != (SIZE_112, SIZE_112, 8, 2):
        errs.append("parts.rechen112 (PNG 112x112, 8 bit, three channels)")
    fp = parts.get("fingerabdruck")
    if not (isinstance(fp, np.ndarray) and fp.dtype == np.float32 and fp.shape == (_b.FINGERPRINT_DIM,)
            and np.all(np.isfinite(fp)) and abs(float(np.linalg.norm(fp)) - 1.0) <= L2_TOLERANCE):
        errs.append(f"parts.fingerabdruck (float32, {_b.FINGERPRINT_DIM} values, L2-normalised)")
    ext = parts.get("profil_endung")
    if not (isinstance(parts.get("profil"), bytes) and parts["profil"]):
        errs.append("parts.profil (bytes)")
    if not (isinstance(ext, str) and ext in _BILD_ENDUNGEN):
        errs.append(f"parts.profil_endung (one of {', '.join(_BILD_ENDUNGEN)})")
    if kind == "kamerabild" and (ext != ".png" or _png_size(parts.get("profil")) is None):
        errs.append("parts.profil (PNG on the camera-image way)")
    if parts.get("person") is None:
        reason = parts.get("person_fehlt")
        if not (isinstance(reason, str) and reason.strip()):
            errs.append("parts.person or parts.person_fehlt (reason)")
    elif _png_size(parts["person"]) is None:
        errs.append("parts.person (PNG)")
    return errs


def _source_errors(source):
    if not isinstance(source, dict):
        return ["source (object)"]
    errs = [f"source.{k} (unknown)" for k in source if k not in SOURCE_KEYS]
    errs += [f"source.{k} (object)" for k in SOURCE_KEYS
             if source.get(k) is not None and not isinstance(source[k], dict)]
    engine, origin, geo = _obj(source, "rechenwerk"), _obj(source, "herkunft"), _obj(source, "geometrie")
    kind = origin.get("quelle")
    errs += [f"rechenwerk.{k}" for k in _b.ENGINE_FIELDS if engine.get(k) is None]
    errs += [f"rechenwerk.{k} (unknown)" for k in engine if k not in _b.ENGINE_FIELDS]
    errs += [f"herkunft.{k}" for k in HERKUNFT_MUST if origin.get(k) is None]
    errs += [f"herkunft.{k} (unknown)" for k in origin if k not in HERKUNFT_FIELDS]
    if kind not in SOURCE_KINDS:
        errs.append(f"herkunft.quelle (one of {', '.join(SOURCE_KINDS)})")
    if origin.get("gemessen_an") not in MEASURED_ON:
        errs.append(f"herkunft.gemessen_an (one of {', '.join(MEASURED_ON)})")
    fr = origin.get("frigate")
    if fr is not None and not (isinstance(fr, dict) and sorted(fr) == sorted(FRIGATE_KEYS)
                               and all(isinstance(fr[k], str) and fr[k] for k in FRIGATE_KEYS)):
        errs.append(f"herkunft.frigate (object with {', '.join(FRIGATE_KEYS)} as text)")
    if kind == "kamerabild":
        errs += [f"herkunft.{k}" for k in HERKUNFT_CAMERA_MUST if origin.get(k) is None]
        if not _numbers(geo.get("versatz"), 2):
            errs.append("geometrie.versatz (two numbers)")
    if not _numbers(geo.get("box"), 4):
        errs.append("geometrie.box (four numbers)")
    points = geo.get("punkte")
    if not (isinstance(points, list) and len(points) == 5 and all(_numbers(x, 2) for x in points)):
        errs.append("geometrie.punkte (five pairs)")
    if kind == "datei":
        way = _obj(source, "datei_weg")
        errs += [f"datei_weg.{k}" for k in FILE_WAY_MUST if way.get(k) is None]
    for name, m in _obj(source, "messwerte").items():
        if not (isinstance(m, dict) and "wert" in m and isinstance(m.get("kennung"), dict) and m["kennung"]):
            errs.append(f"messwerte.{name} (wert and non-empty kennung)")
    if _obj(source, "umfeld") and not isinstance(_obj(source, "umfeld").get("kennung"), dict):
        errs.append("umfeld.kennung (object)")
    return errs


def _npy(vec):
    """-> Bytes der Datei fingerabdruck.npy fuer einen Vektor."""
    buf = io.BytesIO()
    np.save(buf, vec, allow_pickle=False)
    return buf.getvalue()


def _files(parts):
    """-> {Dateiname: Bytes} des Satzes (ohne quelle.json)."""
    files = {_b.FILE_112: parts["rechen112"], _b.FILE_FINGERPRINT: _npy(parts["fingerabdruck"]),
             _b.PROFILE_STEM + parts["profil_endung"]: parts["profil"]}
    if parts.get("person") is not None:
        files[_b.FILE_PERSON] = parts["person"]
    return files


def _document(ref_id, source, parts, files):
    doc = {"schema": SCHEMA, "ref_id": ref_id, "schreibzeit": time.time(),
           "teile": {"rechen112": _b.FILE_112, "fingerabdruck": _b.FILE_FINGERPRINT,
                     "profil": _b.PROFILE_STEM + parts["profil_endung"],
                     "person": _b.FILE_PERSON if parts.get("person") is not None else None},
           "person_fehlt": None if parts.get("person") is not None else parts["person_fehlt"],
           "dateien": {name: _b.sha256(data) for name, data in files.items()}}
    doc.update({k: source[k] for k in SOURCE_KEYS if source.get(k) is not None})
    return doc


def _fsync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _copy_line(p, ref_id, version, doc, npy, source_stat):
    """Die Kopiezeile eines Satzes (Bauplan analysen/bauplan_lesen_drei_dateien.md, Stufe D1 Punkt 3) mit Groesse und
    Aenderungszeit seiner quelle.json (source_stat); der Aufrufer haelt die Sperre.
    -> None; scheitert das Anhaengen: laut abgelehnt (RefquelleError), der Aufrufer bricht seinen Schreibzug ab"""
    if not _kopie.append_locked(p, ref_id, version, doc, npy, source_stat):
        _b.fail(f"reference source: set {ref_id} not written — its line in the reading copy {_b.READ_COPY} could not "
                "be written; the set and the catalog stay as they were")


def _build(p, ref_id, files, doc, version):
    """Den Satz im Hilfsordner aufbauen, seine Kopiezeile mit der Fassung version anhaengen und erst dann durch Umbenennen
    sichtbar machen; scheitert die Kopiezeile, bleibt der Satz unsichtbar (Hilfsordner entfernt) und laut abgelehnt."""
    helper = tempfile.mkdtemp(prefix=f"{_b.HELPER_PREFIX}{ref_id}-", dir=p["base"])
    try:
        for name, data in files.items():
            _atomar.bytes_schreiben(os.path.join(helper, name), data)
        _atomar.json_schreiben(os.path.join(helper, _b.SOURCE_JSON), doc)
        os.chmod(helper, 0o755)               # mkdtemp legt 0700 an; Sicherung und Werkzeuge lesen mit
        _fsync_dir(helper)
        _copy_line(p, ref_id, version, doc, files.get(_b.FILE_FINGERPRINT),
                   os.stat(os.path.join(helper, _b.SOURCE_JSON)))
        os.rename(helper, os.path.join(p["base"], ref_id))
        _fsync_dir(p["base"])
    except BaseException:
        shutil.rmtree(helper, ignore_errors=True)   # nur der eigene, nie sichtbare Hilfsordner
        raise


def _revivable(entry):
    """Darf ein „schon da"-Satz wiederbelebt werden: Statuszeile verworfen, keine Bindung? -> bool"""
    return (entry is not None and entry["status"].get("status") == _b.DISCARDED
            and not entry["bindung"])


def write_set(cfg, parts, source, status, reason=None):
    """Einen Satz schreiben (ganz oder gar nicht) und seine erste Statuszeile in den Katalog;
    -> {"ref_id": str, "neu": bool}; neu falsch heisst "schon da", dann wurde nichts geschrieben,
    ausser der Satz-Ordner lag ohne Katalogzeile da: dann ist die Statuszeile nachgetragen und
    gemeldet (WARNING, Stoerungsliste); oder der Satz in refquelle/ trug ohne Bindung die
    Statuszeile verworfen: dann bekommt er die Statuszeile kandidat mit Grund wiedergefunden, und
    die Rueckgabe traegt zusaetzlich "wiederbelebt": True (Nachtrag E3a-3, O569 C). Steht der Umzug aus oder
    ist er rot (V2, Bauauftrag E4-3), laut abgelehnt (RefquelleError), nichts geschrieben. Ein neuer Satz schreibt
    zuerst seine Zeile der Lese-Kopie, dann wird er sichtbar, dann kommt die Statuszeile, beide mit Fassung
    basis.FIRST_VERSION (Bauplan analysen/bauplan_lesen_drei_dateien.md D1 Punkt 3); scheitert die Kopiezeile, laut
    abgelehnt, und der Satz bleibt unsichtbar."""
    p = _b.paths(cfg)
    if _alt.migration_pending(p):            # V2 (Bauauftrag E4-3): bis der Umzug gruen ist, kein neuer Satz
        _b.fail(f"{_b.MIGRATION_PENDING_TEXT} — set not written")
    kind = _obj(source, "herkunft").get("quelle") if isinstance(source, dict) else None
    errs = _part_errors(parts, kind) + _source_errors(source)
    if status not in _b.STATUS:
        errs.append(f"status (one of {', '.join(_b.STATUS)})")
    if not errs:
        try:
            json.dumps(source, allow_nan=False)
        except (TypeError, ValueError):
            errs.append("source (values not storable as JSON)")
    if errs:
        _b.fail(f"reference source: set not written, missing or invalid: {', '.join(errs)}")
    ref_id = _b.sha256(parts["rechen112"])
    line = _katalog.make_line(ref_id, "status", {"status": status, "grund": reason, _b.VERSION_FIELD: _b.FIRST_VERSION})
    files = _files(parts)
    with _b.locked(p):
        place = _b.set_place(p, ref_id)[1]
        entry = _lesen.catalog_entries(cfg)[1].get(ref_id) if place == _b.PLACE_SOURCE else None
        if place == _b.PLACE_SOURCE and entry is None:
            _katalog.append_locked(p, line)       # Stufe E2N Punkt 3: Satz ohne Katalogzeile
            _b.report(p, ref_id, _b.CATALOG_FILE, "incomplete",
                      f"the set folder had no catalog line; the line of this write was added (status {status})")
            return {"ref_id": ref_id, "neu": False}
        if _revivable(entry):                     # Nachtrag E3a-3, O569 C: Wiederbelebung
            _katalog.append_locked(p, _katalog.make_line(ref_id, "status", {"status": REVIVED_STATUS,
                                                                            "grund": REVIVED_REASON}))
            _log.info(f"reference source: set {ref_id} is already there with status {_b.DISCARDED} — found "
                      f"again, status {REVIVED_STATUS} restored, nothing written")
            return {"ref_id": ref_id, "neu": False, "wiederbelebt": True}
        if place is not None:
            _log.info(f"reference source: set {ref_id} is already there — nothing written")
            return {"ref_id": ref_id, "neu": False}
        _build(p, ref_id, files, _document(ref_id, source, parts, files), _b.FIRST_VERSION)
        _katalog.append_locked(p, line)
    _log.info(f"reference source: set {ref_id} written (status {status})")
    return {"ref_id": ref_id, "neu": True}


# ------------------------------------------------------------------ zweiter Schreibweg (Altbestand, E4-2)
LEGACY_PART_KEYS = ("profil", "profil_endung", "fingerabdruck", "person_fehlt")


def _legacy_bytes_id(parts):
    """-> sha256 der Profildatei, sonst der Fingerabdruck-Bytes (512 float32 little endian, Entscheid 21), sonst None."""
    if isinstance(parts.get("profil"), bytes):
        return _b.sha256(parts["profil"])
    fp = parts.get("fingerabdruck")
    if isinstance(fp, np.ndarray) and fp.dtype == np.float32:
        return _b.sha256(fp.astype("<f4").tobytes())
    return None


def _legacy_part_errors(parts):
    if not isinstance(parts, dict):
        return ["parts (object)"]
    errs = [f"parts.{k} (unknown)" for k in parts if k not in LEGACY_PART_KEYS]
    profil, fp = parts.get("profil"), parts.get("fingerabdruck")
    if profil is not None and not (isinstance(profil, bytes) and profil):
        errs.append("parts.profil (bytes)")
    if profil is not None and parts.get("profil_endung") not in _BILD_ENDUNGEN:
        errs.append(f"parts.profil_endung (one of {', '.join(_BILD_ENDUNGEN)})")
    if fp is not None and not (isinstance(fp, np.ndarray) and fp.dtype == np.float32
                               and fp.shape == (_b.FINGERPRINT_DIM,) and np.all(np.isfinite(fp))):
        errs.append(f"parts.fingerabdruck (float32, {_b.FINGERPRINT_DIM} finite values)")
    if (profil is not None or fp is not None) and not (isinstance(parts.get("person_fehlt"), str)
                                                       and parts["person_fehlt"].strip()):
        errs.append("parts.person_fehlt (reason)")
    return errs


def _legacy_errors(ref_id, parts, source, lines):
    """Die Pruefung des zweiten Schreibwegs (Kopf dieser Datei). -> Liste der Fehler"""
    errs = _legacy_part_errors(parts)
    if not _b.REF_ID_RE.fullmatch(str(ref_id)):
        errs.append("ref_id")
    want = _legacy_bytes_id(parts) if isinstance(parts, dict) else None
    if want is not None and want != ref_id:
        errs.append("ref_id (does not match the bytes of the profile file or the fingerprint, decision 21)")
    engine = _obj(source, "rechenwerk") if isinstance(source, dict) else {}
    if want is not None:
        if engine.get(_b.LEGACY_FIELD) != _b.LEGACY_MARK:
            errs.append(f"rechenwerk.{_b.LEGACY_FIELD} (the legacy mark {_b.LEGACY_MARK})")
        errs += [f"rechenwerk.{k}" for k in _b.ENGINE_FIELDS if engine.get(k) is None]
    if isinstance(source, dict):
        errs += [f"source.{k} (unknown)" for k in source if k not in SOURCE_KEYS]
    if not (isinstance(lines, list) and lines and all(isinstance(x, tuple) and len(x) == 2 for x in lines)
            and lines[-1][0] == "status"):
        errs.append("lines (list of (kind, fields), the status line last)")
        return errs
    # E4-3 (O587 (1)): eine Katalogzeile ohne Satz traegt den Nachtrag basis.NO_SET_THEME, ein Satz nie.
    marked = any(kind == "nachtrag" and isinstance(f, dict) and f.get("thema") == _b.NO_SET_THEME for kind, f in lines)
    has_set = isinstance(parts, dict) and (parts.get("profil") is not None or parts.get("fingerabdruck") is not None)
    if marked == has_set:
        errs.append(f"lines (the nachtrag {_b.NO_SET_THEME} exactly when there is neither profile nor fingerprint)")
    return errs


def _legacy_files(parts):
    """-> {Dateiname: Bytes} der vorhandenen Teile eines Altbestand-Satzes (ohne quelle.json)."""
    files = {}
    if parts.get("fingerabdruck") is not None:
        files[_b.FILE_FINGERPRINT] = _npy(parts["fingerabdruck"])
    if parts.get("profil") is not None:
        files[_b.PROFILE_STEM + parts["profil_endung"]] = parts["profil"]
    return files


def _legacy_document(ref_id, source, parts, files):
    """quelle.json eines Altbestand-Satzes: wie _document, fehlende Teile unter teile als None."""
    doc = _document(ref_id, source, {"profil_endung": parts.get("profil_endung") or "", "person": None,
                                     "person_fehlt": parts["person_fehlt"]}, files)
    doc["teile"] = {part: (name if name in files else None) for part, name in doc["teile"].items()}
    return doc


def write_legacy_set(cfg, ref_id, parts, source, lines, known=None, present=None):
    """Der zweite Schreibweg (Kopf dieser Datei): einen Altbestand-Satz ganz oder gar nicht, dann seine Katalogzeilen,
    die Statuszeile zuletzt; ohne Profilbild und ohne Fingerabdruck nur die Katalogzeilen. lines: [(Art, Felder), ...].
    known (E4-3, O587 (2)): wahlfrei die Menge der ref_ids, die schon eine Statuszeile tragen; dann wird der Katalog
    nicht gelesen (der Aufrufer traegt geschriebene ref_ids nach), ohne known liest der Weg ihn wie bisher.
    present (E4-4c, B3 der Bilanz E4-4b): wahlfrei die Zeilen dieser ref_id, die schon im Katalog stehen, als
    {(Art, Schluessel nach katalog.KEYED oder None): Zahl}; so viele Zeilen je (Art, Schluessel) werden in der
    Reihenfolge von lines uebersprungen (ein abgebrochener Lauf hinterlaesst den Anfang), die Statuszeile nie.
    -> {"ref_id", "neu": bool, "satz": bool}; neu falsch heisst schon da (die Statuszeile liegt), nichts geschrieben."""
    p = _b.paths(cfg)
    errs = _legacy_errors(ref_id, parts, source, lines)
    if not errs:
        try:
            json.dumps(source, allow_nan=False)
        except (TypeError, ValueError):
            errs.append("source (values not storable as JSON)")
    if errs:
        _b.fail(f"reference source: legacy set not written, missing or invalid: {', '.join(errs)}")
    has_set = parts.get("profil") is not None or parts.get("fingerabdruck") is not None
    if has_set:                               # Bauplan analysen/bauplan_lesen_drei_dateien.md D1 Punkt 3: Fassung 1
        lines = lines[:-1] + [(lines[-1][0], {**(lines[-1][1] or {}), _b.VERSION_FIELD: _b.FIRST_VERSION})]
    made = [_katalog.make_line(ref_id, art, fields) for art, fields in lines]
    files = _legacy_files(parts)
    with _b.locked(p):
        if known is not None:
            there = ref_id in known
        else:
            entry = _lesen.catalog_entries(cfg, quiet=True)[1].get(ref_id)
            there = entry is not None and bool(entry["status"])
        if there:
            _log.debug(f"reference source: legacy set {ref_id} is already there — nothing written")
            return {"ref_id": ref_id, "neu": False, "satz": has_set}
        if has_set and _b.set_place(p, ref_id)[0] is None:
            _build(p, ref_id, files, _legacy_document(ref_id, source, parts, files), _b.FIRST_VERSION)
        left, skipped = dict(present or {}), 0
        for line in made[:-1]:
            key = (line["art"], line.get(_katalog.KEYED.get(line["art"])))
            if left.get(key, 0) > 0:          # B3: diese Zeile stand schon da (Anfang eines abgebrochenen Laufs)
                left[key] -= 1
                skipped += 1
                continue
            _katalog.append_locked(p, line)
        _katalog.append_locked(p, made[-1])   # die Statuszeile zuletzt, die Marke je ref_id
    _log.debug(f"reference source: legacy {'set' if has_set else 'catalog entry'} {ref_id} written "
               f"({len(made) - skipped} catalog line(s), {skipped} already there, status {made[-1]['status']})")
    return {"ref_id": ref_id, "neu": True, "satz": has_set}


# ------------------------------------------------------------------ Vervollstaendigung (Fix 0.1.1.013 F5)
# Bauplan analysen/bauplan_fix_0113.md Entscheid 5 und Stufe F5 Punkt 1 (X7, X17), Konzept analysen/konzept_fix_0113.md
# Abschnitt 4.3: ein Satz des Umzugs mit Profilbild ohne Fingerabdruck (Status nicht_ueberfuehrt, Grund
# basis.REASON_NO_FINGERPRINT) bekommt einmal die Zahlen, die das Migrationsskript auf der CPU aus seinem Profilbild
# gerechnet hat (core/rechenschritt.py). Die ref_id bleibt (Entscheid 21 fuer den Altbestand: sha256 der Profildatei).
# Reihenfolge, ganz oder gar nicht: zuerst die Zeile der Lese-Kopie mit der neuen Fassung (Fassung des Eintrags plus 1,
# Bauplan analysen/bauplan_lesen_drei_dateien.md D1 Punkt 3; die neue quelle.json liegt dafuer fertig im Satzordner als
# COMPLETE_STAGING); dann 112er und Fingerabdruck je als Hilfsdatei im Satzordner, dann umbenannt; quelle.json zuletzt
# mit allen Pruefsummen (durch Umbenennen ersetzt); dann das Leeren des Kopf-Speichers fuer diesen Satz; zuletzt die
# Statuszeile referenz mit basis.COMPLETED_REASON und der neuen Fassung. Scheitert die Kopiezeile, ist nichts ersetzt. Ein
# Abbruch vor dem Ersetzen von quelle.json laesst den Satz als „ohne Zahl" lesbar (die neuen Dateien stehen in keiner
# Pruefsumme, die neue Kopiezeile passt nicht zur Fassung des Katalogs); einer danach laesst ihn mit Zahl, aber ohne
# Statuszeile: der naechste Lauf traegt nur die Statuszeile nach, mit einer Kopiezeile aus dem liegenden Satz. Die alten
# Messwerte des Altbestands bleiben als COMPLETED_LEGACY_MEASURES daneben.
COMPLETE_PART_KEYS = ("rechen112", "fingerabdruck")
COMPLETE_SOURCE_KEYS = ("rechenwerk", "herkunft", "geometrie", "datei_weg", "messwerte")
COMPLETED_LEGACY_MEASURES = "altbestand_messwerte"
# Die fertige neue quelle.json im Satzordner, bevor sie die alte ersetzt (Bauplan analysen/bauplan_lesen_drei_dateien.md
# D1 Punkt 3: die Kopiezeile braucht Groesse und Aenderungszeit der Datei, die danach quelle.json heisst); kein Teil des
# Satzes, keine Pruefsumme nennt sie, ein Abbruch kann sie liegen lassen, der naechste Lauf ueberschreibt sie.
COMPLETE_STAGING = f".{_b.SOURCE_JSON}.neu"


def _waiting(entry):
    """Wartet der Katalogeintrag auf die Vervollstaendigung (Status nicht_ueberfuehrt, Grund kein Fingerabdruck)?
    -> bool"""
    st = (entry or {}).get("status") or {}
    return st.get("status") == _b.NOT_TAKEN_OVER and st.get("grund") == _b.REASON_NO_FINGERPRINT


def _completion_errors(parts, update, profile, top):
    """Die Eingangspruefung der Vervollstaendigung: die Pruefung des ersten Schreibwegs fuer 112er und Fingerabdruck
    (mit dem liegenden Profilbild) und fuer Kennung, Herkunft, Geometrie, Datei-Weg und Messwerte; die Kennung ohne die
    Marke des Altbestands. -> Liste der Fehler"""
    if not (isinstance(parts, dict) and sorted(parts) == sorted(COMPLETE_PART_KEYS)):
        return [f"parts (exactly {', '.join(COMPLETE_PART_KEYS)})"]
    if not isinstance(update, dict):
        return ["source (object)"]
    errs = [f"source.{k} (unknown)" for k in update if k not in COMPLETE_SOURCE_KEYS]
    name = (top.get("teile") or {}).get("profil") or ""
    errs += _part_errors(dict(parts, profil=profile, profil_endung=name[len(_b.PROFILE_STEM):],
                              person_fehlt=top.get("person_fehlt")), "datei")
    old = top.get("herkunft") or {}
    check = {k: update[k] for k in COMPLETE_SOURCE_KEYS if update.get(k) is not None}
    check["herkunft"] = {**{k: old[k] for k in HERKUNFT_MUST if k in old}, **_obj(update, "herkunft")}
    errs += _source_errors(check)
    if _obj(update, "rechenwerk").get(_b.LEGACY_FIELD) == _b.LEGACY_MARK:
        errs.append(f"rechenwerk.{_b.LEGACY_FIELD} (a computed set carries no legacy mark)")
    return errs


def _completed_document(top, files, update):
    """quelle.json des vervollstaendigten Satzes: der alte Kopf mit den neuen Teilen und Pruefsummen, neuer Kennung,
    Geometrie, Datei-Weg und Messwerten; die Herkunft ergaenzt, die alten Messwerte unter COMPLETED_LEGACY_MEASURES.
    -> dict"""
    doc = copy.deepcopy(top)
    doc["teile"] = dict(top.get("teile") or {}, rechen112=_b.FILE_112, fingerabdruck=_b.FILE_FINGERPRINT)
    doc["dateien"] = dict(top["dateien"], **{name: _b.sha256(data) for name, data in files.items()})
    doc[COMPLETED_LEGACY_MEASURES] = top.get("messwerte") or {}
    doc.update({k: update[k] for k in ("rechenwerk", "geometrie", "datei_weg", "messwerte")})
    doc["herkunft"] = {**(top.get("herkunft") or {}), **update["herkunft"]}
    return doc


def _profile_bytes(path, top):
    """Das liegende Profilbild des Satzes, geprueft gegen seine Pruefsumme. -> Bytes oder None"""
    name = (top.get("teile") or {}).get("profil")
    try:
        with open(os.path.join(path, name), "rb") as f:
            data = f.read()
    except (OSError, TypeError):
        return None
    return data if _b.sha256(data) == (top.get("dateien") or {}).get(name) else None


def _complete_files(p, ref_id, path, doc, files, version):
    """Die neue quelle.json fertig unter COMPLETE_STAGING, dann die Kopiezeile der neuen Fassung mit ihrer Groesse und
    Aenderungszeit, dann 112er und Fingerabdruck, zuletzt quelle.json durch Umbenennen ersetzen (Kopf dieses Abschnitts);
    der Aufrufer haelt die Sperre. -> None; scheitert die Kopiezeile, laut abgelehnt, der Satz unveraendert"""
    staged = os.path.join(path, COMPLETE_STAGING)
    _atomar.json_schreiben(staged, doc)
    try:
        _copy_line(p, ref_id, version, doc, files[_b.FILE_FINGERPRINT], os.stat(staged))
        for name, data in files.items():
            _atomar.bytes_schreiben(os.path.join(path, name), data)
        os.replace(staged, os.path.join(path, _b.SOURCE_JSON))   # Umbenennen behaelt Groesse und Aenderungszeit
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(staged)
        raise
    _fsync_dir(path)


def _complete_line(p, ref_id, version):
    """Weg „nur Statuszeile": die Kopiezeile der neuen Fassung aus dem liegenden Satz, frisch von der Platte; der Aufrufer
    haelt die Sperre. -> None; ein unlesbarer Satz bekommt keine Zeile (Stoerung, WARNING), ein Schreibfehler: abgelehnt"""
    got = _kopie.disk_line(p, ref_id, _b.PLACE_SOURCE)
    if got is None:
        _log.warning(f"reference source: set {ref_id} has no readable fingerprint or quelle.json — no line in the reading "
                     f"copy {_b.READ_COPY}; readers take the set itself")
        return
    _copy_line(p, ref_id, version, *got)


def complete_set(cfg, ref_id, parts, source_update):
    """Einen Satz ohne Zahl einmal vervollstaendigen (Kopf dieses Abschnitts); parts: rechen112 (PNG-Bytes), fingerabdruck
    (float32, L2); source_update: rechenwerk, herkunft (die Felder, die sich aendern), geometrie, datei_weg, messwerte.
    -> {"ref_id", "vervollstaendigt": bool, "nur_statuszeile": bool}; vervollstaendigt falsch heisst: der Satz wartet
    nicht (schon vollstaendig oder kein Satz ohne Zahl), nichts geschrieben, INFO-Zeile. Steht der Umzug aus, ein
    Pflichtfeld fehlt oder der Satz liegt nicht lesbar in refquelle/: laut abgelehnt (RefquelleError). Die Statuszeile
    traegt die Fassung des Eintrags plus 1, die Zeile der Lese-Kopie davor dieselbe; scheitert die Kopiezeile, laut
    abgelehnt, nichts ersetzt."""
    p = _b.paths(cfg)
    if _alt.migration_pending(p):
        _b.fail(f"{_b.MIGRATION_PENDING_TEXT} — set not completed")
    with _b.locked(p):
        entry = _lesen.catalog_entries(cfg, quiet=True)[1].get(ref_id)
        if not _waiting(entry):
            _log.info(f"reference source: set {ref_id} is not a set without numbers — nothing completed")
            return {"ref_id": ref_id, "vervollstaendigt": False, "nur_statuszeile": False}
        path, place = _b.set_place(p, ref_id)
        top = _read_head(path) if place == _b.PLACE_SOURCE else None
        profile = _profile_bytes(path, top) if top is not None else None
        if profile is None:
            _b.fail(f"reference source: set {ref_id} not completed — no readable set with a matching profile picture "
                    f"in {_b.SOURCE_DIR}/")
        only_line = (top.get("teile") or {}).get("fingerabdruck") is not None
        version = _katalog.version_of(entry) + 1
        if not only_line:
            errs = _completion_errors(parts, source_update, profile, top)
            if not errs:
                try:
                    json.dumps(source_update, allow_nan=False)
                except (TypeError, ValueError):
                    errs.append("source (values not storable as JSON)")
            if errs:
                _b.fail(f"reference source: set {ref_id} not completed, missing or invalid: {', '.join(errs)}")
            files = {_b.FILE_112: parts["rechen112"], _b.FILE_FINGERPRINT: _npy(parts["fingerabdruck"])}
            _complete_files(p, ref_id, path, _completed_document(top, files, source_update), files, version)
        else:
            _complete_line(p, ref_id, version)
        _lesen.heads_clear(cfg, ref_id)
        _katalog.append_locked(p, _katalog.make_line(ref_id, "status", {"status": _b.REFERENCE, "grund":
                                                                        _b.COMPLETED_REASON, _b.VERSION_FIELD: version}))
    what = "status line added, the numbers were already there" if only_line else "numbers written"
    _log.info(f"reference source: set {ref_id} completed ({what}; status {_b.REFERENCE})")
    return {"ref_id": ref_id, "vervollstaendigt": True, "nur_statuszeile": only_line}


def _read_head(path):
    """quelle.json eines liegenden Satzes frisch von der Platte (nicht aus dem Kopf-Speicher). -> dict oder None"""
    try:
        with open(os.path.join(path, _b.SOURCE_JSON), encoding="utf-8") as f:
            top = json.load(f)
    except (OSError, ValueError):
        return None
    return top if isinstance(top, dict) and isinstance(top.get("dateien"), dict) else None


def note_no_face(cfg, ref_id, kennung):
    """Den Vermerk „kein Gesicht" des Rechenschritts an einen Satz ohne Zahl haengen (Nachtrag basis.COMPUTE_THEME mit
    der Kennung des Rechenwerks); die Auswahl computable_sets nimmt ihn fuer dieses Modell nicht wieder.
    -> dict der geschriebenen Katalogzeile; abgelehnt wie katalog.append"""
    line = _katalog.append(cfg, ref_id, "nachtrag", {"thema": _b.COMPUTE_THEME,
                                                     "werte": {"grund": _b.NO_FACE_REASON}, "kennung": kennung})
    _log.info(f"reference source: set {ref_id} — no face found on its profile picture, noted for model "
              f"{(kennung or {}).get('modell')}; it is not computed again for this model")
    return line


NOTE_TEXT_MAX = 200          # so viele Zeichen des Fehlergrunds traegt der Vermerk (Katalogzeile kurz halten)


def note_data_failed(cfg, ref_id, kennung, text):
    """Die Schwester von note_no_face (Stufe F5 Punkt 6, N4): der Satz scheiterte im Rechenschritt an seinen Daten;
    Vermerk mit Thema basis.COMPUTE_THEME, Grund basis.DATA_FAILED_REASON, gekuerztem Fehlergrund und Kennung, die
    Auswahl computable_sets nimmt ihn fuer dieses Modell nicht wieder.
    -> dict der geschriebenen Katalogzeile; abgelehnt wie katalog.append"""
    line = _katalog.append(cfg, ref_id, "nachtrag", {
        "thema": _b.COMPUTE_THEME, "werte": {"grund": _b.DATA_FAILED_REASON, "text": str(text)[:NOTE_TEXT_MAX]},
        "kennung": kennung})
    _log.info(f"reference source: set {ref_id} — its data failed in the compute step, noted for model "
              f"{(kennung or {}).get('modell')}; it is not computed again for this model")
    return line
