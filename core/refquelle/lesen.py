"""Die fuenf Lese-Stufen der Referenz-Quelle mit Pruefung von Pruefsummen und Kennungen.

Teil des Pakets core/refquelle (Kopf dort). Bauplan analysen/bauplan_refquelle_einbau.md, Stufe E2
Punkt 3, Entscheid 20, I13:
  a  read_matrix   alle Fingerabdruecke der Saetze mit Status referenz oder altbestand und aktiver
                   Bindung als float32-Matrix mit Personennamen, ref_id, Kennungen, Stand-Kennung;
                   mit Filter nach Status und Lauf-ID die Saetze eines Laufs (J1, Stufe E3a-1c);
                   liest den Katalog und Kopf, Fingerabdruck und Kennung je Satz aus der Lese-Kopie
                   (kopie.lines, Bauplan analysen/bauplan_lesen_drei_dateien.md D2), nie eine Bilddatei;
                   ein Satz ohne gueltige Zeile (fehlt, andere Fassung, kaputt) kommt laut aus quelle.json
                   und fingerabdruck.npy seines Ordners (Rueckfall, gezaehlt als aus_saetzen, WARNING). Steht
                   der Umzug aus oder ist er rot (V2, E4-3), liefert sie ohne Filter laut die Matrix des
                   Alt-Lesers in derselben Form (umzug.legacy_matrix_rows).
  b  read_catalog  der Katalog je ref_id, zusammengefuehrt, mit den Herkunftsfeldern des Satzes (dazu seit
                   E3b-2b Messwerte, Box und Pruefsummen der Teile aus quelle.json);
                   die Satz-Koepfe haelt das Modul im Speicher (eine neue Fassung des Satzes nimmt den alten
                   Kopf heraus: heads_clear im Schreibzug, ersetzte Zeilen der Kopie in _copy_read), der
                   Katalog wird bei neuer Stand-Kennung fortgeschrieben: nur die neuen Zeilen gelesen, nur
                   die von ihnen beruehrten Eintraege neu gebildet und deren Ordner geprueft; ein meldender
                   Leser prueft dazu meldend nur die Eintraege, die seit dem letzten meldenden Pruefen nur
                   still geprueft wurden („offen meldend"); voll gelesen nur aus den Gruenden in
                   catalog_entries (Bauplan analysen/bauplan_perf_katalog.md, Stufen PK1 und PK1b). Dazu je
                   Person die ref_ids ihrer aktiven Referenzen (dieselbe Auswahl wie Stufe a), juengste
                   Bindung zuerst (E3b-2a). Seit Bauplan analysen/bauplan_startlesung.md Stufe S2 kennt
                   catalog_entries je Satz nur den Ort: das volle Lesen nimmt ihn aus zwei Ordnerlisten
                   (basis.set_folders), das Fortschreiben je beruehrtem Eintrag ueber basis.set_place. Die Koepfe
                   kommen seit Bauplan analysen/bauplan_lesen_drei_dateien.md D2 aus der Lese-Kopie
                   (_heads_prefill), nur ein Satz ohne gueltige Zeile oeffnet seine quelle.json (Rueckfall, laut).
                   Die Kopie fuellt der Dienst nach dem Start (kopie.fill, oeffentlich copies_fill: Nachtrag aus
                   den Saetzen mit Pruefrunde per os.stat, danach die Koepfe aus der Kopie in den Speicher);
                   eine Prueflesung aller Saetze je Start gibt es nicht mehr (D3, E6). Geprueft wird eine
                   quelle.json beim Aufnehmen in die Kopie (einmal je Satz) und von jedem meldenden Leser, der
                   sie im Rueckfall oeffnet; geht sie nach der Aufnahme kaputt, merkt das kein Leser der Kopie.
  c  read_set      ein Satz vollstaendig.
  d  read_image    eine Bilddatei einzeln (rechen112, profil oder person).
  e  persons_view  je Person die ref_ids ihrer aktiven Referenzen (dieselbe Auswahl wie Stufe b, Feld personen),
                   einmal je Referenz-Stand gebildet und ohne Kopie geteilt (Bauplan analysen/bauplan_namensliste.md,
                   Stufe N1; Kopf des Abschnitts dort).
Ein Satz ist nur sichtbar, wenn der Katalog ihn kennt UND sein Ordner unter genau seinem Namen
liegt; ein Hilfsordner (fuehrender Punkt) ist nie ein Satz.

PRUEFEN BEIM LESEN: jede gelesene Datei gegen ihre Pruefsumme in quelle.json; die
Rechenwerk-Kennung des Satzes gegen die des laufenden Rechenwerks (Stufe a und c, wenn der Aufrufer
sie gibt) ueber die Vergleichsfelder basis.ENGINE_COMPARED, auch die Pruefsumme der Modelldatei;
batch und image_variante zaehlen nicht (Stufe E2N Punkt 2). Drei Zustaende je Satz (Stufe E2N
Punkt 1): gleich, altbestand (die Marke basis.LEGACY_MARK, keine Stoerung, nur gezaehlt) und
fremd. Fehlt etwas, stimmt eine Pruefsumme nicht oder ist die Kennung fremd: Stoerung
(basis.report, WARNING-Zeile, Liste fuer /health) und eine Markierung im Ergebnis. Ein kaputter
Fingerabdruck kommt nicht in die Matrix, sondern in die Liste ausgelassen; ein Satz mit fremder
Kennung kommt hinein und ist markiert. Stufe a und b zaehlen dazu liegengebliebene Hilfsordner
und melden sie, ohne sie anzufassen (Stufe E2N Punkt 3).

LESEN OHNE ZUSTANDSURTEIL (J11, Bauauftrag E3b-1b): Leser ausserhalb des Worker-Dienstes haben kein
Rechenwerk, das Saetze schreibt. Sie rufen read_matrix mit engine None: dieselben Zeilen mit Kennungen,
Zustand STATE_UNCHECKED, und es wird keine Stoerung geschrieben oder aufgehoben (auch nicht beim
Zusammenfuehren des Katalogs, bei Pruefsummen und Hilfsordnern; ein kaputter Fingerabdruck bleibt
trotzdem draussen und steht in ausgelassen). model_sieve siebt mit einer Kennung, die nur den
Modellnamen traegt ({"modell": Name}), allein nach dem Namen. person_matrices ist der eine Lese-Weg
dieser Leser: beides zusammen, je Person gruppiert. Allein der Worker-Dienst urteilt mit seiner
Rechenwerk-Kennung ueber den Zustand und schreibt die Stoerungsliste.
"""
import copy
import inspect
import io
import json
import os
import statistics
import threading
import time
import types

import numpy as np

from core import logbuch as _logbuch
from core.refquelle import altbestand as _alt
from core.refquelle import basis as _b
from core.refquelle import katalog as _katalog
from core.refquelle import kopie as _kopie

_log = _logbuch.logger(__name__)
IMAGE_PARTS = ("rechen112", "profil", "person")
_HEADS = {}          # (data_dir, Ort, ref_id) -> Inhalt von quelle.json
# data_dir -> (Stand-Kennung, Eintraege, offen meldend, Zahl der vollstaendigen Zeilen, die Pruefung fand Saetze, deren
# Ordner unerwartet fehlt); ein Datensatz wird nie veraendert (PK1). „Offen meldend"
# (PK1b Punkt 1): die ref_ids, die seit dem letzten vollstaendig meldend geprueften Stand nur still geprueft wurden, als
# frozenset (leer: vollstaendig meldend geprueft), oder _OPEN_ALL nach einem stillen vollen Lesen
_CATALOGS = {}
_OPEN_ALL = None     # „offen meldend" umfasst alle Eintraege (PK1b Punkt 1)
_CATALOG_GEN = {}    # data_dir -> Generation des gemerkten Katalogs; heads_clear zaehlt sie hoch (PK1 Punkt 3)
_RLOCK = threading.Lock()
_BUILDS = {}         # data_dir -> [Schloss des Neulesens, Zahl gescheiterter Aufbauten, letzter Fehler] (catalog_entries)
STATE_UNCHECKED = "ungeprueft"   # Zustand einer Zeile, gelesen ohne Rechenwerk-Kennung (J11)
# Lese-Stufe „Personen" (Bauplan analysen/bauplan_namensliste.md N1): je data_dir ein Datensatz, ein Zaehler, ein Schloss
_PERSONS = {}        # data_dir -> (Generation, Sicht, Entscheidungsstand oder None, Lesestand der Sicht)
_PERSONS_GEN = {}    # data_dir -> Generation; heads_clear zaehlt sie hoch
_PERSONS_LOCKS = {}  # data_dir -> Schloss der Lese-Stufe
_HEADS_LOCKS = {}    # data_dir -> Schloss des Einlesens der Koepfe (_heads_warm, Bauplan analysen/bauplan_startlesung.md S2)
_GEN_LOCK = threading.Lock()     # das kleine Schloss um die vier Tabellen darueber, nie um andere Aufrufe gehalten
PROGRESS_EVERY_S = 30.0  # Abstand der DEBUG-Fortschrittszeile einer Lesung (Bauplan analysen/bauplan_startlesung.md S2b Punkt 3b)


def _ms(seconds):
    """Eine Dauer fuer die Debug-Zeilen. -> Millisekunden, eine Nachkommastelle"""
    return round(seconds * 1000.0, 1)


class _ReadRun:
    """Ein Leselauf ueber viele quelle.json (Bauplan analysen/bauplan_startlesung.md S2b Punkt 3): sammelt je echtem Lesen
    die Zeit von open und die von Lesen plus Auswerten und schreibt im Abstand von PROGRESS_EVERY_S eine DEBUG-Zeile. Das
    Schliessen der Datei ist nicht gemessen."""

    def __init__(self, what):
        self.what, self.t0 = what, time.monotonic()
        self.next_line = self.t0 + PROGRESS_EVERY_S
        self.opens, self.read_s = [], 0.0

    def add(self, open_s, read_s):
        """Die Zeiten eines Lesens festhalten.
        -> None"""
        self.opens.append(open_s)
        self.read_s += read_s

    def step(self, done, total):
        """Nach einem Schritt: ist der Abstand um, die Fortschrittszeile.
        -> None"""
        now = time.monotonic()
        if now >= self.next_line:
            self.next_line = now + PROGRESS_EVERY_S
            _log.debug(f"reference source: {self.what} progress, {done} of {total}, running {now - self.t0:.1f} s, "
                       f"thread {threading.current_thread().name}")

    def times(self):
        """Die Zeiten des Laufs fuer die Abschlusszeile.
        -> Text"""
        if not self.opens:
            return "no file opened"
        return (f"{len(self.opens)} opened, open median {_ms(statistics.median(self.opens))} ms, max "
                f"{_ms(max(self.opens))} ms, read and parse sum {_ms(self.read_s)} ms")


