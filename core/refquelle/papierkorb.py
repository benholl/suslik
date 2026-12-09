"""Papierkorb der Referenz-Quelle: nie gewaehlte Saetze nach der Angebotsfrist samt Katalogzeilen verschieben, leeren.

Teil des Pakets core/refquelle (Kopf dort). HERKUNFT: Bauplan analysen/bauplan_datenordner_klein.md (abgenommen vom
Eigentuemer 27.10.2026 17:23:35), Stufe DK1 Punkte 1 bis 5, Bausteine „Papierkorb", „Leeren", „Fristen" und „Nichts
Unlesbares loeschen"; Entscheide 1, 3 und 4. Ersetzt den Verfall expire (bis DK1 in ablage.py, ohne Aufrufer).

AUFBAU: <data_dir>/papierkorb/<JJJJ-MM-TT>/ (Name basis.TRASH_DIR, Tag in Ortszeit des Laufs, trash_dir), im selben
Dateisystem wie die Daten, Verschieben ist ein Umbenennen:
    refquelle/<ref_id>/        verschobene Satzordner, unveraendert
    katalog_entfernt.jsonl     die herausgenommenen Katalogzeilen, Byte fuer Byte
    <name>_entfernt.jsonl      herausgenommene Zeilen anderer Dateien (trash_lines; in DK1 die Anlern-Warteschlange)

AUSWAHL (DK1 Punkt 1, trash_sets): unter der Katalogsperre, frisch gelesen; Status kandidat oder verworfen
(basis.TRASH_STATUS), Zeit der letzten Statuszeile aelter als die Angebotsfrist (core.registry.ANGEBOT_TAGE_WERK), keine
aktive Personenbindung, keine aktive Bindung an eine der lebenden Unbekannt-Gruppen groups, nicht in keep (die Saetze
der Altbestand-Mitglieder im Pool; beides bildet der Aufrufer, das Paket importiert dafuer weder anlernen noch
core/unbekanntpool), nicht im Archiv. Ist der Katalog nicht vollstaendig lesbar (eine Zeile unlesbar oder eine Zeile ohne
Zeilenende), wird nichts ausgewaehlt: laut abgelehnt.

REIHENFOLGE (DK1 Punkt 2; warum so: Zusammenfuehrung der Codex-Pruefung, Befund B1): (a) die Katalogzeilen der Auswahl
an katalog_entfernt.jsonl, synchronisiert; (b) der Katalog ohne sie neu (Hilfsdatei im selben Ordner, synchronisiert,
atomar ersetzt), alle uebrigen Zeilen Byte fuer Byte in ihrer Reihenfolge; (c) die Satzordner verschieben.
VOLLENDUNG (DK1 Punkt 3): steht eine ref_id in einer katalog_entfernt.jsonl, liegt ihr Ordner noch unter refquelle/
und steht sie nicht im Katalog, verschiebt der naechste Lauf den Ordner in den Tag dieser Datei; steht sie wieder im
Katalog (gleicher Bildinhalt, satz.write_set legt neu an), bleibt er. Zeilen nimmt die Vollendung nie heraus.
LEEREN (empty_trash): Tagesordner aelter als die Papierkorbfrist (core.registry.PAPIERKORB_TAGE_WERK) werden ganz
geloescht, ohne Katalogsperre; andere Namen im Papierkorb bleiben.

EHRLICHE GRENZEN:
  - Unter der Sperre wird nur verschoben; wie lange der erste Lauf mit vielen Saetzen sie haelt, misst DK4.
  - Ein Leser mit gemerktem Lesestand liest nach dem Neuschreiben voll (katalog.read_since); ein Austausch mit gleicher
    Laenge und gleicher Zeile am Lesestand faellt nicht auf (offene Liste O871).
  - Der Kopf-Speicher eines Prozesses (lesen.head) haelt quelle.json eines verschobenen Satzes; wird dieselbe ref_id
    spaeter neu angelegt, liest dieser Prozess bis heads_clear die alte Kopie.
  - Eine unlesbare Zeile einer katalog_entfernt.jsonl (Abbruch beim Anhaengen) wird bei der Vollendung uebergangen;
    ihr Katalog wurde dann noch nicht neu geschrieben, es gibt nichts zu vollenden.
"""
import datetime
import json
import os
import shutil
import time

