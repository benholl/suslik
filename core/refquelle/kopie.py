"""Die Lese-Kopie der Referenz-Quelle: je Satz eine anhaengende Zeile mit Kopf und Fingerabdruck neben dem Katalog.

Teil des Pakets core/refquelle (Kopf dort). HERKUNFT: Bauplan analysen/bauplan_lesen_drei_dateien.md (Fassung 3, Entscheide
E1 bis E12 vom Eigentuemer uebernommen 04.11.2026 13:44:25), Stufe D1 „Kopie schreiben" und Stufe D2 „Leser auf die Kopie,
lauter Rueckfall". Zweck: ein Leser oeffnet fuer Start und Betrieb nur Katalog und diese eine Datei statt zwei Dateien je
Satz.

WER LIEST (D2): lines, ueber die Lese-Stufen in lesen.py. Je Prozess und data_dir ein Index ref_id -> Stelle, Laenge,
Fassung, Groesse und Aenderungszeit der letzten lesbaren Zeile, dazu Dateinummer, Lesestand und die Zeile am Lesestand; ein
Aufruf oeffnet die Datei einmal und liest nur das Neue hinter dem Lesestand, ganz neu bei kuerzerer Datei, anderer
Dateinummer oder anderer Zeile am Lesestand. Was fehlt, eine andere Fassung traegt, den Fingerabdruck nicht traegt, den
sein Kopf ausweist, oder kaputt ist (JSON, Pruefsumme des Fingerabdrucks), liest der Leser aus dem Satz (Rueckfall); state
(copies_state, Block lesekopie in /health des Dienstes) zaehlt die Rueckfaelle dieses Prozesses und nennt den letzten
Fehler als Fehlerart und Grund, ohne Dateipfad (_reason).

EINE ZEILE (JSON ohne Leerzeichen, ein Schreibvorgang, ref_id vorn): ref_id, basis.VERSION_FIELD (die Fassung des Satzes),
kopf (der Inhalt von quelle.json), sha256 (die Pruefsumme von fingerabdruck.npy aus quelle.json, sonst null), npy (die
Bytes von fingerabdruck.npy in Base64, ein Satz ohne Fingerabdruck null), rechenwerk (die Kennung aus dem Kopf), groesse
und mtime_ns (st_size und st_mtime_ns der quelle.json, aus der die Zeile entstand). Es zaehlt allein die letzte lesbare
vollstaendige Zeile je ref_id, und nur, wenn ihre Fassung die des Katalogeintrags ist (katalog.version_of, E1); eine Zeile
ohne Zeilenende zaehlt nicht.

WER SCHREIBT (E4): nur der Schreibweg des Moduls unter basis.locked. satz.write_set, satz.write_legacy_set und
satz.complete_set haengen je Satz eine Zeile an (append_locked), bevor der Satz sichtbar oder ersetzt wird und bevor die
Statuszeile mit derselben Fassung kommt; scheitert das Anhaengen, bricht der Schreibzug ab. papierkorb.trash_sets
verdichtet die Datei im selben Schreibzug (compact_locked). Der Nachtrag fill (copies_fill, im Dienst nach dem Start,
an der Stelle des frueheren heads_warm, Stufe D3) traegt nach, was fehlt oder kaputt ist (seine Pruefrunde prueft jede
gehaltene Zeile wie ein Leser), und legt danach die Koepfe aus der Kopie in den Kopf-Speicher des Dienstes; den Fehler
in state hebt er nur auf, wenn keine kaputte Zeile bleibt. Kein Leser schreibt.

EHRLICHE GRENZEN:
  - Der Kopf ist nur durch sein JSON geschuetzt, der Fingerabdruck durch seine Pruefsumme.
  - Vervollstaendigt eine aeltere Version ohne Kopie einen Satz (Rueckweg), passt die alte Zeile weiter zur Fassung des
    Katalogs; erst die Pruefrunde von fill beim naechsten Dienststart erkennt die geaenderte quelle.json an Groesse und
    Aenderungszeit (os.stat) und schreibt die Zeile neu, ebenso die naechste Verdichtung.
  - Eine Datei, die nach ihrer Aufnahme auf der Platte kaputt geht, merkt die Kopie nicht (E6).
  - Ein Abbruch mitten im Anhaengen hinterlaesst eine halbe Zeile; der naechste Schreiber schliesst sie mit einem
    Zeilenende ab, sie bleibt als unlesbare Zeile liegen, bis die naechste Verdichtung sie streicht.
  - Der Index erkennt eine lesbare Zeile an ihrem Anfang (ref_id, Fassung) und ihrem Ende (Groesse, Aenderungszeit), ohne
    das JSON dazwischen auszuwerten; eine Zeile, die beides traegt und trotzdem kaputt ist, gilt als die letzte ihres
    Satzes, der Leser zaehlt sie als kaputt und liest den Satz, bis der naechste Nachtrag sie ersetzt.
  - Wird die Datei durch eine mit gleicher Dateinummer, mindestens gleicher Laenge und gleicher Zeile am Lesestand ersetzt,
    faellt das dem Index nicht auf (wie beim Katalog, O871).
  - Beim ersten Lesen eines Prozesses ist kein Kopf „ersetzt"; ein Kopf, den der Prozess vorher aus dem Satz las, bleibt
    im Kopf-Speicher, bis eine neue Zeile dieses Satzes kommt.
"""
import base64
import json
import os
import re
import threading
import time