def _quiet_report(*_a):
    """Ein Lesen ohne Zustandsurteil (J11) schreibt keine Stoerung. -> None."""


def _voice(quiet):
    """Die Melder der Stoerungsliste fuer ein Lesen. -> (report, clear); ohne Zustandsurteil zwei stumme."""
    return (_quiet_report, _quiet_report) if quiet else (_b.report, _b.clear)


def _head_file(path, reading):
    """quelle.json oeffnen, lesen und auswerten; reading (_ReadRun oder None) bekommt die zwei Zeiten, auch wenn das
    Auswerten scheitert. -> Inhalt; ein Fehler geht an den Aufrufer"""
    t0 = time.monotonic()
    with open(os.path.join(path, _b.SOURCE_JSON), encoding="utf-8") as f:
        t1 = time.monotonic()
        try:
            return json.load(f)
        finally:
            if reading is not None:
                reading.add(t1 - t0, time.monotonic() - t1)


def head(p, ref_id, quiet=False, place=None, reading=None):
    """quelle.json eines Satzes (im Speicher gehalten, der Satz ist unveraenderlich); quiet: ohne Stoerung; place: der
    schon bekannte Ort, dann keine Ordnerabfrage und ein gemerkter Kopf kostet keinen Zugriff (Bauplan
    analysen/bauplan_startlesung.md S2; ein gerade archivierter Satz kann so einmal als unlesbar erscheinen, die naechste
    Katalogzeile berichtigt den Ort); reading: der Leselauf, der die Zeiten des echten Lesens sammelt (S2b Punkt 3a).
    -> (Ordner, Ort, Kopf); fehlt der Ordner: (None, None, None); unlesbar: Kopf None, Stoerung; ein unlesbarer Kopf wird
    nicht gemerkt."""
    report, clear = _voice(quiet)
    if place is None:
        path, place = _b.set_place(p, ref_id)
        if path is None:
            return None, None, None
    else:
        path = os.path.join(p["base"] if place == _b.PLACE_SOURCE else p["archive"], ref_id)
    key = (p["data"], place, ref_id)
    with _RLOCK:
        found = _HEADS.get(key)
    if found is None:
        try:
            found = _head_file(path, reading)
            if not isinstance(found, dict) or not isinstance(found.get("dateien"), dict):
                raise ValueError("no file checksums")
        except (OSError, ValueError) as e:
            report(p, ref_id, _b.SOURCE_JSON, "unreadable", f"{type(e).__name__}: {e}")
            return path, place, None
        clear(p, ref_id, _b.SOURCE_JSON)
        with _RLOCK:
            _HEADS[key] = found
    return path, place, found


def _expired(entry):
    """Fehlt der Ordner mit Absicht (verworfen und verfallen oder nicht in der Sicherung, basis.GONE_REASONS; oder eine
    Katalogzeile ohne Satz mit dem Nachtrag basis.NO_SET_THEME, Bauauftrag E4-3, O587 (1))? -> bool."""
    st = entry["status"]
    return (st.get("status") == _b.DISCARDED and st.get("grund") in _b.GONE_REASONS) or (
        _b.NO_SET_THEME in entry["nachtrag"])


def _complete(p, entries, quiet=False, places=None):
    """Die Eintraege um den Ort ergaenzen (veraendert die uebergebenen Eintraege, nie einen veroeffentlichten Stand);
    places ist das Ergebnis von basis.set_folders, ohne es wird je Eintrag basis.set_place gefragt (Fortschreiben,
    matrix_affected; Bauplan analysen/bauplan_startlesung.md S2); quiet: ohne Stoerung (J11). Ein Satz, der mit Absicht
    fehlt (_expired), zaehlt nicht.
    -> Zahl der Saetze, deren Ordner unerwartet fehlt"""
    report, clear = _voice(quiet)
    problems = 0
    for ref_id, entry in entries.items():
        place = places.get(ref_id) if places is not None else _b.set_place(p, ref_id)[1]
        entry["ort"] = place
        if place is None and not _expired(entry):
            report(p, ref_id, "satz", "missing", "the catalog knows the set, its folder is missing")
            problems += 1
        elif place is not None:
            clear(p, ref_id, "satz")
    return problems


def _head_fields(entry, top):
    """Die sieben Felder eines Katalogeintrags aus seinem Kopf top (None: Kopf fehlt oder unlesbar, die Felder leer); die
    Werte teilen sich Objekte mit dem Kopf-Speicher, wer sie herausgibt, kopiert sie (Bauplan
    analysen/bauplan_startlesung.md S2). -> dict herkunft, modell, herkunftsart, frigate, messwerte, box, pruefsummen"""
    origin = (top or {}).get("herkunft") or {}
    return {"herkunft": {"ereignis_id": origin.get("ereignis_id"), "kamera": origin.get("kamera"),
                         "lauf_id": origin.get("lauf_id"),
                         "alter_dateiname": entry["bindung"].get("alter_dateiname")},
            # E3a-2 (Unbekannt-Pool): der Modellname der Rechenwerk-Kennung, damit ein Leser Saetze eines anderen
            # Erkennungsmodells erkennt, ohne den Satz ganz zu lesen (Lese-Stufe c).
            "modell": ((top or {}).get("rechenwerk") or {}).get("modell"),
            # E3a-4 (J10): Herkunftsart und beim Frigate-Import Person und Datei der Gegenstelle, damit der
            # Import-Abgleich (sync_refs.diff) eine Frigate-Datei ohne Lese-Stufe c als vorhanden erkennt.
            "herkunftsart": origin.get("herkunftsart"),
            "frigate": origin.get("frigate"),
            # E3b-2b (Bestands-QS): die Messwerte von damals je Name ({wert, kennung}), die Box der Geometrie und die
            # Pruefsummen der Teile (Name des Teils -> sha256), damit die Bestands-QS ohne Lese-Stufe c, ohne Bilddatei
            # und ohne Messung urteilt.
            "messwerte": (top or {}).get("messwerte") or {},
            "box": ((top or {}).get("geometrie") or {}).get("box"),
            "pruefsummen": {teil: ((top or {}).get("dateien") or {}).get(name)
                            for teil, name in ((top or {}).get("teile") or {}).items() if name}}


def _heads_lock(data):
    """Das Schloss des Einlesens der Koepfe fuer ein data_dir, beim ersten Bedarf angelegt. -> threading.Lock"""
    with _GEN_LOCK:
        return _HEADS_LOCKS.setdefault(data, threading.Lock())


def _heads_known(p, entries):
    """Die schon gemerkten Koepfe der Eintraege mit Ort, ohne Zugriff auf die Platte. -> {ref_id: Kopf oder None}"""
    with _RLOCK:
        return {ref_id: _HEADS.get((p["data"], entry["ort"], ref_id))
                for ref_id, entry in entries.items() if entry.get("ort") is not None}


def _copy_read(p, wanted, say=True):
    """Zeilen aus der Lese-Kopie (kopie.lines, Bauplan analysen/bauplan_lesen_drei_dateien.md D2) fuer {ref_id: Fassung};
    die Koepfe der ersetzten Saetze nimmt es aus dem Kopf-Speicher. say: eine WARNING mit Zahl und Grund, wenn Saetze aus
    ihrem Ordner gelesen werden muessen (Lese-Stufe a sagt es selbst, _matrix_result). -> Ergebnis von kopie.lines"""
    got = _kopie.lines(p, wanted)
    if got["ersetzt"]:
        with _RLOCK:
            for key in [k for k in _HEADS if k[0] == p["data"] and k[2] in got["ersetzt"]]:
                del _HEADS[key]
    if say and (got["fehlend"] or got["kaputt"]):
        _log.warning(f"reference source: {len(got['fehlend']) + len(got['kaputt'])} of {len(wanted)} set(s) read from "
                     f"their folders, not from the reading copy ({_copy_reason(got)}), caller {_caller()}")
    return got


def _copy_reason(got):
    """Der Grund eines Rueckfalls auf die Saetze fuer die WARNING. -> Text"""
    if not got["datei"]:
        return f"{_b.READ_COPY} missing"
    return f"{len(got['fehlend'])} line(s) missing or of another version, {len(got['kaputt'])} broken"


def _places_of(entries, keep):
    """Ort und Fassung der Eintraege mit Ort, die keep(Eintrag) waehlt, fuer _heads_prefill. -> {ref_id: (Ort, Fassung)}"""
    return {ref_id: (entry["ort"], _katalog.version_of(entry)) for ref_id, entry in entries.items()
            if entry.get("ort") is not None and keep(entry)}


def _heads_prefill(p, places, every=False):
    """Die Koepfe aus der Lese-Kopie in den Kopf-Speicher, mit dem Ort aus dem Katalog im Schluessel (Bauplan
    analysen/bauplan_lesen_drei_dateien.md D2 Punkt 2); places ist {ref_id: (Ort, Fassung)}; gefragt werden nur die
    fehlenden (every: alle), ein ersetzter Kopf wird vorher herausgenommen und neu gefragt. Was danach fehlt, liest head.
    -> Ergebnis von kopie.lines fuer die gefragten Saetze"""
    with _RLOCK:
        wanted = {r: v for r, (place, v) in places.items() if every or (p["data"], place, r) not in _HEADS}
    got = _copy_read(p, wanted)
    again = {r: places[r][1] for r in got["ersetzt"] if r in places and r not in wanted}
    if again:
        more = _copy_read(p, again)
        got["gefunden"].update(more["gefunden"])
        got["fehlend"] += more["fehlend"]
        got["kaputt"] += more["kaputt"]
    with _RLOCK:
        for ref_id, line in got["gefunden"].items():
            _HEADS.setdefault((p["data"], places[ref_id][0], ref_id), line["kopf"])
    return got


def _heads_warm(p, entries):
    """Die noch nicht gemerkten Koepfe aller Eintraege mit Ort lesen, erst aus der Lese-Kopie (_heads_prefill), was dort
    fehlt meldend von der Platte, ein Faden je data_dir; wer wartet, findet sie danach
    im Speicher (Bauplan analysen/bauplan_startlesung.md S2 Punkt 5). Das Schloss liegt nur um head, nie um catalog_entries
    und nie unter der Schreib-Sperre. Ein unlesbarer Kopf wird nicht gemerkt, der naechste Aufruf liest ihn wieder. Die
    DEBUG-Zeilen tragen die Zeiten des Oeffnens und Lesens und den Fortschritt (S2b Punkt 3).
    -> {ref_id: Kopf oder None} der Eintraege mit Ort"""
    t0 = time.monotonic()
    tops = _heads_known(p, entries)
    read = 0
    reading = _ReadRun("set heads")
    if None in tops.values():
        lock = _heads_lock(p["data"])
        if not lock.acquire(blocking=False):
            lock.acquire()
        try:
            _heads_prefill(p, _places_of(entries, lambda _e: True))    # erst die Kopie, dann die Platte (D2 Punkt 2)
            tops = _heads_known(p, entries)
            todo = [r for r, top in tops.items() if top is None]
            reading = _ReadRun("set heads")
            for read, ref_id in enumerate(todo, 1):
                tops[ref_id] = head(p, ref_id, False, entries[ref_id]["ort"], reading)[2]
                reading.step(read, len(todo))
        finally:
            lock.release()
    _log.debug(f"reference source: set heads, {read} read of {len(tops)} in {_ms(time.monotonic() - t0)} ms, "
               f"{reading.times()}, caller {_caller()}, thread {threading.current_thread().name}")
    return tops


