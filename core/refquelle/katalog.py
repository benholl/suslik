"""Der Katalog der Referenz-Quelle: anhaengende Zeilen je ref_id, Sperre, Stand-Kennung, Zusammenfuehren.

Teil des Pakets core/refquelle (Kopf dort). Bauplan analysen/bauplan_refquelle_einbau.md,
Entscheide 10, 19, I1, I2, I9.

EINE ZEILE (JSON, ein Schreibvorgang, nie eine Teilzeile): ts (vom Modul), ref_id, art und die
Felder der Art aus ARTS. Die Arten:
  bindung   person, aktiv (wahr oder falsch); dazu alter_dateiname (I9), grund
  status    status (einer aus basis.STATUS); dazu grund und basis.VERSION_FIELD (fassung, ganze Zahl ab 1: die Fassung
            des Satzes, die der Schreibweg mit dem Satz schreibt, Bauplan analysen/bauplan_lesen_drei_dateien.md E1)
  urteil    thema, werte, kennung   (QS-Urteil; je thema gilt die letzte Zeile)
  nachtrag  thema, werte, kennung   (Mess-Nachtrag; je thema gilt die letzte Zeile)
  export    merker; dazu werte      (Export-Merker; je merker gilt die letzte Zeile)
  unbekannt uid, aktiv (wahr oder falsch); dazu grund (Bindung an eine Unbekannt-Identitaet, Bauplan
            analysen/bauplan_verbraucher_unbekannt.md Entscheid 10, W4: Loesen ist eine Zeile mit aktiv falsch)
Die letzte Zeile je ref_id und Feld gilt: bindung, status und unbekannt werden Feld fuer Feld ueberschrieben,
urteil, nachtrag und export je thema oder merker ebenso. Eine Statuszeile ohne fassung laesst deshalb die bisherige Fassung
des Eintrags stehen; ein Eintrag ohne Fassung gilt als basis.FIRST_VERSION (version_of).

STAND-KENNUNG (I2): Laenge der vollstaendigen Zeilen in Byte und Pruefsumme der letzten Zeile.
Jede angehaengte Zeile aendert sie; ein Leser erkennt so eine Aenderung, ohne Dateilisten zu
vergleichen. Eine Zeile ohne Zeilenende (ein Schreiber ist gerade dabei) zaehlt noch nicht.

LESESTAND (Bauplan analysen/bauplan_feldtempo.md, T-E2 und T-E3): eine Stand-Kennung dient als Lesestand;
read_since liest nur die vollstaendigen Zeilen dahinter und prueft dabei, ob der Katalog bis dorthin noch derselbe
ist, merge fuehrt sie mit Anfangsstand und Zeilennummer in einen bestehenden Stand ein.
"""
import json
import os
import re
import time

from core.registry import PERSON_RE as _PERSON_RE
from core.refquelle import altbestand as _alt
from core.refquelle import basis as _b

UNKNOWN_KIND = "unbekannt"                   # die Art der Bindung an eine Unbekannt-Identitaet (Stufe V1a Punkt 1)
ARTS = {
    "bindung": (("person", "aktiv"), ("alter_dateiname", "grund")),
    "status": (("status",), ("grund", _b.VERSION_FIELD)),
    "urteil": (("thema", "werte", "kennung"), ()),
    "nachtrag": (("thema", "werte", "kennung"), ()),
    "export": (("merker",), ("werte",)),
    UNKNOWN_KIND: (("uid", "aktiv"), ("grund",)),
}
KEYED = {"urteil": "thema", "nachtrag": "thema", "export": "merker"}
_TAIL_BLOCK = 4096


def _person_ok(name):
    """Personenname als Ordnername tauglich: Muster der Registry, kein fuehrender Punkt, nicht
    reserviert (I15)."""
    from core.umbenennen import RESERVIERT               # noqa: PLC0415  spaet: E3 baut umbenennen um
    return (isinstance(name, str) and re.fullmatch(_PERSON_RE, name) is not None
            and not name.startswith(".") and name not in RESERVIERT)