from core import atomar as _atomar
from core import logbuch as _logbuch
from core.refquelle import basis as _b
from core.refquelle import katalog as _katalog
from core.refquelle import lesen as _lesen

_log = _logbuch.logger(__name__)

KEY_REF, KEY_HEAD, KEY_SHA, KEY_NPY = "ref_id", "kopf", "sha256", "npy"
KEY_ENGINE, KEY_SIZE, KEY_MTIME = "rechenwerk", "groesse", "mtime_ns"
FINGERPRINT_PART = "fingerabdruck"         # der Teil des Fingerabdrucks unter teile in quelle.json (satz._document)
# Phasen des Nachtrags in state (D2 Punkt 7): keiner (in diesem Prozess nie gelaufen), laeuft, fertig, rot (Schreibfehler)
FILL_NONE, FILL_RUNNING, FILL_DONE, FILL_RED = "keiner", "laeuft", "fertig", "rot"
_STATE = {}                                # data_dir -> dict nachtrag, fehlend, rueckfaelle, fehler (dieser Prozess)
_STATE_LOCK = threading.Lock()             # das kleine Schloss um _STATE, nie um andere Aufrufe gehalten


_KEEP = object()                           # _note ohne fehler: der letzte Fehler bleibt


def _note(data, rueckfaelle=0, fehler=_KEEP, **fields):
    """Den Zustand der Kopie in diesem Prozess fortschreiben: Rueckfaelle dazuzaehlen, einen Fehler (Text) mit Zeit
    festhalten oder (None) aufheben, ohne fehler bleibt er; dazu die Felder setzen. -> None"""
    with _STATE_LOCK:
        st = _STATE.setdefault(data, {"nachtrag": FILL_NONE, "fehlend": None, "rueckfaelle": 0, "fehler": None})
        st["rueckfaelle"] += rueckfaelle
        if fehler is not _KEEP:
            st["fehler"] = None if fehler is None else {"zeit": round(time.time(), 1), "text": fehler}
        st.update(fields)


def _reason(e):
    """Fehlerart und kurzer Grund ohne Dateipfad fuer Log, Stoerung und /health (Muster umzug.py, ablage.py).
    -> Text"""
    if isinstance(e, OSError):
        return f"{type(e).__name__}: {e.strerror or 'refused'}"
    return f"{type(e).__name__}: {e}"