def _caller():
    """Der erste Aufrufer ausserhalb des Pakets core/refquelle, fuer die Debug-Zeilen von catalog_entries.
    -> Text '<Datei relativ zum Projekt>:<Zeile> <Funktion>' oder 'none'"""
    package = os.path.dirname(os.path.abspath(__file__))
    frame = inspect.currentframe()
    try:
        while frame is not None and os.path.abspath(frame.f_code.co_filename).startswith(package + os.sep):
            frame = frame.f_back
        if frame is None:
            return "none"
        where = os.path.relpath(os.path.abspath(frame.f_code.co_filename), os.path.dirname(os.path.dirname(package)))
        return f"{where}:{frame.f_lineno} {frame.f_code.co_name}"
    finally:
        del frame


def catalog_entries(cfg, quiet=False):
    """Der zusammengefuehrte Katalog aus dem Speicher, bei neuer Stand-Kennung fortgeschrieben oder voll gelesen (Bauplan
    analysen/bauplan_perf_katalog.md, Stufe PK1; Wege in _catalog_build); nur fuer das Paket selbst, der Aufrufer
    veraendert nichts daran, und ein einmal gemerkter Stand wird nie veraendert (matrix_watch teilt seine Eintraege).
    quiet (J11): ohne Stoerung; die so geprueften Eintraege bleiben „offen meldend" (PK1b), der naechste Leser mit
    Stoerungen prueft genau sie und die von neuen Zeilen beruehrten meldend nach, nach einem stillen vollen Lesen liest er
    voll. Gemerkt wird dazu die Zahl der vollstaendigen Zeilen dieses Stands (Bauplan analysen/bauplan_feldtempo.md T-E2,
    fuer matrix_watch) und ob die Pruefung Saetze fand, deren Ordner unerwartet fehlt. Meldungen zu Eintraegen,
    die seit dem letzten meldenden Pruefen unveraendert blieben, wiederholt ein meldender Leser nicht (PK1b Punkt 4).
    Bauplan analysen/bauplan_startlesung.md Stufe S2: geprueft wird nur der Ordner, nie quelle.json; die Eintraege tragen
    Bindung, Status und Ort, die Felder aus quelle.json haengt erst read_catalog an (_head_fields).
    Bauplan analysen/bauplan_startlesung.md Stufe S1: Fortschreiben, Neulesen und Nachpruefen
    laufen unter einem Schloss je data_dir (_BUILDS); wer waehrenddessen kommt, wartet und nimmt danach den Stand aus dem
    Speicher, ist er veraltet, baut genau einer; scheitert der Aufbau, bekommt jeder Wartende dessen Fehler, und
    gemerkt wird nichts. Schlossreihenfolge: Schreib-Sperre (basis.locked, falls der Aufrufer sie haelt), dann dieses
    Schloss, dann _RLOCK; dieses Schloss nimmt nie die Schreib-Sperre.
    -> (Stand-Kennung, {ref_id: Eintrag})."""
    p = _b.paths(cfg)
    try:
        state = _katalog.state_id(cfg)
    except Exception as e:
        _log.error(f"reference source: catalog read failed ({type(e).__name__}) reading the state id — no new state "
                   f"kept, the error goes to the caller; caller {_caller()}")
        raise
    with _RLOCK:
        cached = _CATALOGS.get(p["data"])
        build = _BUILDS.setdefault(p["data"], [threading.Lock(), 0, None])
        failed = build[1]
    if cached is not None and cached[0] == state and (quiet or _reported(cached)):
        return cached[0], cached[1]
    t0 = time.monotonic()
    waited = not build[0].acquire(blocking=False)
    if waited:
        build[0].acquire()
    try:
        if waited:
            outcome = f"the build failed ({type(build[2]).__name__})" if build[1] != failed else "build done"
            _log.debug(f"reference source: catalog read waited {_ms(time.monotonic() - t0)} ms for another thread "
                       f"({outcome}), caller {_caller()}, thread {threading.current_thread().name}")
            if build[1] != failed:
                raise build[2]
        try:
            cached = _catalog_build(cfg, p, quiet)
        except Exception as e:
            with _RLOCK:
                build[1], build[2] = build[1] + 1, e
            _log.error(f"reference source: catalog read failed ({type(e).__name__}) — no new state kept, the error goes "
                       f"to the caller and to every waiting reader; caller {_caller()}")
            raise
    finally:
        build[0].release()
    return cached[0], cached[1]


def _reported(record):
    """Gilt ein Datensatz als vollstaendig meldend geprueft („offen meldend" leer, PK1b Punkt 1)? -> bool"""
    return record[2] is not _OPEN_ALL and not record[2]


def _catalog_build(cfg, p, quiet):
    """Unter dem Aufbauschloss: den gemerkten Katalog frisch beziehen, dann aus dem Speicher, fortgeschrieben
    (_catalog_update, bei gleichem Stand ohne neue Zeilen nur die meldende Nachpruefung, PK1b Punkt 3) oder voll gelesen
    (_catalog_full, Gruende in _catalog_full_reason). Gemerkt wird der neue Datensatz nur, wenn heads_clear nicht
    waehrend des Aufbaus kam (Generation); der Aufrufer bekommt ihn in jedem Fall.
    -> Datensatz wie in _CATALOGS"""
    state = _katalog.state_id(cfg)
    with _RLOCK:
        cached = _CATALOGS.get(p["data"])
        gen = _CATALOG_GEN.get(p["data"], 0)
    if cached is not None and cached[0] == state and (quiet or _reported(cached)):
        return cached
    reason = _catalog_full_reason(cached, quiet)
    if reason is None:
        t0 = time.monotonic()
        news = _katalog.read_since(p, cached[0])
        if news is None:
            reason = "read state invalid (catalog shorter or another line at the read state)"
    if reason is None:
        record = _catalog_update(p, cached, news, quiet, time.monotonic() - t0)
    else:
        record = _catalog_full(p, cached, state, quiet, reason)
    with _RLOCK:
        kept = _CATALOG_GEN.get(p["data"], 0) == gen
        if kept:
            _CATALOGS[p["data"]] = record
    if not kept:
        _log.debug(f"reference source: catalog state {record[0]} not kept in memory — the memory was cleared during "
                   "the build (heads_clear), the next reader reads in full")
    return record


def _catalog_full_reason(cached, quiet):
    """Der Grund, den Katalog voll zu lesen statt ihn fortzuschreiben (PK1 Punkt 4, PK1b Punkt 2: ein meldender Leser
    liest einen still fortgeschriebenen Stand nicht mehr voll, nur einen still voll gelesenen); ein ungueltiger Lesestand
    kommt danach aus read_since. -> Text oder None (fortschreiben)"""
    if cached is None:
        return "no catalog in memory (first read or cleared by heads_clear)"
    if not quiet and cached[2] is _OPEN_ALL:
        return "a reporting reader takes over a state read in full without reports"
    if cached[4]:
        return "the last check found sets missing or unreadable"
    return None


def _catalog_full(p, cached, state, quiet, reason):
    """Volles Lesen: Katalog lesen, alle Zeilen zusammenfuehren, die Ordner listen (basis.set_folders, in dieser
    Reihenfolge: ein Satz, den archive danach verschiebt, steht noch in einer Liste) und jeden Eintrag gegen die Listen
    pruefen, ohne Zugriff je Satz (Bauplan analysen/bauplan_startlesung.md S2 Punkt 2).
    -> neuer Datensatz wie in _CATALOGS"""
    # Debug-Stempel (Bauplan analysen/bauplan_namensliste.md N1, Konzept 3.3 Punkt 2; Aufrufer und Faden seit
    # analysen/bauplan_startlesung.md S1, Grund seit PK1): Anfang und Ende jedes vollen Neulesens.
    _log.debug(f"reference source: catalog full read started (state {cached[0] if cached else None} -> {state}; "
               f"{reason}), caller {_caller()}, thread {threading.current_thread().name}")
    t0 = time.monotonic()
    data = _katalog.read_bytes(p)
    t1 = time.monotonic()
    entries = _katalog.merge(p, data)
    t2 = time.monotonic()
    places = _b.set_folders(p)
    t3 = time.monotonic()
    problems = _complete(p, entries, quiet, places)
    t4 = time.monotonic()
    record = (_katalog.state_of(data), entries, _OPEN_ALL if quiet else frozenset(), _katalog.line_count(data),
              problems > 0)
    in_source = sum(place == _b.PLACE_SOURCE for place in places.values())
    _log.debug(f"reference source: catalog full read done (state {record[0]}): {record[3]} line(s), {len(entries)} "
               f"set(s), all {len(entries)} checked, {problems} missing; read {_ms(t1 - t0)} ms, "
               f"merge {_ms(t2 - t1)} ms, folder lists {_ms(t3 - t2)} ms ({in_source} in {_b.PLACE_SOURCE}, "
               f"{len(places) - in_source} in {_b.PLACE_ARCHIVE}), folder check {_ms(t4 - t3)} ms")
    return record


