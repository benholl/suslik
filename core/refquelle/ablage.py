"""Ablage der Referenz-Quelle: abgeleiteter Personenordner, Archivieren, Sicherungs-Auswahl.

Der Verfall expire (Entscheid 19, V3) ist mit Stufe DK1 des Bauplans analysen/bauplan_datenordner_klein.md durch den
Papierkorb ersetzt (papierkorb.trash_sets); er hatte keinen Aufrufer.

Teil des Pakets core/refquelle (Kopf dort). Bauplan analysen/bauplan_refquelle_einbau.md, Stufe E2
Punkte 4 und 5, Entscheide 6, 15, 19, I1, I9, V1, V3; Stufe E2N Punkt 4 (F2: veraltete Kopien des
Personenordners wandern nach state/archiv/personenordner/, nichts wird geloescht); Bauauftrag E3b-3b (rename_person:
Umbenennen schreibt Bindung-Zeilen, kein Satz wird angefasst; Bauplan Nebenwirkungen); Bauauftrag E3d (after_restore:
Kandidaten-Zeilen ohne Satz nach einer Wiederherstellung werden verworfen, Stufe E3 Punkt 4, I10, V1); Bauauftrag E4-3
(Entscheid 6, V2): build_person_folders baut erst nach dem gruenen Umzug (vorher ist faces/ der Altbestand und bleibt
unberuehrt), archive, rename_person und after_restore ziehen den Ordner nach dem gruenen Umzug nach
(build_person_folders mit follow). Nachtrag E4-3 (Entscheid 6, V1): das Nachziehen gilt, sobald kein Umzug aussteht,
also auch auf einer frischen Anlage ohne Altbestand; backup_paths nimmt die Saetze mit Status nicht_ueberfuehrt mit
(basis.BACKUP_STATUS). Bauplan analysen/bauplan_verbraucher_unbekannt.md Stufe V1a Punkt 1 (Entscheid 10, W4, W7): ein an
eine Unbekannt-Identitaet gebundener Satz verfaellt nicht, steht in der Sicherungs-Auswahl und wird nach einer
Wiederherstellung nicht verworfen; unknown_release loest, unknown_rebind haengt um. Bauplan analysen/bauplan_aehnlich.md
Stufe AE6 Punkt 4 (Entscheid 26): unknown_rebind_sets haengt einzelne Saetze nach ref_id um. Bauplan
analysen/bauplan_rueckweg_010.md R-E2: der Umzug laesst den alten Bestand in faces/ liegen (R-E1); solange dort der
Katalog alt liegt, baut build_person_folders auch nach dem Umzug nichts in faces/ und verschiebt nichts ins Archiv, damit
0.1.1.010 auf demselben Datenordner wieder laeuft. Das sagt eine INFO-Zeile einmal je Prozess beim ersten Auslassen; ohne
Katalog alt baut und zieht es nach wie bisher.
"""
import os
import re
import time

from core import atomar as _atomar
from core import logbuch as _logbuch
from core.registry import BILD_ENDUNGEN as _BILD_ENDUNGEN
from core.refquelle import altbestand as _alt
from core.refquelle import basis as _b
from core.refquelle import katalog as _katalog
from core.refquelle import koerper as _koerper
from core.refquelle import lesen as _lesen

_log = _logbuch.logger(__name__)
_DERIVED_RE = re.compile(r"([0-9a-f]{64})(" + "|".join(re.escape(e) for e in _BILD_ENDUNGEN) + ")")
LEGACY_KEPT_REASON = "legacy stock kept in place"      # Grund der Ablehnung, solange der Katalog alt liegt (R-E2)
_LEGACY_KEPT_SAID = set()    # Merker je Prozess: die INFO zum liegenden Katalog alt ist gesagt (R-E2, einmal je Prozess)


def _legacy_kept(p):
    """Liegt der Katalog alt in faces/ (Bauplan analysen/bauplan_rueckweg_010.md, R-E2)? Beim ersten Ja je Prozess eine
    INFO-Zeile, danach still. -> bool"""
    if not _alt.catalog_present(p):
        return False
    if not _LEGACY_KEPT_SAID:
        _LEGACY_KEPT_SAID.add(True)
        _log.info(f"reference source: person folders not built — {os.path.basename(_b.LEGACY_CATALOG)} lies in "
                  f"{_b.PERSON_DIR}/, the legacy stock stays in place so the earlier version runs again on this data "
                  "folder (said once per process)")
    return True