def _field_errors(art, fields):
    must, may = ARTS[art]
    errs = [f"{art}.{k}" for k in must if fields.get(k) is None]
    errs += [f"{art}.{k} (unknown field)" for k in fields if k not in must + may]
    if art == "bindung":
        if not _person_ok(fields.get("person")):
            errs.append("bindung.person (not a valid person name)")
        if not isinstance(fields.get("aktiv"), bool):
            errs.append("bindung.aktiv (true or false)")
    if art == UNKNOWN_KIND and not isinstance(fields.get(ARTS[art][0][1]), bool):
        errs.append(f"{art}.{ARTS[art][0][1]} (true or false)")
    if art == "status" and fields.get("status") not in _b.STATUS:
        errs.append(f"status.status (one of {', '.join(_b.STATUS)})")
    version = fields.get(_b.VERSION_FIELD)
    if art == "status" and version is not None and not (isinstance(version, int) and not isinstance(version, bool)
                                                        and version >= _b.FIRST_VERSION):
        errs.append(f"status.{_b.VERSION_FIELD} (whole number from {_b.FIRST_VERSION})")
    if art in ("urteil", "nachtrag"):
        if not isinstance(fields.get("werte"), dict):
            errs.append(f"{art}.werte (object)")
        if not (isinstance(fields.get("kennung"), dict) and fields.get("kennung")):
            errs.append(f"{art}.kennung (non-empty object)")
    for k in ("grund", "alter_dateiname", "thema", "merker", ARTS[UNKNOWN_KIND][0][0]):
        if fields.get(k) is not None and not (isinstance(fields[k], str) and fields[k].strip()):
            errs.append(f"{art}.{k} (text)")
    return errs


def make_line(ref_id, art, fields):
    """Eine Katalogzeile bauen und pruefen; leere Kann-Felder fallen weg.
    -> dict der Zeile; Pflichtfeld fehlt oder ist falsch: laut abgelehnt."""
    if art not in ARTS:
        _b.fail(f"reference source: catalog kind '{art}' is unknown ({', '.join(ARTS)})")
    fields = {k: v for k, v in (fields or {}).items() if v is not None}
    errs = [] if _b.REF_ID_RE.fullmatch(str(ref_id)) else ["ref_id"]
    errs += _field_errors(art, fields)
    line = {"ts": time.time(), "ref_id": ref_id, "art": art, **fields}
    try:
        json.dumps(line, allow_nan=False)
    except (TypeError, ValueError):
        errs.append("values not storable as JSON")
    if errs:
        _b.fail(f"reference source: catalog line not written, missing or invalid: {', '.join(errs)}")
    return line