def _catalog_update(p, cached, news, quiet, read_s):
    """Fortschreiben (PK1 Punkt 2, PK1b Punkt 1 bis 3): eine neue aeussere Tabelle, die von den neuen Zeilen beruehrten
    Eintraege als tiefe Kopie, die neuen Zeilen ab der bisherigen Zeilenzahl eingefuehrt, nur die beruehrten Eintraege
    geprueft; ein meldender Leser kopiert und prueft dazu die Eintraege aus „offen meldend" (auch ohne neue Zeilen), danach
    ist „offen meldend" leer; ein stiller fuegt die beruehrten hinzu. news ist die Rueckgabe von katalog.read_since, read_s
    deren Dauer. Keine Pruefung des ganzen Bestands.
    -> neuer Datensatz wie in _CATALOGS"""
    state, data = news
    t0 = time.monotonic()
    entries = dict(cached[1])
    touched = _katalog.line_ids(data)
    reopen = frozenset() if quiet else cached[2]
    for ref_id in (touched | reopen) & entries.keys():
        entries[ref_id] = copy.deepcopy(entries[ref_id])
    new_lines = _katalog.line_count(data)
    _katalog.merge(p, data, entries, cached[3] + 1)
    t1 = time.monotonic()
    checked = {ref_id: entries[ref_id] for ref_id in touched | reopen if ref_id in entries}
    problems = _complete(p, checked, quiet)
    t2 = time.monotonic()
    if not quiet:
        still_open = frozenset()
    else:
        still_open = _OPEN_ALL if cached[2] is _OPEN_ALL else cached[2].union(checked)
    record = (state, entries, still_open, cached[3] + new_lines, problems > 0)
    _log.debug(f"reference source: catalog update (state {cached[0]} -> {state}): {new_lines} new line(s), "
               f"{len(checked)} set(s) checked, {len(reopen & checked.keys())} of them open from quiet reads and rechecked "
               f"with reports, {problems} missing or unreadable, no check of the whole stock "
               f"({len(entries)} set(s)); read {_ms(read_s)} ms, merge {_ms(t1 - t0)} ms, folder check "
               f"{_ms(t2 - t1)} ms, caller {_caller()}, thread {threading.current_thread().name}")
    return record


def _persons(entries):
    """Die aktiven Referenzen je Person (in_matrix), juengste Bindung zuerst (Bauauftrag E3b-2a: Personenliste,
    Zahlen, Galerien und Profilbild der Oberflaeche lesen sie hier, eine Stelle). -> {Person: [ref_id, ...]}"""
    rows = sorted(((e["bindung"]["person"], -(e["bindung"].get("ts") or 0), ref_id)
                   for ref_id, e in entries.items() if in_matrix(e)))
    persons = {}
    for person, _ts, ref_id in rows:
        persons.setdefault(person, []).append(ref_id)
    return persons


def read_catalog(cfg):
    """Lese-Stufe b: der Katalog je ref_id, zusammengefuehrt, mit Ort, Herkunftsfeldern (I13), Modellname,
    Herkunftsart und Frigate-Angaben des Imports (E3a-4), Messwerten, Box und Pruefsummen der Teile (E3b-2b); dazu je
    Person ihre aktiven Referenzen (E3b-2a).
    Die Felder aus quelle.json kommen seit Bauplan analysen/bauplan_startlesung.md S2 Punkt 6 hier dazu: das erste
    read_catalog liest alle Koepfe (_heads_warm), jede Rueckgabe traegt eine tiefe Kopie.
    -> {"stand", "eintraege": {ref_id: Eintrag} (eine Kopie, frei veraenderbar), "personen": {Person: [ref_id,
    ...] juengste Bindung zuerst, nur Personen mit mindestens einer}, "hilfsordner"}."""
    state, entries = catalog_entries(cfg)
    t0 = time.monotonic()
    copied = copy.deepcopy(entries)
    _log.debug(f"reference source: catalog copy of {len(copied)} set(s) in {_ms(time.monotonic() - t0)} ms")
    p = _b.paths(cfg)
    tops = _heads_warm(p, entries)
    for ref_id, entry in copied.items():
        entry.update(copy.deepcopy(_head_fields(entry, tops.get(ref_id))))
    return {"stand": state, "eintraege": copied, "personen": _persons(entries), "hilfsordner": _helpers(p)}


# Alte Personenordner in den Namen der Gates (Bauauftrag E3c-3, I7, I15; Bauplan analysen/bauplan_rueckweg_010.md,
# R-E5): solange die Katalogdatei alt im Personenordner liegt, nennt gate_names zusaetzlich die Personenordner des
# Altbestands. Seit R-E1 laesst der Umzug den alten Bestand am alten Ort liegen, damit 0.1.1.010 auf demselben
# Datenordner wieder laeuft; dieser Weg endet deshalb nicht mehr mit dem Umzug. Vor dem Umzug (keine Fertig-Marke,
# altbestand.still_legacy) sagt es eine WARNING, nach der Fertig-Marke ohne Log-Zeile. Den alten Aufbau kennt seit
# E4-1 nur der Alt-Leser (altbestand.catalog_present, altbestand.person_dirs, altbestand.still_legacy).
def gate_names(cfg):
    """Die Personennamen der Namens-Gates (Leitlinien-Pruefung, Quelltext-Export, Datenschutz-Gate, Image-Audit; I7):
    die Personen mit aktiver Bindung aus Lese-Stufe b; liegt der Katalog alt, dazu die Personenordner des Altbestands
    (I15), vor dem Umzug mit einer WARNING, danach still (R-E5). -> sortierte Liste der Namen ohne Doppel."""
    names = set(read_catalog(cfg)["personen"])
    p = _b.paths(cfg)
    if _alt.catalog_present(p):
        legacy = _alt.person_dirs(p)
        names.update(legacy)
        if _alt.still_legacy(p):
            _log.warning(f"reference source: legacy stock before the move (stage E4) — "
                         f"{os.path.basename(_b.LEGACY_CATALOG)} lies in {_b.PERSON_DIR}/, so {len(legacy)} person "
                         "folder name(s) from there are added to the gate names")
    return sorted(names)


_NO_CHECKSUM = "quelle.json has no checksum for this file"     # Text der Stoerung, wenn der Kopf die Datei nicht kennt


def _checked(p, ref_id, path, top, name, quiet=False, reading=None):
    """Eine Datei des Satzes lesen und gegen quelle.json pruefen; quiet: ohne Stoerung (J11); reading (_ReadRun oder None)
    bekommt die Zeiten von Oeffnen und Lesen (Bauplan analysen/bauplan_lesen_drei_dateien.md D2 Punkt 3, A5).
    -> (Bytes oder None, Problem oder None)."""
    report, clear = _voice(quiet)
    want = top["dateien"].get(name)
    if want is None:
        report(p, ref_id, name, "missing", _NO_CHECKSUM)
        return None, "no checksum"
    try:
        t0 = time.monotonic()
        with open(os.path.join(path, name), "rb") as f:
            t1 = time.monotonic()
            data = f.read()
        if reading is not None:
            reading.add(t1 - t0, time.monotonic() - t1)
    except OSError as e:
        report(p, ref_id, name, "missing", f"{type(e).__name__}: {e}")
        return None, "missing"
    if _b.sha256(data) != want:
        report(p, ref_id, name, "checksum", "the file does not match its checksum in quelle.json")
        return data, "checksum"
    clear(p, ref_id, name)
    return data, None


def _parse_fingerprint(p, ref_id, data, quiet=False):
    """-> (Vektor float32 oder None, Problem oder None) aus den gepruefsummten Bytes."""
    report = _voice(quiet)[0]
    try:
        vec = np.load(io.BytesIO(data), allow_pickle=False)
    except ValueError as e:
        report(p, ref_id, _b.FILE_FINGERPRINT, "unreadable", str(e))
        return None, "unreadable"
    if vec.dtype != np.float32 or vec.shape != (_b.FINGERPRINT_DIM,):
        report(p, ref_id, _b.FILE_FINGERPRINT, "unreadable", f"form {vec.dtype} {vec.shape}")
        return None, "unreadable"
    return vec, None


def _fingerprint(p, ref_id, path, top, quiet=False, reading=None):
    """-> (Vektor float32 oder None, Problem oder None)."""
    data, problem = _checked(p, ref_id, path, top, _b.FILE_FINGERPRINT, quiet, reading)
    if problem is not None:
        return None, problem
    return _parse_fingerprint(p, ref_id, data, quiet)


def _copy_vector(p, ref_id, line, quiet):
    """Der Fingerabdruck aus einer gueltigen Zeile der Lese-Kopie (kopie.lines, Bytes schon gegen ihre Pruefsumme
    geprueft), mit denselben Stoerungen wie _fingerprint; eine Zeile ohne Fingerabdruck gibt kopie.lines nur fuer einen
    Satz, dessen Kopf keinen ausweist (sonst Rueckfall, gezaehlt), und sie ist wie dort „no checksum".
    -> (Vektor float32 oder None, Problem oder None)"""
    report, clear = _voice(quiet)
    if line["npy"] is None:
        report(p, ref_id, _b.FILE_FINGERPRINT, "missing", _NO_CHECKSUM)
        return None, "no checksum"
    vec, problem = _parse_fingerprint(p, ref_id, line["npy"], quiet)
    if problem is None:
        clear(p, ref_id, _b.FILE_FINGERPRINT)
    return vec, problem


def _engine_state(p, ref_id, top, engine):
    """Rechenwerk des Satzes gegen das laufende, ueber die Vergleichsfelder (basis.ENGINE_COMPARED);
    die Marke des Altbestands ist ein eigener Zustand ohne Stoerung.
    -> (Zustand aus basis.ENGINE_STATES, Liste der abweichenden Felder)."""
    own = top.get("rechenwerk") or {}
    if own.get(_b.LEGACY_FIELD) == _b.LEGACY_MARK:
        _b.clear(p, ref_id, "rechenwerk")
        return _b.STATE_LEGACY, []
    diff = [k for k in _b.ENGINE_COMPARED if own.get(k) != engine.get(k)]
    if diff:
        _b.report(p, ref_id, "rechenwerk", "foreign", f"engine differs in {', '.join(diff)}")
        return _b.STATE_FOREIGN, diff
    _b.clear(p, ref_id, "rechenwerk")
    return _b.STATE_SAME, []


def _helpers(p, quiet=False):
    """Liegengebliebene Hilfsordner zaehlen und melden (Stoerungsliste, WARNING); sie bleiben liegen.
    quiet (J11): nur zaehlen. -> Zahl oder None (ein Schreiber baut gerade, nicht gezaehlt)."""
    count = _b.leftover_helpers(p)
    if quiet:
        return count
    if count:
        _b.report(p, _b.SOURCE_DIR, "hilfsordner", "leftover",
                  f"{count} helper folder(s) of interrupted writes lie in {_b.SOURCE_DIR}/ "
                  "(invisible to every read stage, left in place)")
    elif count == 0:
        _b.clear(p, _b.SOURCE_DIR, "hilfsordner")
    return count


def _check_engine(engine):
    if not isinstance(engine, dict) or any(engine.get(k) is None for k in _b.ENGINE_FIELDS):
        _b.fail("reference source: the running engine identity is incomplete "
                f"(needs {', '.join(_b.ENGINE_FIELDS)})")


def _matrix_claim(entry):
    """Die Katalog-Haelfte von in_matrix (Bauplan analysen/bauplan_feldtempo.md T-E11): Status referenz oder altbestand,
    Bindung aktiv mit Person, nicht an eine Unbekannt-Identitaet gebunden; ohne die Pruefung des Ordners. -> bool"""
    return (entry["status"].get("status") in _b.MATRIX_STATUS and entry["bindung"].get("aktiv") is True
            and bool(entry["bindung"].get("person")) and not unknown_bound(entry))