def _wanted(cfg):
    """-> {(Person, Dateiname): ref_id} aller Saetze, die in den Personenordner gehoeren."""
    p = _b.paths(cfg)
    wanted = {}
    entries = _lesen.catalog_entries(cfg)[1]
    _lesen._heads_prefill(p, _lesen._places_of(entries, _lesen.in_matrix))   # Koepfe aus der Lese-Kopie (D2 Punkt 2)
    for ref_id, entry in entries.items():
        if not _lesen.in_matrix(entry):
            continue
        top = _lesen.head(p, ref_id)[2]
        name = ((top or {}).get("teile") or {}).get("profil")
        if name:
            wanted[(entry["bindung"]["person"], ref_id + name[len(_b.PROFILE_STEM):])] = ref_id
    return wanted


def _stale(p, wanted):
    """-> Liste 'Person/Datei' der vom Modul gemachten Dateien, die nicht mehr dorthin gehoeren."""
    stale = []
    try:
        persons = sorted(os.listdir(p["persons"]))
    except FileNotFoundError:
        return stale
    for person in persons:
        folder = os.path.join(p["persons"], person)
        if person.startswith(".") or not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if _DERIVED_RE.fullmatch(name) and (person, name) not in wanted:
                stale.append(f"{person}/{name}")
    return stale


def _to_archive(p, rel):
    """Eine veraltete abgeleitete Datei 'Person/Datei' nach state/archiv/personenordner/ verschieben
    (Stufe E2N Punkt 4); liegt dort schon eine, bekommt die neue einen Zeitanhang, nichts wird
    ueberschrieben oder geloescht. -> Zielpfad relativ zum Archiv."""
    person, name = rel.split("/", 1)
    folder = os.path.join(p["person_archive"], person)
    os.makedirs(folder, exist_ok=True)
    stem, ext = os.path.splitext(name)
    target, n = name, 0
    while os.path.lexists(os.path.join(folder, target)):
        n += 1
        target = f"{stem}.{time.strftime('%Y%m%d-%H%M%S')}{'' if n == 1 else f'-{n}'}{ext}"
    os.rename(os.path.join(p["persons"], person, name), os.path.join(folder, target))
    return f"{person}/{target}"


def build_person_folders(cfg, follow=False):
    """Den abgeleiteten Personenordner <data_dir>/faces/<Person>/<ref_id>.<Endung> aus Saetzen und
    Katalog (neu) bauen; veraltete Kopien wandern ins Archiv (F2).
    Steht der Umzug aus oder ist er rot (Bauauftrag E4-3), ist faces/ der Altbestand: laut abgelehnt (WARNING),
    nichts geschrieben, die Rueckgabe traegt abgelehnt mit Grund. Liegt danach der Katalog alt in faces/ (Bauplan
    analysen/bauplan_rueckweg_010.md, R-E2; auch nach dem Umzug), ebenso abgelehnt mit LEGACY_KEPT_REASON, nichts in
    faces/ geschrieben und nichts ins Archiv verschoben; eine INFO-Zeile einmal je Prozess (_legacy_kept).
    follow (E4-3, Entscheid 6): der Aufruf nach einer Aenderung (archive, rename_person, after_restore, Uebernahme)
    zieht den Ordner nach, sobald kein Umzug aussteht und kein Katalog alt liegt (Nachtrag E4-3: nach dem gruenen
    Umzug und auf einer frischen Anlage ohne Altbestand), vorher still nichts; ein Fehler beim Bauen steht dann als
    ERROR im Log und macht die Aenderung davor nicht rueckgaengig.
    -> dict geschrieben, unveraendert, veraltet (Person/Datei), archiviert (Pfade im Archiv), ausgelassen;
    mit follow None, wenn nichts gebaut wurde."""
    p = _b.paths(cfg)
    if follow:
        if _alt.migration_pending(p) or _legacy_kept(p):
            return None
        try:
            return build_person_folders(cfg)
        except (_b.RefquelleError, OSError) as exc:
            _log.error(f"reference source: person folders not updated after a change "
                       f"({type(exc).__name__}: {getattr(exc, 'strerror', None) or 'refused'})")
            return None
    if _alt.migration_pending(p):
        _log.warning(f"reference source: person folders not built — {_b.PERSON_DIR}/ still holds the legacy stock "
                     "before the migration (pending or red); it stays untouched")
        return {"geschrieben": [], "unveraendert": 0, "veraltet": [], "archiviert": [], "ausgelassen": [],
                "abgelehnt": "migration pending or red"}
    if _legacy_kept(p):
        return {"geschrieben": [], "unveraendert": 0, "veraltet": [], "archiviert": [], "ausgelassen": [],
                "abgelehnt": LEGACY_KEPT_REASON}
    written, same, skipped = [], 0, []
    with _b.locked(p):
        wanted = _wanted(cfg)
        for (person, name), ref_id in sorted(wanted.items()):
            image = _lesen.read_image(cfg, ref_id, "profil")
            if image is None or image["fehler"] is not None:
                skipped.append({"ref_id": ref_id, "grund": (image or {}).get("fehler") or "not visible"})
                continue
            target = os.path.join(p["persons"], person, name)
            try:
                with open(target, "rb") as f:
                    if _b.sha256(f.read()) == _b.sha256(image["daten"]):
                        same += 1
                        continue
            except FileNotFoundError:
                pass
            _atomar.bytes_schreiben(target, image["daten"])
            written.append(f"{person}/{name}")
        stale = _stale(p, wanted)
        archived = [_to_archive(p, rel) for rel in stale]
    if skipped:
        _log.warning(f"reference source: person folders — {len(skipped)} set(s) left out")
    _log.info(f"reference source: person folders built — {len(written)} written, {same} unchanged, "
              f"{len(archived)} outdated derived file(s) moved to {_b.PERSON_ARCHIVE_DIR}")
    return {"geschrieben": written, "unveraendert": same, "veraltet": stale, "archiviert": archived,
            "ausgelassen": skipped}