from core import logbuch as _logbuch
from core.registry import ANGEBOT_TAGE_WERK, PAPIERKORB_TAGE_WERK
from core.refquelle import basis as _b
from core.refquelle import katalog as _katalog
from core.refquelle import kopie as _kopie
from core.refquelle import lesen as _lesen
from core.refquelle import satz as _satz

_log = _logbuch.logger(__name__)

DAY_FORMAT = "%Y-%m-%d"
CATALOG_NAME = os.path.splitext(_b.CATALOG_FILE)[0]      # katalog_entfernt.jsonl (trash_lines)
REWRITE_SUFFIX = ".neu"                                   # Hilfsdatei des Neuschreibens neben dem Katalog
OLD_LOCK_SUFFIX = ".lock"                                 # Sperrdatei neben dem frueheren Nutzungsjournal
_UNKNOWN_UID = _katalog.ARTS[_katalog.UNKNOWN_KIND][0][0]


def trash_dir(cfg, now):
    """Der Papierkorb im Datenordner und sein Tagesordner fuer die Zeit now (Ortszeit); legt nichts an.
    -> (Pfad papierkorb/, Pfad papierkorb/<JJJJ-MM-TT>/)"""
    root = os.path.join(_b.paths(cfg)["data"], _b.TRASH_DIR)
    return root, os.path.join(root, time.strftime(DAY_FORMAT, time.localtime(now)))


def _append_synced(path, data):
    """Bytes an eine Datei haengen und synchronisieren. -> None"""
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        while data:
            data = data[os.write(fd, data):]
        os.fsync(fd)
    finally:
        os.close(fd)


def trash_lines(cfg, now, name, lines):
    """Herausgenommene Zeilen einer Datei Byte fuer Byte an <Tagesordner>/<name>_entfernt.jsonl haengen, synchronisiert
    (Baustein „Papierkorb"); lines sind Bytes ohne Zeilenende. -> Pfad der Datei"""
    day = trash_dir(cfg, now)[1]
    os.makedirs(day, exist_ok=True)
    path = os.path.join(day, name + _b.TRASH_LINES_SUFFIX)
    if lines:
        _append_synced(path, b"".join(line + b"\n" for line in lines))
        _satz._fsync_dir(day)
    return path