def in_matrix(entry):
    """Gehoert ein Katalogeintrag in die Matrix (Status referenz oder altbestand, Bindung aktiv,
    Satz in refquelle/, nicht an eine Unbekannt-Identitaet gebunden)? Seit Bauplan analysen/bauplan_feldtempo.md
    T-E11 geteilt in die Katalog-Haelfte _matrix_claim und die Pruefung des Ordners, eine Auswahlregel. -> bool."""
    return _matrix_claim(entry) and entry.get("ort") == _b.PLACE_SOURCE


# Bauplan analysen/bauplan_verbraucher_unbekannt.md Stufe V1a Punkt 1 (Entscheid 10, W4, W16): die Bindung an eine
# Unbekannt-Identitaet ist die Katalog-Art katalog.UNKNOWN_KIND; ihre Feldnamen stehen nur in katalog.ARTS.
_UNKNOWN_UID, _UNKNOWN_ACTIVE = _katalog.ARTS[_katalog.UNKNOWN_KIND][0]


def unknown_bound(entry):
    """Ist ein Katalogeintrag aktiv an eine Unbekannt-Identitaet gebunden (Art unbekannt, aktiv wahr, uid gesetzt)?
    -> bool"""
    own = entry.get(_katalog.UNKNOWN_KIND) or {}
    return own.get(_UNKNOWN_ACTIVE) is True and bool(own.get(_UNKNOWN_UID))


def unknown_members(cfg):
    """Die Mitglieder jeder Unbekannt-Identitaet: die aktiv gebundenen Saetze, die sichtbar liegen (refquelle/ oder
    Archiv), je mit der Ereignis-Kennung ihrer Herkunft; ohne Zustandsurteil (J11).
    -> {uid: [(ref_id, ereignis_id), ...]}, je uid nach ref_id geordnet"""
    p = _b.paths(cfg)
    out = {}
    entries = catalog_entries(cfg, quiet=True)[1]
    _heads_prefill(p, _places_of(entries, unknown_bound))
    for ref_id, entry in sorted(entries.items()):
        if unknown_bound(entry) and entry.get("ort") is not None:
            top = head(p, ref_id, quiet=True, place=entry["ort"])[2]
            out.setdefault(entry[_katalog.UNKNOWN_KIND][_UNKNOWN_UID], []).append(
                (ref_id, ((top or {}).get("herkunft") or {}).get("ereignis_id")))
    return out


# Bauplan analysen/bauplan_benennen.md, Stufe BN2, Nachzug Punkt 1: die Gruende, aus denen unknown_member_rows einen
# gebundenen Satz uebersprungen oder nur unvollstaendig gelesen hat (englisch, so in die Gruende der Leser). Der Ordner
# fehlt (dieselbe Regel wie _complete: ein mit Absicht fehlender, _expired, zaehlt nicht), quelle.json ist unlesbar (die
# Zeile kommt ohne Zeit, Kamera und Norm), oder eine Katalogzeile ist unlesbar (katalog.merge meldet sie mit basis.report;
# ob sie eine Bindung war, ist nicht zu erkennen).
GAP_FOLDER = "set folder missing"
GAP_SOURCE_JSON = "quelle.json unreadable"
GAP_CATALOG_LINE = "catalog line unreadable"


def unknown_member_rows(cfg, gaps=None):
    """Die Mitglieder jeder Unbekannt-Identitaet fuer die Leser der Oberflaeche (Stufe V1c): je aktiv gebundenem, sichtbarem
    Satz Ereignis, Zeit und Kamera aus seiner Herkunft (ereignis_start, kamera), nie aus einer Kennung, dazu die gespeicherte
    Norm (Messwert norm aus quelle.json, Feld wert, sonst None); ohne Zustandsurteil, ohne Kopie des Katalogs. gaps (eine
    Liste, Nachzug BN2) nimmt je Luecke {"uid" (None bei einer Katalogzeile), "ref_id", "grund" aus GAP_*} auf.
    neues_format (Bauplan analysen/bauplan_fix_unbekannte.md, Stufe FU1, Entscheid E0): wahr, wenn der Satz nach den neuen
    Strukturen gemessen ist: Herkunftsart im Kopf des Satzes core.harvest_set.ART_WORKER, alle GRAPH_MEASURES mit Wert
    und die Startzeit ereignis_start im Kopf; entschieden wird darueber in core.unbekanntpool, nicht hier.
    -> {uid: [{"ref_id", "eid", "ts", "kamera", "norm", "neues_format"}, ...]}, je uid nach ref_id geordnet"""
    from core.harvest_set import ART_WORKER, GRAPH_MEASURES  # noqa: PLC0415  das Merkmal nach E0, eine Quelle
    p = _b.paths(cfg)
    out = {}
    entries = catalog_entries(cfg, quiet=True)[1]
    _heads_prefill(p, _places_of(entries, unknown_bound))
    for ref_id, entry in sorted(entries.items()):
        if not unknown_bound(entry):
            continue
        uid = entry[_katalog.UNKNOWN_KIND][_UNKNOWN_UID]
        if entry.get("ort") is None:
            if gaps is not None and not _expired(entry):
                gaps.append({"uid": uid, "ref_id": ref_id, "grund": GAP_FOLDER})
            continue
        path, _place, top = head(p, ref_id, quiet=True)
        if gaps is not None and top is None:
            gaps.append({"uid": uid, "ref_id": ref_id, "grund": GAP_FOLDER if path is None else GAP_SOURCE_JSON})
        origin = (top or {}).get("herkunft") or {}
        measures = (top or {}).get("messwerte") or {}
        norm = measures.get("norm")
        start = origin.get("ereignis_start")
        new = (origin.get("herkunftsart") == ART_WORKER
               and isinstance(start, (int, float)) and not isinstance(start, bool)
               and all(isinstance(measures.get(k), dict) and measures[k].get("wert") is not None for k in GRAPH_MEASURES))
        out.setdefault(uid, []).append(
            {"ref_id": ref_id, "eid": origin.get("ereignis_id"), "ts": start,
             "kamera": origin.get("kamera"), "norm": norm.get("wert") if isinstance(norm, dict) else None,
             "neues_format": new})
    if gaps is not None:
        gaps.extend({"uid": None, "ref_id": None, "grund": GAP_CATALOG_LINE} for d in _b.disturbances(cfg)
                    if d["ref_id"] == _b.CATALOG_FILE and d["art"] == "unreadable")
    return out


def read_fingerprints(cfg, ref_ids):
    """Die Fingerabdruecke einzelner Saetze (W16): je Satz nur die Fingerabdruck-Datei, geprueft gegen ihre Pruefsumme,
    keine Bilddatei; ohne Zustandsurteil (J11), der Katalog einmal je Aufruf.
    Bauplan analysen/bauplan_lesen_drei_dateien.md D2 Punkt 4: sichtbar ist ein Satz nach dem Ort seines Katalogeintrags
    (kein set_place je Satz), Vektor und Modell kommen aus der Lese-Kopie, sonst aus dem Satz wie zuvor.
    -> dict vek {ref_id: float32 [512]}, modell {ref_id: Modellname}, ausgelassen {ref_id: Grund}"""
    p = _b.paths(cfg)
    entries = catalog_entries(cfg, quiet=True)[1]
    out = {"vek": {}, "modell": {}, "ausgelassen": {}}
    asked = list(dict.fromkeys(r for r in ref_ids if r))
    visible = {r: entries[r] for r in asked if r in entries and entries[r].get("ort") is not None}
    found = _copy_read(p, {r: _katalog.version_of(e) for r, e in visible.items()})["gefunden"]
    for ref_id in asked:
        if ref_id not in visible:
            out["ausgelassen"][ref_id] = "set not visible"
            continue
        made = _copy_vector(p, ref_id, found[ref_id], True) if ref_id in found else None
        if made is not None:
            (vec, problem), top = made, found[ref_id]["kopf"]
        else:
            path, _place, top = head(p, ref_id, quiet=True, place=visible[ref_id]["ort"])
            if top is None:
                out["ausgelassen"][ref_id] = "unreadable quelle.json"
                continue
            vec, problem = _fingerprint(p, ref_id, path, top, quiet=True)
        if vec is None:
            out["ausgelassen"][ref_id] = problem
            continue
        out["vek"][ref_id] = vec
        out["modell"][ref_id] = (top.get("rechenwerk") or {}).get("modell")
    return out


def _in_run(p, ref_id, entry, status, run_id, quiet, reading):
    """Gehoert ein Katalogeintrag zur Auswahl „Saetze eines Laufs" (J1): Status aus `status`,
    Herkunft lauf_id gleich (wenn gegeben; nur dann wird der Kopf gelesen, Bauplan analysen/bauplan_startlesung.md S2
    Punkt 7), Satz in refquelle/? reading sammelt die Zeiten dieses Lesens (S2b Punkt 3a). -> bool."""
    if entry["status"].get("status") not in status or entry.get("ort") != _b.PLACE_SOURCE:
        return False
    if run_id is None:
        return True
    top = head(p, ref_id, quiet, entry["ort"], reading)[2]
    return ((top or {}).get("herkunft") or {}).get("lauf_id") == run_id


def read_matrix(cfg, engine, status=None, run_id=None):
    """Lese-Stufe a: Fingerabdruecke als Matrix, ohne ein Bild zu oeffnen; engine ist die Kennung
    des laufenden Rechenwerks, None heisst ohne Zustandsurteil (J11: Zustand STATE_UNCHECKED, keine
    Stoerung geschrieben oder aufgehoben). Ohne status: die Referenzen (in_matrix). Mit status (ein Wert
    oder Tupel aus basis.STATUS) und run_id: die Saetze eines Laufs (J1, Stufe E3a-1c), Person dann aus
    der Bindung oder None. V2 (Bauauftrag E4-3): steht der Umzug aus oder ist er rot
    (altbestand.migration_pending), liefert der Aufruf ohne status die Matrix des Alt-Lesers (_legacy_matrix).
    -> dict matrix, personen, ref_ids, kennungen, zustand, fremd, zahlen
    (je Zustand gleich, altbestand, fremd; ohne engine nur ungeprueft), ausgelassen, hilfsordner, stand;
    im Fall V2 dazu umzug (die Phase des Umzugs)."""
    if status is None and _alt.migration_pending(_b.paths(cfg)):
        return _legacy_matrix(cfg, engine)
    return _set_matrix(cfg, engine, status, run_id)