def archive(cfg, ref_id, reason):
    """Einen Satz archivieren (I1): Katalogzeile (Bindung aus, sonst Statuszeile mit Grund), dann den
    Ordner nach state/archiv/refquelle/ verschieben; nichts wird geloescht. -> {"ref_id", "verschoben"}."""
    p = _b.paths(cfg)
    if not (isinstance(reason, str) and reason.strip()):
        _b.fail("reference source: archiving needs a reason — nothing done")
    with _b.locked(p):
        path, place = _b.set_place(p, ref_id)
        if place == _b.PLACE_ARCHIVE:
            _log.info(f"reference source: set {ref_id} is already in the archive — nothing done")
            return {"ref_id": ref_id, "verschoben": False}
        if path is None:
            _b.fail(f"reference source: no set {ref_id} to archive")
        entry = _lesen.catalog_entries(cfg)[1].get(ref_id)
        if entry is None:
            _b.fail(f"reference source: set {ref_id} has no catalog line — not archived")
        if entry["bindung"].get("person"):
            line = _katalog.make_line(ref_id, "bindung", {"person": entry["bindung"]["person"],
                                                          "aktiv": False, "grund": reason})
        else:
            line = _katalog.make_line(ref_id, "status", {"status": entry["status"].get("status"),
                                                         "grund": reason})
        _katalog.append_locked(p, line)
        os.makedirs(p["archive"], exist_ok=True)
        os.rename(path, os.path.join(p["archive"], ref_id))
    _log.info(f"reference source: set {ref_id} archived ({reason})")
    build_person_folders(cfg, follow=True)       # E4-3: der abgeleitete Personenordner zieht nach (Entscheid 6)
    return {"ref_id": ref_id, "verschoben": True}


RENAMED_REASON = "umbenannt"                 # Grund der Bindung-Zeilen eines Umbenennens (E3b-3b)


def rename_person(cfg, old, new):
    """Alle aktiven Referenzen (in_matrix) einer Person an den neuen Namen binden, je ref_id eine Bindung-Zeile
    (aktiv wahr, Grund umbenannt, alter Dateiname bleibt), unter der Sperre; Saetze und Kandidaten bleiben unberuehrt.
    -> Zahl der geschriebenen Zeilen; ein ungueltiger neuer Name ist laut abgelehnt, nichts geschrieben."""
    if not _katalog._person_ok(new):
        _b.fail("reference source: catalog line not written, missing or invalid: bindung.person "
                "(not a valid person name)")
    p = _b.paths(cfg)
    with _b.locked(p):
        own = [(e["bindung"].get("ts") or 0, ref_id) for ref_id, e in _lesen.catalog_entries(cfg)[1].items()
               if _lesen.in_matrix(e) and e["bindung"]["person"] == old]
        # aelteste Bindung zuerst: die neuen Zeilen behalten so die Reihenfolge „juengste Bindung zuerst"
        lines = [_katalog.make_line(ref_id, "bindung", {"person": new, "aktiv": True, "grund": RENAMED_REASON})
                 for _ts, ref_id in sorted(own)]
        for line in lines:
            _katalog.append_locked(p, line)
    _log.info(f"reference source: {len(lines)} active reference set(s) bound to the new name (renamed)")
    # Bauplan analysen/bauplan_koerperweg_neu.md KW2 Punkt 3: die Koerperbilder ziehen mit, erst nach der Sperre oben
    # (basis.locked ist nicht wiedereintrittsfaehig); ohne aktive Referenz lehnt der Aufrufer das Umbenennen ab, dann nicht
    if lines:
        _koerper.body_rename(cfg, old, new)
    build_person_folders(cfg, follow=True)       # E4-3: der abgeleitete Personenordner zieht nach (Entscheid 6)
    return len(lines)