def state(cfg):
    """Der Zustand der Kopie in diesem Prozess fuer /health (oeffentlich copies_state, D2 Punkt 7), nur aus dem Speicher:
    Zeilen im Index, fehlende Saetze nach dem letzten Nachtrag, Phase des Nachtrags, Rueckfaelle, letzter Fehler.
    -> dict zeilen (None: kein Index), fehlend_nach_nachtrag, nachtrag, rueckfaelle, fehler, rot (nur bei einem Fehler)"""
    data = _b.paths(cfg)["data"]
    with _STATE_LOCK:
        st = dict(_STATE.get(data) or {"nachtrag": FILL_NONE, "fehlend": None, "rueckfaelle": 0, "fehler": None})
    idx = _INDEX.get(data)
    return {"zeilen": len(idx["zeilen"]) if idx is not None else None, "fehlend_nach_nachtrag": st["fehlend"],
            "nachtrag": st["nachtrag"], "rueckfaelle": st["rueckfaelle"], "fehler": st["fehler"],
            "rot": st["fehler"] is not None}


def _encode(ref_id, version, doc, npy, st):
    """Eine Kopiezeile als Bytes, mit Zeilenende. -> bytes; nicht als JSON speicherbar: ValueError oder TypeError"""
    line = {KEY_REF: ref_id, _b.VERSION_FIELD: version, KEY_HEAD: doc,
            KEY_SHA: (doc.get("dateien") or {}).get(_b.FILE_FINGERPRINT) if npy is not None else None,
            KEY_NPY: base64.b64encode(npy).decode("ascii") if npy is not None else None,
            KEY_ENGINE: doc.get("rechenwerk"), KEY_SIZE: st.st_size, KEY_MTIME: st.st_mtime_ns}
    return (json.dumps(line, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")


def append_locked(p, ref_id, version, doc, npy, source_stat):
    """Eine Kopiezeile mit Kopf, Fingerabdruck (wenn da) und Groesse und Aenderungszeit der quelle.json anhaengen; der
    Aufrufer haelt die Sperre. -> True geschrieben, False bei Schreibfehler (ERROR-Zeile und Stoerung)."""
    try:
        data = _encode(ref_id, version, doc, npy, source_stat)
        fd = os.open(p["read_copy"], os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            size = os.fstat(fd).st_size
            if size and os.pread(fd, 1, size - 1) != b"\n":
                data = b"\n" + data               # eine halbe letzte Zeile zuerst abschliessen
            while data:
                data = data[os.write(fd, data):]
            os.fsync(fd)
        finally:
            os.close(fd)
    except (OSError, TypeError, ValueError) as e:
        text = _reason(e)
        _log.error(f"reference source: line of set {ref_id} (version {version}) not written to the reading copy "
                   f"{_b.READ_COPY} — {text}")
        _b.report(p, ref_id, _b.READ_COPY, "write failed", text)
        _note(p["data"], fehler=f"line not written — {text}")
        return False
    _b.clear(p, ref_id, _b.READ_COPY)
    return True


def _parse(raw):
    """Die Felder einer Kopiezeile, die Verdichtung und Nachtrag brauchen.
    -> (ref_id, Fassung, Groesse, Aenderungszeit) oder None, wenn die Zeile nicht lesbar ist"""
    try:
        line = json.loads(raw)
        found = (line[KEY_REF], line[_b.VERSION_FIELD], line[KEY_SIZE], line[KEY_MTIME])
    except (ValueError, KeyError, TypeError):
        return None
    if not (isinstance(found[0], str) and _b.REF_ID_RE.fullmatch(found[0])
            and all(isinstance(x, int) and not isinstance(x, bool) for x in found[1:])):
        return None
    return found


def _last_lines(data):
    """Die letzte lesbare vollstaendige Zeile je ref_id, in der Reihenfolge ihres letzten Auftretens (fuer die
    Verdichtung). -> ({ref_id: (Fassung, Groesse, Aenderungszeit, Zeile)}, Zahl unlesbarer, Zahl ueberholter Zeilen)"""
    found, bad, older = {}, 0, 0
    for raw in data[:data.rfind(b"\n") + 1].splitlines():
        parsed = _parse(raw)
        if parsed is None:
            bad += 1
            continue
        if found.pop(parsed[0], None) is not None:
            older += 1
        found[parsed[0]] = parsed[1:] + (raw,)
    return found, bad, older


def _source_stat(p, ref_id, place=None):
    """os.stat der quelle.json eines Satzes am bekannten Ort, sonst erst in refquelle/, dann im Archiv.
    -> os.stat_result oder None"""
    places = (place,) if place is not None else (_b.PLACE_SOURCE, _b.PLACE_ARCHIVE)
    for where in places:
        try:
            return os.stat(os.path.join(p["base"] if where == _b.PLACE_SOURCE else p["archive"], ref_id,
                                        _b.SOURCE_JSON))
        except OSError:
            continue
    return None


def _matches(st, size, mtime):
    """Bestaetigt os.stat Groesse und Aenderungszeit einer Zeile? -> bool"""
    return st is not None and (st.st_size, st.st_mtime_ns) == (size, mtime)


def compact_locked(p, keep):
    """Die Datei neu, je ref_id aus keep ({ref_id: Fassung des Katalogs}) nur die letzte lesbare Zeile, und nur, wenn ihre
    Fassung passt und os.stat der quelle.json sie bestaetigt; alles andere entfaellt (der Nachtrag schreibt es frisch);
    ueber core/atomar; der Aufrufer haelt die Sperre. Scheitert das, bleibt die alte Datei, ERROR-Zeile.
    -> dict geschrieben, gehalten, gestrichen, gruende, fehler"""
    out = {"geschrieben": False, "gehalten": 0, "gestrichen": 0, "gruende": {}, "fehler": None}
    try:
        with open(p["read_copy"], "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return out
    except OSError as e:
        return _compact_failed(p, out, e)
    found, bad, older = _last_lines(data)
    reasons = {"unlesbar": bad + (1 if data and not data.endswith(b"\n") else 0), "ueberholt": older,
               "nicht_im_katalog": 0, "fassung": 0, "datei": 0}
    kept = []
    for ref_id, (version, size, mtime, raw) in found.items():
        if ref_id not in keep:
            reasons["nicht_im_katalog"] += 1
        elif version != keep[ref_id]:
            reasons["fassung"] += 1
        elif not _matches(_source_stat(p, ref_id), size, mtime):
            reasons["datei"] += 1
        else:
            kept.append(raw)
    out.update(gehalten=len(kept), gestrichen=sum(reasons.values()), gruende=reasons)
    try:
        _atomar.schreiben(p["read_copy"], lambda f: f.write(b"".join(raw + b"\n" for raw in kept)), binaer=True)
    except OSError as e:
        return _compact_failed(p, out, e)
    out["geschrieben"] = True
    _log.info(f"reference source: reading copy compacted, {len(kept)} line(s) kept, {out['gestrichen']} dropped "
              f"({', '.join(f'{k} {v}' for k, v in reasons.items())})")
    return out


def _compact_failed(p, out, e):
    """Die gescheiterte Verdichtung laut machen; die alte Datei bleibt. -> out mit fehler"""
    out["fehler"] = _reason(e)
    _log.error(f"reference source: reading copy {_b.READ_COPY} not compacted — {out['fehler']}; the old file stays")
    _b.report(p, _b.READ_COPY, "verdichtung", "write failed", out["fehler"])
    _note(p["data"], fehler=f"not compacted — {out['fehler']}")
    return out


def disk_line(p, ref_id, place, reading=None):
    """Kopf, Fingerabdruck und os.stat eines Satzes frisch von der Platte (nie aus dem Kopf-Speicher), gegen quelle.json
    geprueft und meldend (Stoerungsliste); reading (lesen._ReadRun oder None) bekommt die Zeiten des Oeffnens beider
    Dateien.
    -> (Kopf, Bytes von fingerabdruck.npy oder None, os.stat_result der quelle.json) oder None, wenn der Satz unlesbar ist"""
    path = os.path.join(p["base"] if place == _b.PLACE_SOURCE else p["archive"], ref_id)
    t0 = time.monotonic()
    try:
        with open(os.path.join(path, _b.SOURCE_JSON), "rb") as f:
            t1 = time.monotonic()
            st = os.fstat(f.fileno())
            raw = f.read()
        if reading is not None:
            reading.add(t1 - t0, time.monotonic() - t1)
        doc = json.loads(raw)
        if not isinstance(doc, dict) or not isinstance(doc.get("dateien"), dict):
            raise ValueError("no file checksums")
    except (OSError, ValueError) as e:
        _b.report(p, ref_id, _b.SOURCE_JSON, "unreadable", _reason(e))
        return None
    _b.clear(p, ref_id, _b.SOURCE_JSON)
    if (doc.get("teile") or {}).get(FINGERPRINT_PART) is None:
        return doc, None, st
    data, problem = _lesen._checked(p, ref_id, path, doc, _b.FILE_FINGERPRINT, reading=reading)
    if problem is None:
        problem = _lesen._parse_fingerprint(p, ref_id, data)[1]
    return (doc, data, st) if problem is None else None


def _held(p):
    """Die gehaltenen Zeilen der Kopie, ohne Sperre gelesen: je ref_id die Zeile, die auch ein Leser nimmt (_scan), mit
    dem Urteil, ob sie heil ist (_intact); dazu die Marke fuer das Nachlesen unter der Sperre.
    -> ({ref_id: (Fassung, Groesse, Aenderungszeit, heil)}, (Dateinummer oder None, Ende der vollstaendigen Zeilen))"""
    try:
        with open(p["read_copy"], "rb") as f:
            ino, data = os.fstat(f.fileno()).st_ino, f.read()
    except FileNotFoundError:
        return {}, (None, 0)
    rows = {}
    stop = _scan(data, 0, 0, rows, None)
    return ({r: (version, size, mtime, _intact(data[pos:pos + n], r, version))
             for r, (pos, n, version, size, mtime) in rows.items()}, (ino, stop))


def _todo(p, entries, held):
    """Die Pruefrunde (je gehaltener Zeile mit passender Fassung ihr Urteil heil und ein os.stat) und die Saetze, die
    nachzutragen sind: erst Matrixzeilen, dann an Unbekannt gebundene, dann der Rest; nur Saetze mit Ort; eine kaputte
    Zeile gilt als fehlend (Codex-Gegenpruefung des Baus, Blocker 1).
    -> (Liste der ref_ids, Zahl der Pruefungen, Zahl der abweichenden Zeilen, Menge der ref_ids mit kaputter Zeile)"""
    todo, checked, differ, broken = [], 0, 0, set()
    for ref_id, entry in entries.items():
        if entry.get("ort") is None:
            continue
        line = held.get(ref_id)
        if line is not None and line[0] == _katalog.version_of(entry):
            checked += 1
            if not line[3]:
                broken.add(ref_id)
            elif _matches(_source_stat(p, ref_id, entry["ort"]), line[1], line[2]):
                continue
            else:
                differ += 1
        todo.append(ref_id)
    rank = {r: 0 if _lesen.in_matrix(entries[r]) else 1 if _lesen.unknown_bound(entries[r]) else 2 for r in todo}
    return sorted(todo, key=lambda r: rank[r]), checked, differ, broken


def _since(p, mark):
    """Die ref_ids der Zeilen, die seit der Marke angehaengt wurden; ist die Datei ersetzt oder kuerzer (Verdichtung), alle
    ihre ref_ids. Der Aufrufer haelt die Sperre. -> (Menge der ref_ids, neue Marke)"""
    try:
        with open(p["read_copy"], "rb") as f:
            st = os.fstat(f.fileno())
            same = st.st_ino == mark[0] and st.st_size >= mark[1]
            if same:
                f.seek(mark[1])
            data = f.read()
    except FileNotFoundError:
        return set(), (None, 0)
    start = mark[1] if same else 0
    whole = data[:data.rfind(b"\n") + 1]
    ids = {parsed[0] for parsed in map(_parse, whole.splitlines()) if parsed is not None}
    return ids, (st.st_ino, start + len(whole))


def _append_batch(cfg, p, batch, mark, out, handled):
    """Ein Paket unter der Sperre anhaengen; ausgelassen wird eine ref_id mit neuer Zeile seit dem Anfang, eine ausserhalb
    des Katalogs und eine, deren Fassung sich seither geaendert hat; handled bekommt jede angehaengte und ausgelassene
    ref_id. -> neue Marke; ein Schreibfehler steht in out"""
    with _b.locked(p):
        seen, mark = _since(p, mark)
        entries = _lesen.catalog_entries(cfg, quiet=True)[1]
        for ref_id, version, (doc, npy, st) in batch:
            entry = entries.get(ref_id)
            if ref_id in seen or entry is None or _katalog.version_of(entry) != version:
                out["uebersprungen"] += 1
                handled.add(ref_id)
                continue
            if not append_locked(p, ref_id, version, doc, npy, st):
                out["fehler"] = f"line of set {ref_id} not written"
                break
            out["angehaengt"] += 1
            handled.add(ref_id)
        return _since(p, mark)[1]


def fill(cfg):
    """Was der Kopie fehlt, aus den Saetzen nachtragen (oeffentlich copies_fill; Bauplan D1 Punkt 5): Pruefrunde per
    os.stat, dann paketweise unter der Sperre; am Ende die Koepfe aller Saetze mit Ort aus der Kopie in den Kopf-Speicher
    (lesen._heads_prefill, ohne Sperre), damit die Seiten sie finden wie frueher nach heads_warm (D3 Punkt 1). Fertig
    (und der Fehler aufgehoben) nur, wenn jede kaputte Zeile ersetzt ist; sonst rot, der Fehler bleibt.
    -> dict gelesen, angehaengt, uebersprungen, unlesbar, geprueft, abweichend, kaputt, dauer_s, fehler"""
    t0 = time.monotonic()
    p = _b.paths(cfg)
    _note(p["data"], nachtrag=FILL_RUNNING)
    entries = _lesen.catalog_entries(cfg)[1]
    held, mark = _held(p)
    todo, checked, differ, broken = _todo(p, entries, held)
    out = {"gelesen": 0, "angehaengt": 0, "uebersprungen": 0, "unlesbar": 0, "geprueft": checked, "abweichend": differ,
           "kaputt": len(broken), "dauer_s": 0.0, "fehler": None}
    handled = set()
    reading = _lesen._ReadRun("reading copy fill")
    for start in range(0, len(todo), _b.FILL_BATCH):
        batch = []
        for done, ref_id in enumerate(todo[start:start + _b.FILL_BATCH], start + 1):
            got = disk_line(p, ref_id, entries[ref_id]["ort"], reading)
            out["gelesen"] += 1
            if got is None:
                out["unlesbar"] += 1
            else:
                batch.append((ref_id, _katalog.version_of(entries[ref_id]), got))
            reading.step(done, len(todo))
        mark = _append_batch(cfg, p, batch, mark, out, handled)
        if out["fehler"] is not None:
            break
    _lesen._heads_prefill(p, _lesen._places_of(_lesen.catalog_entries(cfg)[1], lambda _e: True))   # D3 Punkt 1
    out["dauer_s"] = round(time.monotonic() - t0, 3)
    text = (f"reference source: reading copy filled, {out['angehaengt']} line(s) appended of {len(todo)} missing, "
            f"{checked} checked by stat ({differ} changed, {len(broken)} broken), {out['uebersprungen']} skipped, "
            f"{out['unlesbar']} unreadable, {reading.times()}, {out['dauer_s']} s")
    missing = len(todo) - out["angehaengt"] - out["uebersprungen"]
    left = len(broken - handled)
    if out["fehler"] is not None:
        _log.error(f"{text} — stopped: {out['fehler']}")
        _note(p["data"], fehler=f"fill stopped — {out['fehler']}", nachtrag=FILL_RED, fehlend=missing)
    elif left:
        _log.error(f"{text} — {left} broken line(s) not replaced")
        _note(p["data"], fehler=f"{left} broken line(s) not replaced", nachtrag=FILL_RED, fehlend=missing)
    else:
        _log.info(text)
        _note(p["data"], nachtrag=FILL_DONE, fehlend=missing, fehler=None)
    return out


# ------------------------------------------------------------------ Leseteil (Stufe D2 Punkt 1)
# Eine lesbare Zeile: Anfang und Ende so, wie _encode sie schreibt (ref_id und Fassung vorn, Groesse und Aenderungszeit
# hinten); das JSON dazwischen wertet erst lines fuer die gewuenschten Zeilen aus. Eine halbe Zeile hat dieses Ende nicht.
_FRONT = re.compile(b'\\{"' + re.escape(KEY_REF.encode()) + b'":"([0-9a-f]{64})","'
                    + re.escape(_b.VERSION_FIELD.encode()) + b'":([0-9]+),')
_BACK = re.compile(b',"' + re.escape(KEY_SIZE.encode()) + b'":([0-9]+),"' + re.escape(KEY_MTIME.encode())
                   + b'":([0-9]+)\\}$')
_BACK_SPAN = 96                            # so viele Bytes vor dem Zeilenende traegt das Ende (zwei Zahlen bis 20 Stellen)
_INDEX = {}                                # data_dir -> dict ino, pos, back, digest, zeilen {ref_id: (Stelle, Laenge,
#                                            Fassung, Groesse, Aenderungszeit)}
_INDEX_LOCKS = {}                          # data_dir -> Schloss des Index (das Schloss der Kopie im Bauplan)


def _index_lock(data):
    """Das Schloss des Index fuer ein data_dir, beim ersten Bedarf angelegt. -> threading.Lock"""
    with _STATE_LOCK:
        return _INDEX_LOCKS.setdefault(data, threading.Lock())


def _scan(data, start, base, rows, replaced):
    """Die vollstaendigen Zeilen von data ab start in den Index rows; base ist die Stelle von data in der Datei; jede
    ref_id mit neuer Zeile kommt in replaced (None: nicht sammeln). -> Ende der vollstaendigen Zeilen in data"""
    pos, stop = start, data.rfind(b"\n") + 1
    while pos < stop:
        end = data.index(b"\n", pos)
        front = _FRONT.match(data, pos, end)
        back = _BACK.search(data, max(pos, end - _BACK_SPAN), end) if front else None
        if back is not None:
            ref_id = front.group(1).decode("ascii")
            rows[ref_id] = (base + pos, end - pos, int(front.group(2)), int(back.group(1)), int(back.group(2)))
            if replaced is not None:
                replaced.add(ref_id)
        pos = end + 1
    return max(stop, start)


def _mark(idx, data, base, stop):
    """Lesestand, Laenge und Pruefsumme der Zeile, die dort endet, in den Index. -> None"""
    prev = data.rfind(b"\n", 0, stop - 1) + 1 if stop else 0
    idx.update(pos=base + stop, back=stop - prev, digest=_b.sha256(data[prev:stop]))


def _refresh(f, old):
    """Den Index auf den Stand der offenen Datei f bringen: nur das Neue hinter dem Lesestand, ganz neu bei kuerzerer
    Datei, anderer Dateinummer oder anderer Zeile am Lesestand. -> (Index, Bytes, ihre Stelle in der Datei, ersetzt)"""
    st = os.fstat(f.fileno())
    if old is not None and old["ino"] == st.st_ino and st.st_size >= old["pos"]:
        base = old["pos"] - old["back"]
        f.seek(base)
        data = f.read()
        if _b.sha256(data[:old["back"]]) == old["digest"]:
            replaced = set()
            _mark(old, data, base, _scan(data, old["back"], base, old["zeilen"], replaced))
            return old, data, base, replaced
    f.seek(0)
    data = f.read()
    idx = {"ino": st.st_ino, "zeilen": {}}
    _mark(idx, data, 0, _scan(data, 0, 0, idx["zeilen"], None))
    known = old["zeilen"] if old is not None else {}
    replaced = {r for r, row in idx["zeilen"].items() if r in known and known[r][2:] != row[2:]}
    return idx, data, 0, replaced


def _value(raw, ref_id, version):
    """Eine gewuenschte Zeile ganz auswerten: JSON, ref_id, Fassung, Kopf mit Pruefsummen, Fingerabdruck gegen sha256.
    -> dict kopf, npy (Bytes oder None), rechenwerk; None, wenn die Zeile kaputt ist"""
    try:
        line = json.loads(raw)
        if line[KEY_REF] != ref_id or line[_b.VERSION_FIELD] != version or not isinstance(line[KEY_HEAD], dict) \
                or not isinstance(line[KEY_HEAD].get("dateien"), dict):
            return None
        npy = None if line[KEY_NPY] is None else base64.b64decode(line[KEY_NPY], validate=True)
        if npy is not None and _b.sha256(npy) != line[KEY_SHA]:
            return None
        return {"kopf": line[KEY_HEAD], "npy": npy, "rechenwerk": line[KEY_ENGINE]}
    except (ValueError, KeyError, TypeError):
        return None


def _owes_fingerprint(head):
    """Weist der Kopf einen Fingerabdruck aus (Pruefsumme unter dateien wie lesen._checked, Teil unter teile wie
    disk_line)? Dann muss die Zeile ihn tragen (Codex-Gegenpruefung des Baus, Blocker 2). -> bool"""
    parts = head.get("teile")
    return (head["dateien"].get(_b.FILE_FINGERPRINT) is not None
            or (isinstance(parts, dict) and parts.get(FINGERPRINT_PART) is not None))


def _intact(raw, ref_id, version):
    """Ist eine Zeile heil: auswertbar (_value) und mit dem Fingerabdruck, den ihr Kopf ausweist? -> bool"""
    got = _value(raw, ref_id, version)
    return got is not None and not (got["npy"] is None and _owes_fingerprint(got["kopf"]))


def lines(p, wanted):
    """Die gueltigen Zeilen der gewuenschten Saetze (D2 Punkt 1); wanted ist {ref_id: Fassung des Katalogeintrags}, nur
    die letzte lesbare Zeile je ref_id zaehlt, eine andere Fassung heisst fehlend, ebenso eine Zeile ohne den
    Fingerabdruck, den ihr Kopf ausweist (_owes_fingerprint). Ein Oeffnen je Aufruf; kein Schreiben.
    -> dict gefunden {ref_id: dict kopf, npy, rechenwerk}, fehlend, kaputt (Listen der ref_ids), ersetzt (ref_ids mit
    neuer letzter Zeile seit dem letzten Lesen dieses Prozesses, auch ungewuenschte), datei (False: die Kopie fehlt)"""
    out = {"gefunden": {}, "fehlend": [], "kaputt": [], "ersetzt": set(), "datei": True}
    with _index_lock(p["data"]):
        try:
            f = open(p["read_copy"], "rb")
        except FileNotFoundError:
            out.update(fehlend=list(wanted), datei=False)
            _note(p["data"], rueckfaelle=len(wanted))
            return out
        with f:
            idx, data, base, out["ersetzt"] = _refresh(f, _INDEX.get(p["data"]))
            _INDEX[p["data"]] = idx
            for ref_id, version in wanted.items():
                row = idx["zeilen"].get(ref_id)
                if row is None or row[2] != version:
                    out["fehlend"].append(ref_id)
                    continue
                raw = (data[row[0] - base:row[0] - base + row[1]] if row[0] >= base
                       else os.pread(f.fileno(), row[1], row[0]))
                got = _value(raw, ref_id, version)
                if got is None:
                    out["kaputt"].append(ref_id)
                elif got["npy"] is None and _owes_fingerprint(got["kopf"]):
                    out["fehlend"].append(ref_id)          # ohne den Fingerabdruck, den der Kopf ausweist: Rueckfall
                else:
                    out["gefunden"][ref_id] = got
    _note(p["data"], rueckfaelle=len(out["fehlend"]) + len(out["kaputt"]),
          **({"fehler": f"{len(out['kaputt'])} broken line(s) (JSON or fingerprint checksum)"} if out["kaputt"] else {}))
    return out


def index_clear(p):
    """Den Index dieses Prozesses fuer ein data_dir leeren (lesen.heads_clear ohne ref_id, D2 Punkt 6); das naechste
    lines liest die Datei ganz. -> None"""
    with _index_lock(p["data"]):
        _INDEX.pop(p["data"], None)