def _legacy_matrix(cfg, engine):
    """V2 (Bauauftrag E4-3): die Matrix aus dem Alt-Leser, Zeile fuer Zeile so, wie der Umzug sie als Saetze schreibt
    (umzug.legacy_matrix_rows: ref_id, Person, Fingerabdruck, Kennung mit der Marke des Altbestands); keine Zeile des
    Katalogs wird gelesen, nichts in die Stoerungsliste geschrieben; eine WARNING sagt es.
    -> dict wie read_matrix, dazu umzug (Phase)"""
    from core.refquelle import umzug as _umzug              # noqa: PLC0415  spaet: umzug liest ueber dieses Modul
    quiet = engine is None
    if not quiet:
        _check_engine(engine)
    p = _b.paths(cfg)
    rows = []
    for person, ref_id, vec, own in _umzug.legacy_matrix_rows(cfg):
        judged = (STATE_UNCHECKED, None) if quiet else _engine_state(p, ref_id, {"rechenwerk": own}, engine)
        rows.append((person, ref_id, vec, own, *judged))
    phase = _umzug.migration_state(cfg)["phase"]
    _log.warning(f"reference source: migration {phase} — the matrix ({len(rows)} rows) is read over the legacy "
                 "reader on the unchanged legacy stock (V2); the module takes no new sets until the migration is green")
    out = _matrix_result(rows, [], quiet, p, _katalog.state_id(cfg))
    out["umzug"] = phase
    return out


def _matrix_result(rows, skipped, quiet, p, state, from_sets=0, reason=None):
    """Das Ergebnis der Lese-Stufe a aus den Zeilen (Person, ref_id, Vektor, Kennung, Zustand, fremd); from_sets ist die
    Zahl der Saetze, die aus ihrem Ordner statt aus der Lese-Kopie kamen (Bauplan analysen/bauplan_lesen_drei_dateien.md
    D2 Punkt 3), ueber null mit einer WARNING und reason. -> dict wie read_matrix"""
    rows.sort(key=lambda r: (r[0] or "", r[1]))
    counts = {s: sum(1 for r in rows if r[4] == s) for s in ((STATE_UNCHECKED,) if quiet else _b.ENGINE_STATES)}
    if skipped or counts.get(_b.STATE_FOREIGN):
        where = ("read without state judgement, no disturbance written" if quiet
                 else "details in the disturbance list")
        _log.warning(f"reference source: matrix with {len(rows)} rows, {len(skipped)} left out, "
                     f"{counts.get(_b.STATE_FOREIGN, 0)} with a foreign engine ({where})")
    if from_sets:
        _log.warning(f"reference source: matrix read, {from_sets} set(s) read from their folders, not from the reading "
                     f"copy ({reason})")
    return {"matrix": (np.stack([r[2] for r in rows]) if rows
                       else np.zeros((0, _b.FINGERPRINT_DIM), np.float32)),
            "personen": [r[0] for r in rows], "ref_ids": [r[1] for r in rows],
            "kennungen": [r[3] for r in rows], "zustand": [r[4] for r in rows],
            "fremd": [r[5] for r in rows], "zahlen": counts,
            "ausgelassen": skipped, "hilfsordner": _helpers(p, quiet), "stand": state, "aus_saetzen": from_sets}


def _set_matrix(cfg, engine, status, run_id, copy=True):
    """Lese-Stufe a aus den Saetzen (der Weg von read_matrix ausser V2; der Umzug vergleicht damit, E4-2). Die DEBUG-Zeilen
    tragen die Zeiten des Oeffnens und Lesens und den Fortschritt (Bauplan analysen/bauplan_startlesung.md S2b Punkt 3).
    copy (Bauplan analysen/bauplan_lesen_drei_dateien.md D2 Punkt 3): Kopf, Fingerabdruck und Kennung aus der Lese-Kopie,
    ein Satz ohne gueltige Zeile aus seinem Ordner (gezaehlt als aus_saetzen); False liest jeden Satz aus seinem Ordner
    (das Ist gegen Soll des Umzugs prueft die Platte, E7). -> dict wie read_matrix"""
    quiet = engine is None
    if not quiet:
        _check_engine(engine)
    wanted = (status,) if isinstance(status, str) else status
    if wanted is not None and not (wanted and all(s in _b.STATUS for s in wanted)):
        _b.fail(f"reference source: status filter {status!r} (values from {', '.join(_b.STATUS)})")
    p = _b.paths(cfg)
    state, entries = catalog_entries(cfg, quiet)
    reading = _ReadRun("matrix rows")
    lines = None
    if copy and wanted is not None and run_id is not None:      # der Lauf-Filter liest Koepfe: aus der Kopie (Punkt 2)
        lines = _heads_prefill(p, _places_of(entries, lambda e: e["status"].get("status") in wanted
                                             and e["ort"] == _b.PLACE_SOURCE), every=True)
    chosen = [(ref_id, entry) for ref_id, entry in entries.items()
              if (in_matrix(entry) if wanted is None else _in_run(p, ref_id, entry, wanted, run_id, quiet, reading))]
    if copy and lines is None:
        lines = _copy_read(p, {r: _katalog.version_of(e) for r, e in chosen}, say=False)
    found = lines["gefunden"] if lines is not None else {}
    rows, skipped, from_sets = [], [], 0
    for n, (ref_id, entry) in enumerate(chosen, 1):
        person = entry["bindung"].get("person")
        made = _copy_vector(p, ref_id, found[ref_id], quiet) if ref_id in found else None
        if made is not None:
            (vec, problem), top = made, found[ref_id]["kopf"]
        else:
            from_sets += int(copy)
            path, _place, top = head(p, ref_id, quiet, entry["ort"], reading)
            vec, problem = ((None, "unreadable quelle.json") if top is None
                            else _fingerprint(p, ref_id, path, top, quiet, reading))
        if vec is None:
            skipped.append({"ref_id": ref_id, "person": person, "grund": problem})
        else:
            judged = (STATE_UNCHECKED, None) if quiet else _engine_state(p, ref_id, top, engine)
            own = found[ref_id]["rechenwerk"] if made is not None else top.get("rechenwerk")
            rows.append((person, ref_id, vec, own, *judged))
        reading.step(n, len(chosen))
    out = _matrix_result(rows, skipped, quiet, p, state, from_sets, lines and _copy_reason(lines))
    _log.debug(f"reference source: matrix read, {len(rows)} row(s) of {len(chosen)} chosen in "
               f"{_ms(time.monotonic() - reading.t0)} ms, {reading.times()}, {from_sets} from set folders, caller "
               f"{_caller()}, thread {threading.current_thread().name}")
    return out


# Bauplan analysen/bauplan_feldtempo.md, Stufe T1 (Entscheide T-E1 bis T-E3 und T-E11): der Worker liest die Matrix nur
# neu, wenn neue Katalogzeilen sie betreffen. matrix_watch haelt nach jedem vollen Lesen den Entscheidungsstand fest
# (Lesestand, Zeilenzahl, die Eintraege dieses Stands, die ref_ids in der Matrix, ob eine Referenz fehlte), ohne zweites
# Lesen; matrix_affected fuehrt neue Zeilen mit katalog.read_since und katalog.merge ein und entscheidet an in_matrix,
# der einen Auswahlregel. Die Eintraege des vollen Lesens teilt der Stand mit dem gemerkten Katalog (nur gelesen);
# beruehrte Eintraege kopiert matrix_affected, bevor es sie fortschreibt. Ehrliche Grenzen: eine Referenz, deren Ordner
# oder Fingerabdruck nach dem vollen Lesen wegfaellt, bleibt in der Matrix, bis eine Zeile die Matrix betrifft; ein
# Austausch des Katalogs mit gleicher Laenge und gleicher Zeile am Lesestand faellt nicht auf (T-E3).
def matrix_watch(cfg, state, left_out):
    """Der Entscheidungsstand nach einem vollen Lesen der Matrix (read_matrix ohne status) fuer matrix_affected
    (Bauplan analysen/bauplan_feldtempo.md T-E2, T-E11); state ist die Stand-Kennung dieses Lesens, left_out die Zahl
    seiner ausgelassenen Saetze. Eine Referenz fehlte, wenn ein Satz ausgelassen wurde oder ein Eintrag mit Anspruch auf
    die Matrix (_matrix_claim) ohne Ordner ist und nicht mit Absicht fehlt (_expired).
    -> dict stand, zeilen, basis, eigen, matrix, fehlte; None, wenn der Umzug aussteht (V2) oder der gemerkte Katalog
    nicht der dieses Lesens ist (dann entscheidet matrix_affected fuer volles Neulesen)"""
    p = _b.paths(cfg)
    if _alt.migration_pending(p):
        return None
    with _RLOCK:
        cached = _CATALOGS.get(p["data"])
    if cached is None or cached[0] != state:
        return None
    entries = cached[1]
    missing = bool(left_out) or any(_matrix_claim(e) and e.get("ort") is None and not _expired(e)
                                    for e in entries.values())
    return {"stand": state, "zeilen": cached[3], "basis": entries, "eigen": {},
            "matrix": frozenset(ref_id for ref_id, e in entries.items() if in_matrix(e)), "fehlte": missing}


def matrix_affected(cfg, watch):
    """Betreffen die neuen vollstaendigen Katalogzeilen seit dem Lesestand von watch die Matrix (Bauplan
    analysen/bauplan_feldtempo.md T-E1, T-E3, T-E11)? Nicht betroffen nur, wenn jede beruehrte ref_id vorher und nachher
    ausserhalb der Matrix liegt; dann ist watch fortgeschrieben (Lesestand, Zeilenzahl, die beruehrten Eintraege mit dem
    Ort aus _complete), und kein Fingerabdruck wurde gelesen.
    -> bool; wahr (volles Neulesen) auch ohne Entscheidungsstand, bei ausstehendem Umzug (V2), nach einem Lesen, bei dem
    eine Referenz fehlte, und bei ungueltigem Lesestand"""
    p = _b.paths(cfg)
    if watch is None or watch["fehlte"] or _alt.migration_pending(p):
        return True
    news = _katalog.read_since(p, watch["stand"])
    if news is None:
        return True
    state, data = news
    start = {}
    for ref_id in _katalog.line_ids(data):
        own = watch["eigen"][ref_id] if ref_id in watch["eigen"] else watch["basis"].get(ref_id)
        if own is not None:
            start[ref_id] = copy.deepcopy(own)
    _katalog.merge(p, data, start, watch["zeilen"] + 1)
    _complete(p, start, quiet=True)
    if any(ref_id in watch["matrix"] or in_matrix(entry) for ref_id, entry in start.items()):
        return True
    watch["eigen"].update(start)
    watch.update(stand=state, zeilen=watch["zeilen"] + _katalog.line_count(data))
    return False