def append_locked(p, line):
    """Eine fertige Zeile anhaengen; der Aufrufer haelt die Sperre (basis.locked).
    -> None; Schreibfehler werden weitergeworfen."""
    data = (json.dumps(line, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    fd = os.open(p["catalog"], os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        while data:
            data = data[os.write(fd, data):]
        os.fsync(fd)
    finally:
        os.close(fd)


def append(cfg, ref_id, art, fields):
    """Eine Zeile an den Katalog haengen, unter der Sperre; nur fuer einen Satz, den es gibt. Steht der Umzug aus
    oder ist er rot (V2, Bauauftrag E4-3), laut abgelehnt; der Umzug selbst schreibt ueber append_locked.
    -> dict der geschriebenen Zeile."""
    p = _b.paths(cfg)
    if _alt.migration_pending(p):
        _b.fail(f"{_b.MIGRATION_PENDING_TEXT} — catalog line not written")
    line = make_line(ref_id, art, fields)
    with _b.locked(p):
        if _b.set_place(p, ref_id)[0] is None:
            _b.fail(f"reference source: catalog line not written — no set {ref_id}")
        append_locked(p, line)
    return line


def _last_line(buf):
    """-> (Ende der letzten vollstaendigen Zeile oder -1, ihr Inhalt ohne Zeilenende)."""
    end = buf.rfind(b"\n")
    if end < 0:
        return -1, b""
    return end, buf[buf.rfind(b"\n", 0, end) + 1:end]


def state_of(data):
    """Stand-Kennung aus dem ganzen Inhalt des Katalogs (dieselbe Rechnung wie state_id).
    -> Text '<Byte der vollstaendigen Zeilen>:<Pruefsumme der letzten Zeile>'."""
    end, last = _last_line(data)
    return f"{end + 1}:{_b.sha256(last)[:16]}"


def state_id(cfg):
    """Stand-Kennung des Katalogs (I2), gelesen vom Dateiende her, ohne den ganzen Katalog.
    -> Text '<Byte der vollstaendigen Zeilen>:<Pruefsumme der letzten Zeile>'."""
    try:
        f = open(_b.paths(cfg)["catalog"], "rb")
    except FileNotFoundError:
        return state_of(b"")
    with f:
        pos, tail = os.fstat(f.fileno()).st_size, b""
        while pos > 0:
            end = tail.rfind(b"\n")
            if end > 0 and tail.rfind(b"\n", 0, end) >= 0:
                break
            step = min(_TAIL_BLOCK, pos)
            pos -= step
            f.seek(pos)
            tail = f.read(step) + tail
    end, last = _last_line(tail)
    return f"{pos + end + 1 if end >= 0 else 0}:{_b.sha256(last)[:16]}"


def _line_ending_at(f, pos):
    """Die Zeile, deren Zeilenende das Byte vor pos ist, vom offenen Katalog f rueckwaerts gelesen.
    -> ihr Inhalt ohne Zeilenende; bei pos 0 b""; None, wenn dort kein Zeilenende steht"""
    if pos == 0:
        return b""
    start, buf = pos, b""
    while start > 0:
        step = min(_TAIL_BLOCK, start)
        start -= step
        f.seek(start)
        buf = f.read(step) + buf
        if not buf.endswith(b"\n"):
            return None
        if buf.rfind(b"\n", 0, len(buf) - 1) >= 0:
            break
    return buf[buf.rfind(b"\n", 0, len(buf) - 1) + 1:-1]


def read_since(p, state):
    """Die neuen vollstaendigen Zeilen hinter einem Lesestand (Bauplan analysen/bauplan_feldtempo.md T-E3); state ist
    eine Stand-Kennung in der Form von state_id. Ungueltig ist der Lesestand, wenn der Katalog kuerzer ist oder die
    Zeile, die am Lesestand endet, eine andere Pruefsumme hat; eine Zeile ohne Zeilenende zaehlt noch nicht. Ehrliche
    Grenze wie bei state_id: ein Austausch mit gleicher Laenge bis zum Lesestand und gleicher Zeile dort faellt nicht auf.
    -> (neuer Lesestand, Bytes der neuen vollstaendigen Zeilen) oder None (Lesestand ungueltig)"""
    pos_text, _sep, _digest = str(state).partition(":")
    if not pos_text.isdecimal():
        return None
    pos = int(pos_text)
    try:
        f = open(p["catalog"], "rb")
    except FileNotFoundError:
        return (state, b"") if state == state_of(b"") else None
    with f:
        if os.fstat(f.fileno()).st_size < pos:
            return None
        before = _line_ending_at(f, pos)
        if before is None or f"{pos}:{_b.sha256(before)[:16]}" != state:
            return None
        f.seek(pos)
        rest = f.read()
    new = rest[:rest.rfind(b"\n") + 1]
    if not new:
        return state, b""
    return f"{pos + len(new)}:{_b.sha256(_last_line(new)[1])[:16]}", new


def read_bytes(p):
    """Den Katalog als Bytes lesen; fehlt er, ist er leer (frische Anlage).
    -> bytes."""
    try:
        with open(p["catalog"], "rb") as f:
            return f.read()
    except FileNotFoundError:
        return b""


def version_of(entry):
    """Die Fassung eines Katalogeintrags (Bauplan analysen/bauplan_lesen_drei_dateien.md E1): das Feld der letzten
    Statuszeile, die es trug. -> int; ohne Eintrag, ohne Statuszeile oder ohne das Feld basis.FIRST_VERSION"""
    version = ((entry or {}).get("status") or {}).get(_b.VERSION_FIELD)
    if isinstance(version, int) and not isinstance(version, bool) and version >= _b.FIRST_VERSION:
        return version
    return _b.FIRST_VERSION


def _new_entry(ref_id):
    return {"ref_id": ref_id, "bindung": {}, "status": {}, "urteil": {}, "nachtrag": {}, "export": {}, UNKNOWN_KIND: {}}


def _whole_lines(data):
    """Die vollstaendigen Zeilen eines Katalog-Inhalts; eine Zeile ohne Zeilenende zaehlt noch nicht.
    -> Liste der Zeilen (bytes, ohne Zeilenende)"""
    return data[:data.rfind(b"\n") + 1].splitlines()


def line_count(data):
    """Die Zahl der vollstaendigen Zeilen eines Katalog-Inhalts, gezaehlt wie in merge (Bauplan
    analysen/bauplan_feldtempo.md T-E2: Zeilennummer fuer das Einfuehren ab einem Lesestand). -> int"""
    return len(_whole_lines(data))


def line_ids(data):
    """Die ref_ids der lesbaren vollstaendigen Zeilen eines Katalog-Inhalts (Bauplan analysen/bauplan_feldtempo.md
    T-E1: welche Eintraege neue Zeilen beruehren); eine unlesbare Zeile zaehlt nicht, merge meldet sie. Wie in merge
    zaehlt jede Kennung, die als Schluessel taugt, auch eine, die kein Text ist (Nachbesserung PK1b nach der
    Codex-Gegenpruefung Runde 1, Blocker 1: sonst fuehrte merge einen Eintrag ein, den die Fortschreibung weder kopiert
    noch prueft). -> Menge der ref_ids"""
    ids = set()
    for raw in _whole_lines(data):
        try:
            ids.add(json.loads(raw)["ref_id"])
        except (ValueError, KeyError, TypeError):
            continue
    return ids


def merge(p, data, entries=None, first=1):
    """Die vollstaendigen Zeilen je ref_id zusammenfuehren (letzte Zeile je Feld gilt); eine unlesbare Zeile ist eine
    Stoerung mit ihrer Zeilennummer. Bauplan analysen/bauplan_feldtempo.md T-E2: entries ist der Anfangsstand (ohne:
    leer) und wird fortgeschrieben, first die Nummer der ersten Zeile in data; so fuehrt merge die neuen Zeilen ab einem
    Lesestand mit denselben Schluesseln und Stoerungen ein wie ein volles Lesen. Das Feld fassung einer Statuszeile
    (Bauplan analysen/bauplan_lesen_drei_dateien.md, Stufe D1 Punkt 1) fuehrt merge wie die anderen Statusfelder: eine
    Statuszeile ohne das Feld behaelt die bisherige Fassung des Eintrags (version_of).
    -> {ref_id: Eintrag} (entries, wenn gegeben)"""
    entries = {} if entries is None else entries
    for no, raw in enumerate(_whole_lines(data), first):
        try:
            line = json.loads(raw)
            ref_id, art = line["ref_id"], line["art"]
            fields = {k: v for k, v in line.items() if k not in ("ref_id", "art")}
            entry = entries.setdefault(ref_id, _new_entry(ref_id))
            if art in KEYED:
                entry[art].setdefault(fields[KEYED[art]], {}).update(fields)
            elif art in ARTS:
                entry[art].update(fields)
            else:
                raise KeyError(art)
        except (ValueError, KeyError, TypeError, AttributeError):
            _b.report(p, _b.CATALOG_FILE, f"line {no}", "unreadable",
                      "catalog line is not readable and is skipped")
    return entries


def unknown_bind(cfg, ref_ids, uid):
    """Saetze an die Unbekannt-Identitaet uid binden (Bauplan analysen/bauplan_verbraucher_unbekannt.md Entscheid 10):
    je ref_id eine Zeile der Art unbekannt mit aktiv wahr, alle unter EINER Sperre.
    -> Zahl der Zeilen; ein Satz, den es nicht gibt, ein leerer uid oder ein ausstehender Umzug: laut abgelehnt, nichts
    geschrieben"""
    fields = dict(zip(ARTS[UNKNOWN_KIND][0], (uid, True)))
    return append_kind(cfg, [(ref_id, fields) for ref_id in dict.fromkeys(ref_ids)], UNKNOWN_KIND)


def append_kind(cfg, pairs, art):
    """Mehrere Zeilen einer Art an den Katalog haengen, erst alle pruefen, dann unter EINER Sperre; nur fuer Saetze, die
    es gibt, und nicht bei ausstehendem Umzug (wie append). -> Zahl der Zeilen"""
    p = _b.paths(cfg)
    if _alt.migration_pending(p):
        _b.fail(f"{_b.MIGRATION_PENDING_TEXT} — catalog line not written")
    lines = [make_line(ref_id, art, fields) for ref_id, fields in pairs]
    with _b.locked(p):
        missing = [line["ref_id"] for line in lines if _b.set_place(p, line["ref_id"])[0] is None]
        if missing:
            _b.fail(f"reference source: catalog lines not written — no set {', '.join(missing[:3])}")
        for line in lines:
            append_locked(p, line)
    return len(lines)