def trash_old_usage_journal(cfg, now):
    """Das fruehere Nutzungsjournal (basis.OLD_USAGE_JOURNAL) samt Sperrdatei unter seinem Pfad in den Tagesordner legen
    und eine INFO-Zeile mit den Bytes schreiben; liegt keine der beiden, nichts (Bauplan
    analysen/bauplan_weniger_schreiben_d.md Stufe D1 Punkt 6, Muster core/unbekannt_verbraucher.stuecke_raeumen).
    -> dict dateien (Zahl verschoben), bytes (ihre Summe), tag"""
    data, day = _b.paths(cfg)["data"], trash_dir(cfg, now)[1]
    out = {"dateien": 0, "bytes": 0, "tag": os.path.basename(day)}
    for rel in (_b.OLD_USAGE_JOURNAL, _b.OLD_USAGE_JOURNAL + OLD_LOCK_SUFFIX):
        path = os.path.join(data, rel)
        try:
            size = os.path.getsize(path)
        except FileNotFoundError:
            continue
        target = os.path.join(day, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        base, n = target, 1
        while os.path.lexists(target):                  # derselbe Name am selben Tag zweimal: nie ueberschreiben
            n += 1
            target = f"{base}.{n}"
        os.rename(path, target)
        out["dateien"] += 1
        out["bytes"] += size
    if out["dateien"]:
        _log.info(f"data cleanup: old usage journal moved to the trash — {out['dateien']} file(s), {out['bytes']} "
                  f"bytes, day {out['tag']}")
    return out


def _readable(raw):
    """Ist eine Katalogzeile so lesbar, dass katalog.merge sie ohne Stoerung einfuehrt? -> bool"""
    try:
        line = json.loads(raw)
    except ValueError:
        return False
    if not isinstance(line, dict) or not isinstance(line.get("art"), str):
        return False
    art = line["art"]
    return (isinstance(line.get("ref_id"), str) and art in _katalog.ARTS
            and (art not in _katalog.KEYED or isinstance(line.get(_katalog.KEYED[art]), str)))


def _catalog_lines(p):
    """Der Katalog frisch von der Platte, Zeile fuer Zeile (Baustein „Nichts Unlesbares loeschen").
    -> (Bytes, Liste (ref_id, Zeile ohne Zeilenende)); nicht vollstaendig lesbar: laut abgelehnt"""
    data = _katalog.read_bytes(p)
    if not data:
        return data, []
    if not data.endswith(b"\n"):
        _b.fail("reference source: the catalog ends with an incomplete line — nothing moved to the trash "
                "(nothing unreadable is removed)")
    raws = data[:-1].split(b"\n")
    bad = [no for no, raw in enumerate(raws, 1) if not _readable(raw)]
    if bad:
        _b.fail(f"reference source: {len(bad)} catalog line(s) not readable (first line {bad[0]}) — nothing moved to "
                "the trash (nothing unreadable is removed)")
    return data, [(json.loads(raw)["ref_id"], raw) for raw in raws]


def catalog_ref_ids(cfg):
    """Die ref_ids des Katalogs, frisch unter der Katalogsperre mit der Lesekontrolle von _catalog_lines gelesen (DK1 Punkt 6,
    DK2 Punkt 2). -> Menge der ref_ids; eine unlesbare Zeile oder eine Schlusszeile ohne Zeilenende: laut abgelehnt"""
    p = _b.paths(cfg)
    with _b.locked(p):
        return {ref_id for ref_id, _raw in _catalog_lines(p)[1]}


def _chosen(p, entries, now, groups, keep):
    """Die Auswahl nach DK1 Punkt 1 (Kopf dieser Datei, Absatz AUSWAHL). -> sortierte Liste der ref_ids"""
    limit = now - ANGEBOT_TAGE_WERK * _b.DAY_S
    out = []
    for ref_id, entry in entries.items():
        st, bound = entry["status"], entry["bindung"]
        ts = st.get("ts")
        if (st.get("status") not in _b.TRASH_STATUS or isinstance(ts, bool) or not isinstance(ts, (int, float))
                or ts >= limit or ref_id in keep):
            continue
        if bound.get("aktiv") is True and bound.get("person"):
            continue
        if _lesen.unknown_bound(entry) and entry[_katalog.UNKNOWN_KIND][_UNKNOWN_UID] in groups:
            continue
        if _b.set_place(p, ref_id)[1] == _b.PLACE_ARCHIVE:
            continue
        out.append(ref_id)
    return sorted(out)


def _move(path, day, ref_id):
    """Einen Satzordner nach <Tagesordner>/refquelle/ umbenennen; liegt dort schon einer gleichen Namens (derselbe Satz
    am selben Tag zweimal), bekommt der neue einen Zaehler. -> None"""
    folder = os.path.join(day, _b.SOURCE_DIR)
    os.makedirs(folder, exist_ok=True)
    target, n = os.path.join(folder, ref_id), 1
    while os.path.lexists(target):
        n += 1
        target = os.path.join(folder, f"{ref_id}.{n}")
    os.rename(path, target)


def _trashed_days(root):
    """Die ref_ids aller katalog_entfernt.jsonl im Papierkorb mit ihrem (ersten) Tagesordner; unlesbare Zeilen
    uebergangen (Kopf, EHRLICHE GRENZEN). -> {ref_id: Pfad des Tagesordners}"""
    found = {}
    try:
        days = sorted(os.listdir(root))
    except FileNotFoundError:
        return found
    for day in days:
        try:
            f = open(os.path.join(root, day, CATALOG_NAME + _b.TRASH_LINES_SUFFIX), "rb")
        except (FileNotFoundError, NotADirectoryError):
            continue
        with f:
            for raw in f:
                try:
                    ref_id = json.loads(raw)["ref_id"]
                except (ValueError, KeyError, TypeError):
                    continue
                if isinstance(ref_id, str):
                    found.setdefault(ref_id, os.path.join(root, day))
    return found


def _complete_moves(p, root, entries):
    """Die Vollendung nach einem Abbruch (DK1 Punkt 3); der Aufrufer haelt die Sperre. -> sortierte Liste der ref_ids"""
    done = []
    for ref_id, day in sorted(_trashed_days(root).items()):
        if ref_id in entries:
            continue
        path, place = _b.set_place(p, ref_id)
        if place == _b.PLACE_SOURCE:
            _move(path, day, ref_id)
            done.append(ref_id)
    return done


def _rewrite(p, lines):
    """Den Katalog mit genau diesen Zeilen neu schreiben: Hilfsdatei im selben Ordner, synchronisiert, atomar ersetzt;
    der Aufrufer haelt die Sperre. -> None"""
    helper = p["catalog"] + REWRITE_SUFFIX
    fd = os.open(helper, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    try:
        data = b"".join(line + b"\n" for line in lines)
        while data:
            data = data[os.write(fd, data):]
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(helper, p["catalog"])
    _satz._fsync_dir(p["base"])


def trash_sets(cfg, now, groups, keep):
    """Nie gewaehlte Kandidaten und Verworfene nach der Angebotsfrist samt Katalogzeilen in den Papierkorb, vorher die
    Vollendung eines abgebrochenen Laufs (Kopf dieser Datei); groups die Kennungen der lebenden Unbekannt-Gruppen, keep die
    ref_ids, die der Aufrufer schuetzt; now in Sekunden seit 1970. Ein unlesbarer Katalog: laut abgelehnt, nichts bewegt.
    Nach dem Verschieben verdichtet derselbe Schreibzug die Lese-Kopie auf die Saetze, die im Katalog bleiben (Bauplan
    analysen/bauplan_lesen_drei_dateien.md D1 Punkt 4, kopie.compact_locked); scheitert das, bleibt die alte Kopie, und
    das Ergebnis traegt den Fehler.
    -> dict tag, ref_ids (aus dem Katalog genommen), ordner (Satzordner verschoben), zeilen (Katalogzeilen), vollendet,
    lesekopie (Zahlen der Verdichtung nach kopie.compact_locked; None, wenn keine Zeile herausgenommen wurde)"""
    p = _b.paths(cfg)
    groups, keep = frozenset(groups), frozenset(keep)
    root, day = trash_dir(cfg, now)
    with _b.locked(p):
        data, lines = _catalog_lines(p)
        entries = _katalog.merge(p, data)
        done = _complete_moves(p, root, entries)
        chosen = _chosen(p, entries, now, groups, keep)
        out = {"tag": os.path.basename(day), "ref_ids": chosen, "ordner": 0, "zeilen": 0, "vollendet": done,
               "lesekopie": None}
        if chosen:
            gone = set(chosen)
            removed = [raw for ref_id, raw in lines if ref_id in gone]
            trash_lines(cfg, now, CATALOG_NAME, removed)                              # (a)
            _rewrite(p, [raw for ref_id, raw in lines if ref_id not in gone])          # (b)
            for ref_id in chosen:                                                       # (c)
                path, place = _b.set_place(p, ref_id)
                if place == _b.PLACE_SOURCE:
                    _move(path, day, ref_id)
                    out["ordner"] += 1
            out["zeilen"] = len(removed)
            if removed:                                                                 # D1 Punkt 4
                out["lesekopie"] = _kopie.compact_locked(p, {ref_id: _katalog.version_of(entry)
                                                             for ref_id, entry in entries.items() if ref_id not in gone})
        if out["ordner"] or done:
            _satz._fsync_dir(p["base"])
    return out


def empty_trash(cfg, now):
    """Tagesordner des Papierkorbs, die aelter als die Papierkorbfrist sind, ganz loeschen; ohne Katalogsperre
    (Baustein „Leeren", Entscheid 4). -> dict geleert (Liste der Tage), behalten (Zahl), fremd (Zahl anderer Namen)"""
    root = trash_dir(cfg, now)[0]
    today = datetime.date.fromtimestamp(now)
    out = {"geleert": [], "behalten": 0, "fremd": 0}
    try:
        names = sorted(os.listdir(root))
    except FileNotFoundError:
        return out
    for name in names:
        path = os.path.join(root, name)
        try:
            day = datetime.datetime.strptime(name, DAY_FORMAT).date()
        except ValueError:
            day = None
        if day is None or day.strftime(DAY_FORMAT) != name or not os.path.isdir(path):
            out["fremd"] += 1
        elif (today - day).days > PAPIERKORB_TAGE_WERK:
            shutil.rmtree(path)
            out["geleert"].append(name)
        else:
            out["behalten"] += 1
    return out