# Lese-Stufe e „Personen" (Bauplan analysen/bauplan_namensliste.md Stufe N1; Konzept analysen/fix_namensliste.md 3.2 a
# bis j, 3.3 Punkt 1). Der Dienst braucht je Ereignis und je /health nur die Namen der Personen mit Referenz. Die Sicht
# entsteht einmal je Referenz-Stand aus demselben vollen Lesen wie ihr Entscheidungsstand (matrix_watch) und geht ohne
# Kopie an alle Faeden; neue Zeilen ohne Referenz kosten nur das Lesen dieser Zeilen (matrix_affected). Ist das Schloss
# belegt und gibt es eine veroeffentlichte Sicht, kommt sie sofort; nur ohne sie wird gewartet. Den Entscheidungsstand
# veraendert nur der Faden mit dem Schloss. Ein Datensatz wird mit einer Zuweisung veroeffentlicht, und nur, wenn seine
# Generation noch gilt (heads_clear zaehlt sie hoch). Schlossreihenfolge: erst das Schloss der Lese-Stufe, darin
# Modulaufrufe, die _RLOCK kurz nehmen; _GEN_LOCK nur um die Tabellen. Ehrliche Grenzen wie beim Worker (oben): ein
# Ortswechsel eines Satzes ohne Katalogzeile bleibt unbemerkt, bis eine Zeile die Referenzen beruehrt; waehrend ein
# Faden neu aufbaut, sehen andere den zuletzt veroeffentlichten Stand.
def _persons_lock(data):
    """Das Schloss der Lese-Stufe „Personen" fuer ein data_dir, beim ersten Bedarf angelegt. -> threading.Lock"""
    with _GEN_LOCK:
        return _PERSONS_LOCKS.setdefault(data, threading.Lock())


def _record_state(record):
    """Der Lesestand eines Datensatzes: der seines Entscheidungsstands, ohne ihn der des vollen Lesens. -> Stand-Kennung"""
    return record[2]["stand"] if record[2] is not None else record[3]


def _full_reason(p, record, watch):
    """Der Grund eines vollen Lesens fuer die Debug-Zeile (entschieden hat matrix_affected). -> Text"""
    if record is None:
        return "no published view (first call or cleared)"
    if _alt.migration_pending(p):
        return "migration pending"
    if watch is None:
        return "no decision state"
    if watch["fehlte"]:
        return "a reference was missing at the last full read"
    if _katalog.read_since(p, watch["stand"]) is None:
        return "read state invalid"
    return "a reference is touched"


def _persons_full(cfg, data, gen, reason):
    """Volles Lesen fuer die Sicht: catalog_entries, matrix_watch fuer genau diesen Stand, die Sicht aus dessen Basis
    (ohne Entscheidungsstand aus den eben gelesenen Eintraegen); veroeffentlicht nur bei gueltiger Generation.
    -> (Datensatz, veroeffentlicht?)"""
    _log.debug(f"reference source: person names, full read started ({reason}), generation {gen}")
    state, entries = catalog_entries(cfg)
    watch = matrix_watch(cfg, state, 0)
    view = types.MappingProxyType({person: tuple(ids) for person, ids in
                                   _persons(watch["basis"] if watch is not None else entries).items()})
    record = (gen, view, watch, state)
    with _GEN_LOCK:
        published = _PERSONS_GEN.get(data, 0) == gen
        if published:
            _PERSONS[data] = record
    return record, published


def _persons_check(cfg, p, data, gen, known):
    """Unter dem Schloss der Lese-Stufe: aus dem Speicher, neue Zeilen ohne Referenz oder volles Lesen.
    -> (Weg, Sicht, Stand vorher, Stand nachher, Ausgang kept/published/discarded)"""
    before = _record_state(known) if known is not None else None
    if known is not None and _katalog.state_id(cfg) == before:
        return "from memory", known[1], before, before, "kept"
    watch = known[2] if known is not None else None
    if watch is not None:
        lines = watch["zeilen"]
        if not matrix_affected(cfg, watch):
            return (f"{watch['zeilen'] - lines} new line(s) without a reference", known[1], before, watch["stand"],
                    "kept")
    reason = _full_reason(p, known, watch)
    record, published = _persons_full(cfg, data, gen, reason)
    return (f"full read ({reason})", record[1], before, _record_state(record),
            "published" if published else "discarded")


def persons_view(cfg):
    """Lese-Stufe e „Personen": je Person die ref_ids ihrer aktiven Referenzen wie read_catalog Feld personen, einmal je
    Referenz-Stand gebildet und ohne Kopie geteilt; ein Fehler geht laut an den Aufrufer, veroeffentlicht wird dann nichts.
    -> types.MappingProxyType {Person: Tupel der ref_ids, juengste Bindung zuerst}, unveraenderlich"""
    t0 = time.monotonic()
    p = _b.paths(cfg)
    data = p["data"]
    lock = _persons_lock(data)
    if not lock.acquire(blocking=False):
        known = _PERSONS.get(data)
        if known is not None:
            _log.debug(f"reference source: person names in {_ms(time.monotonic() - t0)} ms (waited 0.0 ms): another "
                       f"thread checks, known view; state {_record_state(known)}; generation {known[0]}; kept")
            return known[1]
        lock.acquire()
    waited = time.monotonic() - t0
    try:
        with _GEN_LOCK:
            gen, known = _PERSONS_GEN.get(data, 0), _PERSONS.get(data)
        way, view, before, after, outcome = _persons_check(cfg, p, data, gen, known)
    finally:
        lock.release()
    _log.debug(f"reference source: person names in {_ms(time.monotonic() - t0)} ms (waited {_ms(waited)} ms): {way}; "
               f"state {before} -> {after}; generation {gen}; {outcome}; {len(view)} person(s)")
    return view


# Das Sieb nach Modell (Bauauftrag E3b-1a, Berichtigung der Hauptsession 08.10.2026; Entscheide 8 und 14):
# die Felder, die den Einbettungsraum festlegen. Ein Satz mit anderem Wert in einem davon rechnet in einem
# anderen Raum und gehoert nicht in die Matrix; ein Satz, der nur in Rechenweg, Geraet, Genauigkeit oder
# Bibliothek abweicht, bleibt drin und zaehlt als fremd (Gleichheit ueber Rechenwerke bis zur Messung).
# Ein Altbestand-Satz kennt die Pruefsumme der Modelldatei nicht; fuer ihn zaehlt nur der Modellname.
# Fix 0.1.1.013 Nachtrag 4 (Eigentuemer 12.10.2026 20:09:55): verglichen wird die Pruefsumme der Quelldatei des Modells
# (basis.MODEL_SOURCE_FIELD, fuer jedes Rechenwerk gleich), nicht die der geladenen Datei; eine Kennung ohne das Feld
# (Satz vor diesem Fix) wird weiter ueber die Datei gesiebt (MODEL_FIELDS_FILE). So bleibt eine auf der CPU gerechnete
# Zahl auf jedem Rechenwerk desselben Modells in der Matrix (fremd, gleiches Modell).
MODEL_FIELDS = ("modell", _b.MODEL_SOURCE_FIELD)
MODEL_FIELDS_FILE = ("modell", "modell_sha256")
MODEL_OTHER = "anderes_modell"
# Bauplan analysen/bauplan_fix_erststart.md Entscheid 4: Zaehl-Schluessel der Saetze ohne Quell-Pruefsumme (und ohne die
# Marke des Altbestands), die das Sieb mit der Modell-Kennung nur nach dem Modellnamen in der Matrix laesst.
NAME_ONLY = "nur_modellname"
SIEVE_WAY = "refquelle (Lese-Stufe a)"      # Weg-Text der Leser in Log und Bindung (E3b-1a)
_MATRIX_ROW_KEYS = ("personen", "ref_ids", "kennungen", "zustand", "fremd")


def _name_only(engine):
    """Traegt die Kennung nur den Modellnamen (Leser ohne Rechenwerk, J11)? -> bool; leerer Name laut abgelehnt."""
    if not (isinstance(engine, dict) and set(engine) == {MODEL_FIELDS[0]}):
        return False
    if not (isinstance(engine[MODEL_FIELDS[0]], str) and engine[MODEL_FIELDS[0]].strip()):
        _b.fail("reference source: the model name for the sieve is empty")
    return True


def _model_only(engine):
    """Traegt die Kennung genau die Felder des Siebs (die Modell-Kennung aus bild_kern.model_identity, Bauplan
    analysen/bauplan_fix_erststart.md Stufe K1 Punkt 1)? -> bool; ein leeres Feld laut abgelehnt."""
    if not (isinstance(engine, dict) and set(engine) == set(MODEL_FIELDS)):
        return False
    if not all(isinstance(engine[k], str) and engine[k].strip() for k in MODEL_FIELDS):
        _b.fail(f"reference source: the model identity for the sieve is incomplete (needs {', '.join(MODEL_FIELDS)})")
    return True


def _legacy_marked(own):
    """Traegt die Kennung eines Satzes die Marke des Altbestands (auch ohne Zustandsurteil erkennbar)? -> bool"""
    return (own or {}).get(_b.LEGACY_FIELD) == _b.LEGACY_MARK


def model_sieve(result, engine):
    """Die Zeilen eines Ergebnisses von read_matrix nach Modell sieben (eine Stelle fuer alle Leser);
    engine ist die volle Kennung des Rechenwerks, {"modell": Name} (J11: dann nur nach dem Namen) oder die
    Modell-Kennung {"modell", "modell_quelle_sha256"} (der Worker beim Lesen, Fix Erst-Start K1: Saetze mit Quell-Feld
    ueber MODEL_FIELDS, Saetze ohne das Feld und Altbestand nur nach dem Namen; die ohne Feld zaehlt NAME_ONLY).
    Nachzug 2 (Bauplan Stufe K1 Punkt 7): ohne Zustandsurteil erkennt die dritte Form den Altbestand an seiner Marke
    (_legacy_marked), nicht am Zustand; ein Satz mit der Marke oder mit dem Platzhalter basis.LEGACY_UNKNOWN im
    Quell-Feld geht wie bei der vollen Kennung (Zustand altbestand) nur nach dem Namen.
    -> dict wie read_matrix, nur mit den Zeilen gleichen Modells; zahlen je Zustand plus anderes_modell (mit der
    Modell-Kennung dazu NAME_ONLY), dazu die Liste anderes_modell (ref_id, person, felder) und weg (der Weg-Text der
    Leser)."""
    name_only = _name_only(engine)
    model_only = not name_only and _model_only(engine)
    if not (name_only or model_only):
        _check_engine(engine)
    keep, other, by_name = [], [], 0
    for i, (ref_id, person, own, state) in enumerate(zip(result["ref_ids"], result["personen"],
                                                         result["kennungen"], result["zustand"])):
        source = (own or {}).get(_b.MODEL_SOURCE_FIELD)
        has_source = source is not None
        named = not has_source or source == _b.LEGACY_UNKNOWN or _legacy_marked(own)
        if name_only or state == _b.STATE_LEGACY or (model_only and named):
            fields = MODEL_FIELDS[:1]
        else:
            fields = MODEL_FIELDS if has_source else MODEL_FIELDS_FILE
        diff = [k for k in fields if (own or {}).get(k) != engine.get(k)]
        if diff:
            other.append({"ref_id": ref_id, "person": person, "felder": diff})
        else:
            keep.append(i)
            by_name += int(model_only and not has_source and not _legacy_marked(own))
    counts = {s: sum(1 for i in keep if result["zustand"][i] == s) for s in result["zahlen"] if s != MODEL_OTHER}
    counts[MODEL_OTHER] = len(other)
    if model_only:
        counts[NAME_ONLY] = by_name
    if other:
        _log.warning(f"reference source: {len(other)} row(s) of another recognition model left out of "
                     f"the matrix (another embedding space; differing fields "
                     f"{', '.join(sorted({k for o in other for k in o['felder']}))})")
    out = {k: [result[k][i] for i in keep] for k in _MATRIX_ROW_KEYS}
    out.update({"matrix": result["matrix"][keep], "zahlen": counts, MODEL_OTHER: other,
                "ausgelassen": list(result["ausgelassen"]), "hilfsordner": result["hilfsordner"],
                "stand": result["stand"], "weg": SIEVE_WAY})
    return out