def backup_paths(cfg):
    """Sicherungs-Auswahl (V1): der Katalog und alle Satz-Ordner mit Status referenz, altbestand oder nicht_ueberfuehrt
    (basis.BACKUP_STATUS, Nachtrag E4-3) in refquelle/, dazu jeder an eine Unbekannt-Identitaet gebundene (W7); andere
    Kandidaten und Verworfene nicht; dazu aus der Schublade der Koerperbilder die Zeilen-Datei und die Bilder offen und
    gueltig (koerper.backup_rel, Bauplan analysen/bauplan_koerperweg_neu.md KW2 Punkt 3). -> Liste von Pfaden relativ
    zum data_dir."""
    p = _b.paths(cfg)
    rel = [os.path.join(_b.SOURCE_DIR, _b.CATALOG_FILE)] if os.path.exists(p["catalog"]) else []
    for ref_id, entry in sorted(_lesen.catalog_entries(cfg)[1].items()):
        if ((entry["status"].get("status") in _b.BACKUP_STATUS or _lesen.unknown_bound(entry))
                and entry.get("ort") == _b.PLACE_SOURCE):
            rel.append(os.path.join(_b.SOURCE_DIR, ref_id))
    return rel + _koerper.backup_rel(cfg)


def after_restore(cfg):
    """Nach einer Wiederherstellung (Stufe E3 Punkt 4, V1): jede Katalogzeile mit Status kandidat oder verworfen, deren
    Satz weder in refquelle/ noch im Archiv liegt, bekommt die Statuszeile verworfen mit Grund „nicht in der Sicherung";
    ein an eine Unbekannt-Identitaet gebundener nie (W7).
    -> Zahl der geschriebenen Zeilen; Referenzen, Altbestand und Gebundene ohne Satz bleiben eine Stoerung wie bisher."""
    p = _b.paths(cfg)
    lines = []
    with _b.locked(p):
        for ref_id, entry in sorted(_lesen.catalog_entries(cfg, quiet=True)[1].items()):
            if (entry["status"].get("status") not in _b.NOT_IN_BACKUP_STATUS or _lesen._expired(entry)
                    or _lesen.unknown_bound(entry)):
                continue
            if _b.set_place(p, ref_id)[0] is None:
                lines.append(_katalog.make_line(ref_id, "status", {"status": _b.DISCARDED,
                                                                   "grund": _b.NOT_IN_BACKUP_REASON}))
        for line in lines:
            _katalog.append_locked(p, line)
    _log.info(f"reference source: after the restore {len(lines)} candidate or discarded catalog line(s) without a "
              f"set marked discarded ({_b.NOT_IN_BACKUP_REASON})")
    build_person_folders(cfg, follow=True)       # E4-3: der abgeleitete Personenordner zieht nach (Entscheid 6)
    return len(lines)


def unknown_release(cfg, ref_ids, reason):
    """Die Unbekannt-Bindung von Saetzen loesen (Entscheid 10, W4): je aktiv gebundenem Satz eine Zeile der Art unbekannt
    mit aktiv falsch, derselben uid und dem Grund. -> Zahl der Zeilen (nicht gebundene zaehlen nicht)"""
    (uid_field, active_field), (reason_field,) = _katalog.ARTS[_katalog.UNKNOWN_KIND]
    entries = _lesen.catalog_entries(cfg, quiet=True)[1]
    pairs = [(ref_id, {uid_field: entries[ref_id][_katalog.UNKNOWN_KIND][uid_field], active_field: False,
                       reason_field: reason})
             for ref_id in dict.fromkeys(ref_ids) if ref_id in entries and _lesen.unknown_bound(entries[ref_id])]
    return _katalog.append_kind(cfg, pairs, _katalog.UNKNOWN_KIND) if pairs else 0


def unknown_rebind(cfg, old_uid, new_uid):
    """Alle Mitglieder der Unbekannt-Identitaet old_uid an new_uid haengen (umhaengen, je Satz eine Zeile aktiv wahr).
    -> Zahl der Zeilen"""
    ref_ids = [ref_id for ref_id, _eid in _lesen.unknown_members(cfg).get(old_uid, [])]
    return _katalog.unknown_bind(cfg, ref_ids, new_uid) if ref_ids else 0


def unknown_rebind_sets(cfg, old_uid, new_uid, ref_ids):
    """Einzelne Mitglieder der Unbekannt-Identitaet old_uid nach ref_id an new_uid haengen, im Stil von unknown_rebind (Bauplan
    analysen/bauplan_aehnlich.md Entscheid 26, W7 V7: „nicht P“ einer Auswahl); Saetze, die nicht an old_uid haengen, zaehlen
    nicht. -> Zahl der Zeilen"""
    wahl = set(ref_ids)
    ids = [ref_id for ref_id, _eid in _lesen.unknown_members(cfg).get(old_uid, []) if ref_id in wahl]
    return _katalog.unknown_bind(cfg, ids, new_uid) if ids else 0