def engine_judge(cfg, result, engine):
    """Das fremd-Urteil ueber die Zeilen eines Ergebnisses von read_matrix (oder model_sieve), das ohne Zustandsurteil
    gelesen wurde: je Zeile die Kennung des Satzes gegen die volle Rechenwerk-Kennung, wie beim Lesen mit Kennung
    (_engine_state, Stoerungsliste „rechenwerk"), allein ueber die Kennungen im Speicher, ohne eine Datei zu lesen.
    -> dict zustand und fremd (je Zeile in der Reihenfolge von result), zahlen (je Zustand gleich, altbestand, fremd)

    Bauplan analysen/bauplan_fix_erststart.md, Stufe K1 Punkt 2: der Worker liest beim Start mit der Modell-Kennung und
    urteilt, sobald er die Rechenwerk-Kennung hat (erstmals am Ende des ersten Ereignisses), bei jedem Lesen. Fremde
    Zeilen stehen wie beim Lesen mit Kennung in einer WARNING."""
    _check_engine(engine)
    p = _b.paths(cfg)
    judged = [_engine_state(p, ref_id, {"rechenwerk": own}, engine)
              for ref_id, own in zip(result["ref_ids"], result["kennungen"])]
    counts = {s: sum(1 for st, _diff in judged if st == s) for s in _b.ENGINE_STATES}
    if counts[_b.STATE_FOREIGN]:
        _log.warning(f"reference source: matrix with {len(judged)} rows, {counts[_b.STATE_FOREIGN]} with a foreign "
                     "engine (judged after the first geometry; details in the disturbance list)")
    return {"zustand": [st for st, _diff in judged], "fremd": [diff for _st, diff in judged], "zahlen": counts}


def person_matrices(cfg, model):
    """Der Lese-Weg der Leser ausserhalb des Worker-Dienstes (J11): Lese-Stufe a ohne Zustandsurteil, gesiebt
    nur nach dem Modellnamen, je Person gruppiert (Zeilen in der Reihenfolge der Lesung, keine Stoerung).
    -> ({Person: float32 [N, 512]} nur fuer Personen mit Zeilen, das Ergebnis von model_sieve)."""
    sieved = model_sieve(read_matrix(cfg, None), {MODEL_FIELDS[0]: model})
    rows = {}
    for i, person in enumerate(sieved["personen"]):
        rows.setdefault(person, []).append(i)
    return {person: sieved["matrix"][idx] for person, idx in rows.items()}, sieved


# Fix 0.1.1.013 Stufe F5 (Bauplan analysen/bauplan_fix_0113.md Entscheid 5, X7): die Auswahl des Rechenschritts und das
# Leeren des Kopf-Speichers. Ein vervollstaendigter Satz bekommt eine neue quelle.json; der Kopf-Speicher (_HEADS) lebt
# je Prozess und haelt die alte, bis heads_clear ihn leert (der Schreiber im Migrationsskript, der Dienst nach dem
# Skript, N4 des Faktenblatts F5).
def _compute_noted(entry, model):
    """Traegt der Eintrag einen Vermerk des Rechenschritts (Thema basis.COMPUTE_THEME, gleich welcher Grund: kein Gesicht
    oder Datenfehler, Stufe F5 Punkt 6) fuer dieses Modell (model None: fuer irgendeins)?
    -> bool"""
    note = entry["nachtrag"].get(_b.COMPUTE_THEME)
    return bool(note) and (model is None or (note.get("kennung") or {}).get("modell") == model)


def computable_sets(cfg, model=None):
    """Die Auswahl „Saetze ohne Zahl, rechenbar" (Fix 0.1.1.013 F5 Punkt 1): Status nicht_ueberfuehrt mit genau dem Grund
    basis.REASON_NO_FINGERPRINT, Bindung aktiv, Satz in refquelle/ mit liegendem Profilbild, kein Vermerk des
    Rechenschritts („kein Gesicht" oder Datenfehler, F5 Punkt 6) fuer das Modell model (None: kein solcher Vermerk
    ueberhaupt). Liest ohne Zustandsurteil (J11); steht der Umzug aus oder ist er rot (V2), gibt es keine Saetze dafuer.
    -> Liste (ref_id, Pfad des Profilbilds), nach ref_id geordnet"""
    p = _b.paths(cfg)
    if _alt.migration_pending(p):
        return []
    out = []
    chosen = _places_of(catalog_entries(cfg, quiet=True)[1], lambda entry: (
        entry["status"].get("status") == _b.NOT_TAKEN_OVER and entry["status"].get("grund") == _b.REASON_NO_FINGERPRINT
        and entry["bindung"].get("aktiv") is True and entry["ort"] == _b.PLACE_SOURCE
        and not _compute_noted(entry, model)))
    _heads_prefill(p, chosen)
    for ref_id in sorted(chosen):
        path, _place, top = head(p, ref_id, quiet=True)
        name = ((top or {}).get("teile") or {}).get("profil")
        if path is not None and name and os.path.isfile(os.path.join(path, name)):
            out.append((ref_id, os.path.join(path, name)))
    return out


def heads_clear(cfg, ref_id=None):
    """Den Kopf-Speicher dieses Prozesses fuer ein data_dir leeren (ein Satz oder alle) und den gemerkten Katalog dazu,
    damit der naechste Leser quelle.json frisch liest (Fix 0.1.1.013 F5, X7, N4); der Katalog bekommt eine neue
    Generation, ein Aufbau, der davor begann, wird nicht mehr gemerkt (PK1 Punkt 3); dazu die Sicht der Lese-Stufe
    „Personen" mit neuer Generation (Bauplan analysen/bauplan_namensliste.md N1), ausserhalb des _RLOCK-Blocks. Ohne
    ref_id auch den Index der Lese-Kopie (Bauplan analysen/bauplan_lesen_drei_dateien.md D2 Punkt 6), danach und ohne
    _RLOCK; mit ref_id nicht, die neue Zeile des Satzes kommt mit dem naechsten Nachlesen.
    -> Zahl der geleerten Koepfe"""
    p = _b.paths(cfg)
    data = p["data"]
    with _RLOCK:
        gone = [k for k in _HEADS if k[0] == data and (ref_id is None or k[2] == ref_id)]
        for key in gone:
            del _HEADS[key]
        _CATALOGS.pop(data, None)
        _CATALOG_GEN[data] = _CATALOG_GEN.get(data, 0) + 1
    with _GEN_LOCK:
        _PERSONS_GEN[data] = _PERSONS_GEN.get(data, 0) + 1
        _PERSONS.pop(data, None)
    if ref_id is None:
        _kopie.index_clear(p)
    return len(gone)


def _known(cfg, ref_id):
    """-> (p, Katalogeintrag, Ordner, Kopf) oder None, wenn der Satz nicht sichtbar ist."""
    p = _b.paths(cfg)
    entry = catalog_entries(cfg)[1].get(ref_id)
    if entry is None:
        return None
    path, _place, top = head(p, ref_id)
    if path is None or top is None:
        return None
    return p, entry, path, top


def read_set(cfg, ref_id, engine=None):
    """Lese-Stufe c: ein Satz vollstaendig, jede Datei geprueft; engine wie bei Stufe a (kann fehlen).
    -> dict ref_id, ort, quelle, katalog, dateien, fingerabdruck, fehler, zustand, fremd; oder None."""
    found = _known(cfg, ref_id)
    if found is None:
        return None
    p, entry, path, top = found
    files, errors = {}, {}
    for name in top["dateien"]:
        data, problem = _checked(p, ref_id, path, top, name)
        files[name] = data
        if problem is not None:
            errors[name] = problem
    vec = None
    if files.get(_b.FILE_FINGERPRINT) is not None and _b.FILE_FINGERPRINT not in errors:
        vec, problem = _parse_fingerprint(p, ref_id, files[_b.FILE_FINGERPRINT])
        if problem is not None:
            errors[_b.FILE_FINGERPRINT] = problem
    state, foreign = None, None
    if engine is not None:
        _check_engine(engine)
        state, foreign = _engine_state(p, ref_id, top, engine)
    catalog = copy.deepcopy(entry)
    catalog.update(copy.deepcopy(_head_fields(entry, top)))    # wie read_catalog (bauplan_startlesung.md S2 Punkt 6)
    return {"ref_id": ref_id, "ort": entry["ort"], "quelle": copy.deepcopy(top), "katalog": catalog,
            "dateien": files, "fingerabdruck": vec, "fehler": errors, "zustand": state, "fremd": foreign}


def read_image(cfg, ref_id, part):
    """Lese-Stufe d: eine Bilddatei einzeln (part: rechen112, profil oder person), geprueft.
    -> dict daten, datei, fehler, fehlt; oder None, wenn der Satz nicht sichtbar ist."""
    if part not in IMAGE_PARTS:
        _b.fail(f"reference source: image part '{part}' is unknown ({', '.join(IMAGE_PARTS)})")
    found = _known(cfg, ref_id)
    if found is None:
        return None
    p, _entry, path, top = found
    name = (top.get("teile") or {}).get(part)
    if name is None:
        return {"daten": None, "datei": None, "fehler": None, "fehlt": top.get("person_fehlt")}
    data, problem = _checked(p, ref_id, path, top, name)
    return {"daten": data, "datei": name, "fehler": problem, "fehlt": None}
