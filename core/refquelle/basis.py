"""Grundteile der Referenz-Quelle: Namen auf der Platte, Config, Sperre, Pruefsummen, Stoerungsliste.

Teil des Pakets core/refquelle (Herkunft, Zweck und Grenzen im Kopf von core/refquelle/__init__.py).
Hier stehen die Namen der Ordner und Dateien, die Status-Werte und die Felder der
Rechenwerk-Kennung EINMAL; die anderen Teile des Pakets lesen sie von hier.
"""
import contextlib
import fcntl
import hashlib
import os
import re
import threading
import time

from core import logbuch as _logbuch

_log = _logbuch.logger(__name__)

# ------------------------------------------------------------------ Namen auf der Platte
SOURCE_DIR = "refquelle"                     # <data_dir>/refquelle/<ref_id>/ (Entscheid 5)
CATALOG_FILE = "katalog.jsonl"               # <data_dir>/refquelle/katalog.jsonl (Entscheid 10)
# Lese-Kopie (Bauplan analysen/bauplan_lesen_drei_dateien.md, Entscheide E1, E2, Stufe D1): je geschriebenem Satz eine
# anhaengende Zeile mit Kopf und Fingerabdruck neben dem Katalog; nur der Schreibweg des Moduls schreibt sie (kopie.py).
READ_COPY = "lesekopie.jsonl"                # <data_dir>/refquelle/lesekopie.jsonl
# Feld der Statuszeile und der Kopiezeile: die Fassung eines Satzes, ein Zaehler je Satz ab 1 (E1); ein Katalogeintrag
# ohne das Feld (Bestand vor der Lese-Kopie, Zeilen einer aelteren Version) gilt als Fassung 1.
VERSION_FIELD = "fassung"
FIRST_VERSION = 1
# So viele Saetze haengt der Nachtrag (kopie.fill) je Griff der Schreib-Sperre an (E4, D1 Punkt 5). Gesetzter Wert, nicht
# gemessen: das Halten der Sperre waechst mit ihm (ein Anhaengen mit fsync je Paket), die Zahl der Griffe faellt.
FILL_BATCH = 100
LOCK_FILE = ".sperre"                        # Dateisperre der Schreiber (Muster pool_lock)
HELPER_PREFIX = ".neu-"                      # Hilfsordner eines Satzes, bis er umbenannt ist
ARCHIVE_DIR = os.path.join("state", "archiv", "refquelle")   # Entscheid 19, I1
PERSON_DIR = "faces"                         # abgeleiteter Personenordner (Entscheid 6)
PERSON_ARCHIVE_DIR = os.path.join("state", "archiv", "personenordner")   # veraltete Kopien (F2)
SOURCE_JSON = "quelle.json"
FILE_112 = "rechen112.png"
FILE_FINGERPRINT = "fingerabdruck.npy"
FILE_PERSON = "person.png"
PROFILE_STEM = "profil"                      # profil.png oder profil.<Endung der Originaldatei>
# Schublade der Koerperbilder (Bauplan analysen/bauplan_koerperweg_neu.md, Stufe KW2 Punkt 1; Teil koerper.py):
# refquelle/koerperbilder/<bild_id>.png und die Zeilen-Datei darin. Der Ordnername passt nicht zu REF_ID_RE, darum sehen
# set_folders und set_place ihn nicht: Matrix, Personenliste und Export bleiben unberuehrt.
BODY_DIR = "koerperbilder"
BODY_FILE = "koerperbilder.jsonl"
BODY_STATES = ("offen", "gueltig", "verworfen")   # Zustand eines Koerperbilds; die letzte Zeile je bild_id gilt
# Papierkorb (Bauplan analysen/bauplan_datenordner_klein.md, Baustein „Papierkorb"): <data_dir>/papierkorb/<JJJJ-MM-TT>/,
# darin herausgenommene Zeilen je Datei als <name>_entfernt.jsonl (papierkorb.py)
TRASH_DIR = "papierkorb"
TRASH_LINES_SUFFIX = "_entfernt.jsonl"
# Das fruehere Nutzungsjournal (Bauplan analysen/bauplan_katalog_lebenszyklus.md Stufe LK1), entfernt mit Bauplan
# analysen/bauplan_weniger_schreiben_d.md Stufe D1 (Modul unter archiv/nutzungsjournal/): nur noch sein Name, damit der
# Wartungsschritt eine liegende Datei samt Sperrdatei einmal in den Papierkorb legt (papierkorb.trash_old_usage_journal).
OLD_USAGE_JOURNAL = os.path.join("state", SOURCE_DIR, "nutzung.jsonl")

# ------------------------------------------------------------------ Namen des Altbestands (Ist 1 des Bauplans)
# Die heutigen Bestaende, die der Umzug (Stufe E4) ueberfuehrt; gelesen nur vom Alt-Leser (altbestand.py,
# Entscheid 13). Pfade relativ zum data_dir; Felder je Bestand: analysen/refquelle_inventur.md Tabelle 2.
LEGACY_CATALOG = os.path.join(PERSON_DIR, "refs_meta.jsonl")      # Katalog alt (Inventur 2.2)
LEGACY_MEASURES = os.path.join(PERSON_DIR, "refs_mess.json")      # Messwerte (2.3)
LEGACY_QS = os.path.join("learn", "refs_qs.json")                  # QS-Befund (2.4)
LEGACY_MATRICES = os.path.join("clips", "refcache.npz")            # Matrizen-Datei (2.5)
LEGACY_DESELECTED = os.path.join("state", "sync_abwahl.json")      # Export-Merker Abwahl (2.6)
LEGACY_REJECTED = os.path.join("state", "sync_ablehnungen.json")   # Export-Merker Ablehnung (2.6)
LEGACY_EXPORT_REPORT = os.path.join("state", "sync_export_bericht.json")   # Export-Bericht (2.6)
LEGACY_RENAME_PREFIX = ".rename-"            # liegengebliebener Zwischenordner des alten Umbenennens (I15)
FILE_MISSING_REASON = "Datei fehlt"          # Grund einer aktiven Katalogzeile ohne Bilddatei (I12)
# Grund eines Eintrags ohne Fingerabdruck (Alt-Leser, Umzug); seit Fix 0.1.1.013 Stufe F5 hier, weil die Auswahl
# „Saetze ohne Zahl, rechenbar" (lesen.computable_sets) genau diesen Grund allein verlangt.
REASON_NO_FINGERPRINT = "kein Fingerabdruck"

# ------------------------------------------------------------------ Aelterer Aufbau (I5, Bauauftrag I5)
# Der flache Aufbau des Datenordners vor dem Ordner-Umbau vom 22.07.2026: je Paar der alte Ort und der heutige Ort,
# relativ zum data_dir, in der Reihenfolge des frueheren Startschritts des Dienstes (der mit I5 entfaellt). Den aelteren
# Aufbau kennt seitdem nur der Alt-Leser: er erkennt ihn (lesend) und uebernimmt ihn als Schritt 0 des Umzugs.
OLDER_PERSON_DIR = "refs"                    # der aeltere Personenordner (heute faces/)
OLDER_LAYOUT = (
    (OLDER_PERSON_DIR, PERSON_DIR), ("cache", "clips"), ("anlernen", "learn"),
    ("enroll", os.path.join("learn", "enroll")),
    ("deckung.jsonl", os.path.join("state", "deckung.jsonl")),
    ("ground_truth.jsonl", os.path.join("state", "ground_truth.jsonl")),
    ("sublabel_writes.jsonl", os.path.join("state", "sublabel_writes.jsonl")),
    ("qs_bericht.json", os.path.join("state", "qs_bericht.json")), ("archiv", os.path.join("state", "archiv")),
    ("config.json", os.path.join("config", "config.json")),
    ("config_audit.jsonl", os.path.join("config", "config_audit.jsonl")),
)
OLDER_KIND = "aelterer_aufbau"               # Stoerungs-Art: ein alter Ort liegt noch (Bestand = der alte Ort)
OLDER_KIND_BLOCKED = "aelterer_aufbau_blockiert"   # ... und sein heutiger Ort traegt schon Daten
OLDER_REPORT_KEY = "aelterer_aufbau"         # Feld im Ergebnis des Alt-Lesers und Block im Bericht des Pruefmodus
OLDER_ADOPTION_KEY = "uebernahme"            # Feld in den Zahlen des Umzugs: verschoben, nicht_verschoben

# ------------------------------------------------------------------ Umzug (Stufe E4 Punkt 2, Bauauftrag E4-2)
MOVE_ARCHIVE_PREFIX = os.path.join("state", "archiv", "vor_refquelle_")   # + Datum (Entscheid 15)
MOVE_DONE_MARK = os.path.join("state", "refquelle_umzug_fertig.json")     # Fertig-Marke des Umzugs
# Eigenes Herkunftsfeld der Rechenwerk-Kennung eines Altbestand-Satzes (O556 b, I14): der Name des alten Bestands, aus
# dem der Fingerabdruck kommt (Katalog alt oder Matrizen-Datei). Kein Vergleichsfeld (nicht in ENGINE_COMPARED).
LEGACY_ORIGIN_FIELD = "altwert_quelle"
LEGACY_UNKNOWN = "unbekannt"                 # bewusste Luecke in Kennung, Herkunft und Geometrie eines Altbestand-Satzes
NO_CROP_REASON = "Altbestand ohne Ausschnitt"            # Grund im Satz: der Altbestand hat keinen Personenausschnitt
LEGACY_REMOVED_REASON = "im Altbestand entfernt"         # Grund beim Archivieren, wenn die alte Zeile keinen trug
# Bauauftrag E4-3 (O587 (1)): das Thema der Nachtrag-Zeile, die eine Katalogzeile ohne Satz traegt (Entscheid 21: kein
# Profilbild, kein Fingerabdruck); Lese-Stufe b erkennt daran, dass der Ordner mit Absicht fehlt (keine Stoerung).
NO_SET_THEME = "ohne_satz"
# Bauauftrag E4-3 (V2): solange der Umzug aussteht oder rot ist, nimmt das Modul keine neuen Saetze und Katalogzeilen an.
MIGRATION_PENDING_TEXT = ("reference source: migration pending/red: the module takes no new sets until the migration "
                          "is green")

# ------------------------------------------------------------------ Rechenschritt fuer fehlende Zahlen (Fix 0.1.1.013 F5)
# Bauplan analysen/bauplan_fix_0113.md Entscheid 5, Stufe F5: nach dem gruenen Umzug rechnet das Migrationsskript
# (core/rechenschritt.py) fuer Saetze mit Profilbild ohne Fingerabdruck die Zahlen aus dem Profilbild; das Modul
# vervollstaendigt den Satz (satz.complete_set) oder vermerkt „kein Gesicht" (satz.note_no_face).
COMPUTE_THEME = "rechnung_profilbild"        # Thema des Rechen-Vermerks (je Thema gilt die letzte Zeile)
NO_FACE_REASON = "kein Gesicht"              # Grund im Nachtrag: die Suche auf dem Profilbild fand kein Gesicht
# Grund im Nachtrag (Stufe F5 Punkt 6, N4): der Satz scheiterte an seinen Daten (Profilbild unlesbar, kein 112er, Satz
# abgelehnt); der gekuerzte Fehlergrund steht daneben in werte. Fuer dieses Modell wird der Satz nicht wieder gerechnet.
DATA_FAILED_REASON = "Datenfehler"
COMPLETED_REASON = "vervollstaendigt: Zahlen aus dem Profilbild gerechnet"   # Grund der Statuszeile referenz
# Standdatei des Rechenschritts (Schreiber core/rechenschritt.py, Leser umzug.migration_state fuer Log und /health);
# der Name traegt kein Pfad-Wort der Bestaende, damit der Schreiber ausserhalb des Moduls Regel D nicht trifft.
COMPUTE_STATE_FILE = os.path.join("state", "rechenschritt_stand.json")
# Phasen des Rechenschritts: laeuft, fertig und rot schreibt der Schreiber; offen (rechenbare Saetze liegen, kein Lauf)
# und keine (nichts zu rechnen, nie gelaufen) leitet migration_state ab.
COMPUTE_RUNNING, COMPUTE_DONE, COMPUTE_RED, COMPUTE_OPEN, COMPUTE_NONE = "laeuft", "fertig", "rot", "offen", "keine"

# ------------------------------------------------------------------ Werte des Vertrags
STATUS = ("kandidat", "referenz", "verworfen", "altbestand", "nicht_ueberfuehrt")   # Entscheid 19
REFERENCE, NOT_TAKEN_OVER = STATUS[1], STATUS[4]   # die zwei Status der Vervollstaendigung (Fix 0.1.1.013 F5)
MATRIX_STATUS = ("referenz", "altbestand")   # Lese-Stufe a, Personenordner (die Sicherung: BACKUP_STATUS)
DISCARDED = "verworfen"
# Die Status, deren Saetze nach der Angebotsfrist in den Papierkorb gehen (Bauplan analysen/bauplan_datenordner_klein.md,
# Stufe DK1 Punkt 1); referenz, altbestand und nicht_ueberfuehrt nie.
TRASH_STATUS = (STATUS[0], DISCARDED)
# Grund der Statuszeile des frueheren Verfalls (expire, mit Stufe DK1 durch papierkorb.trash_sets ersetzt); die Leser
# erkennen solche Zeilen weiter als Satz, der mit Absicht fehlt (GONE_REASONS).
EXPIRED_REASON = "verfallen"
# Grund der Statuszeile, die nach einer Wiederherstellung (Stufe E3 Punkt 4, I10, V1) ein Kandidat oder Verworfener
# bekommt, dessen Satz nicht in der Sicherung lag: die Zeile steht im Katalog, der Ordner fehlt mit Absicht.
NOT_IN_BACKUP_REASON = "nicht in der Sicherung"
NOT_IN_BACKUP_STATUS = ("kandidat", DISCARDED)   # die Status, deren Saetze die Sicherung nicht traegt (V1)
# Nachtrag E4-3 (V1, O588 (5)): die Status, deren Saetze die Sicherung traegt: referenz, altbestand und
# nicht_ueberfuehrt (sonst waeren diese Saetze nach einer Wiederherstellung eine Stoerung „satz missing").
BACKUP_STATUS = tuple(s for s in STATUS if s not in NOT_IN_BACKUP_STATUS)
GONE_REASONS = (EXPIRED_REASON, NOT_IN_BACKUP_REASON)   # verworfen ohne Ordner, mit Absicht: keine Stoerung
# Rechenwerk-Kennung an jeder Zahl (Konzept Abschnitt 1, Entscheid 4).
# QUELLE GEGEN DATEI (Bauplan analysen/bauplan_fix_0113.md Nachtrag 4, Eigentuemer 12.10.2026 20:09:55): modell_sha256
# ist die Pruefsumme der Datei, die das Rechenwerk geladen hat (eine abgeleitete Fassung hat eine andere);
# MODEL_SOURCE_FIELD ist die Pruefsumme der Quelldatei des Modells aus der Registry, fuer jedes Rechenwerk gleich. Das
# Modell-Sieb (lesen.model_sieve) vergleicht die Quelle, eine Kennung ohne das Feld (Saetze vor Fix 0.1.1.013) die Datei.
MODEL_SOURCE_FIELD = "modell_quelle_sha256"
ENGINE_FIELDS = ("modell", "modell_sha256", MODEL_SOURCE_FIELD, "rechenweg", "image_variante", "geraet",
                 "genauigkeit", "bibliothek", "batch")
# Die Felder, ueber die „gleich" entschieden wird (Stufe E2N Punkt 2). batch und image_variante
# bleiben gespeichert, zaehlen aber nicht: face_audit auf OpenVINO rechnet in Stufen 1, 2, 4, 8
# mit aufgefuellten Zeilen, die Stufe wechselt je Aufruf (Konzept Abschnitt 1).
ENGINE_COMPARED = ("modell", "modell_sha256", MODEL_SOURCE_FIELD, "rechenweg", "geraet", "genauigkeit", "bibliothek")
# Die Marke des Altbestands (Entscheid 14, Stufe E2N Punkt 1): der Umzug (E4) schreibt sie in
# dieses Feld der Rechenwerk-Kennung, weil der Rechenweg der alten Zahlen unbekannt ist. Ein Satz
# mit dieser Marke ist beim Lesen weder gleich noch fremd, sondern altbestand, und keine Stoerung.
LEGACY_FIELD = "rechenweg"
LEGACY_MARK = "Altbestand"
# Zustaende der Kennungspruefung beim Lesen (Stufe E2N Punkt 1).
STATE_SAME, STATE_LEGACY, STATE_FOREIGN = "gleich", "altbestand", "fremd"
ENGINE_STATES = (STATE_SAME, STATE_LEGACY, STATE_FOREIGN)
FINGERPRINT_DIM = 512                        # Form des Fingerabdrucks (Konzept Abschnitt 2 a)
REF_ID_RE = re.compile(r"[0-9a-f]{64}")      # sha256 hex (Entscheid 21)
DAY_S = 86400
# Bauplan analysen/bauplan_verbraucher_unbekannt.md Stufe V1a (Entscheide 10 und 11, W6, W21): die Gruende der Zeilen, mit
# denen der Verbraucher der Unbekannt-Stapel eine Bindung loest (Wiederholungsanalyse, Nachraeumen nach einem Abbruch).
UNKNOWN_REPLACED_REASON = "ersetzt durch die Wiederholungsanalyse des Ereignisses"
UNKNOWN_ORPHAN_REASON = "Identitaet fehlt (Abbruch vor der Identitaetszeile)"
PLACE_SOURCE = "refquelle"
PLACE_ARCHIVE = "archiv"


class RefquelleError(Exception):
    """Ein Aufruf, den das Modul ablehnt (Pflichtfeld, Config-Schluessel, unbekannte ref_id).
    Wenn der Fehler geworfen wird, steht die Meldung schon als ERROR im Log."""


def fail(text):
    """Laut ablehnen: ERROR ins Log, dann RefquelleError.
    -> kehrt nie zurueck."""
    _log.error(text)
    raise RefquelleError(text)


def config_value(cfg, key):
    """Einen Schluessel aus der uebergebenen Config lesen; kein eigener Werkswert.
    -> der Wert; fehlt er, laut abgelehnt."""
    if not isinstance(cfg, dict) or cfg.get(key) is None:
        fail(f"reference source: config key '{key}' is missing — nothing done")
    return cfg[key]


def paths(cfg):
    """Die Orte der Referenz-Quelle unter dem data_dir der Config.
    -> dict data, base, catalog, read_copy, archive, persons, person_archive (absolute oder wie in der Config)."""
    data = str(config_value(cfg, "data_dir"))
    base = os.path.join(data, SOURCE_DIR)
    return {"data": data, "base": base, "catalog": os.path.join(base, CATALOG_FILE),
            "read_copy": os.path.join(base, READ_COPY),
            "archive": os.path.join(data, ARCHIVE_DIR), "persons": os.path.join(data, PERSON_DIR),
            "person_archive": os.path.join(data, PERSON_ARCHIVE_DIR)}


def protected_dirs(cfg):
    """Die Orte der Referenz-Quelle, die kein Aufraeumer anfassen darf (I6): Saetze und Katalog, Archiv der Saetze,
    Archiv des Personenordners.
    -> Tupel absoluter Pfade: refquelle/, state/archiv/refquelle/, state/archiv/personenordner/."""
    p = paths(cfg)
    return tuple(os.path.abspath(p[k]) for k in ("base", "archive", "person_archive"))


@contextlib.contextmanager
def locked(p):
    """Exklusive Dateisperre (flock) fuer jeden Schreibvorgang, ueber Prozesse und Faeden.
    -> Kontext; der zweite Schreiber wartet, bis der erste fertig ist. Nach dem Freigeben eine DEBUG-Zeile mit
    Warten auf die Sperre und Halten (Bauplan analysen/bauplan_vorlauf_diagnose.md, Stufe D1, Stempel 8)."""
    os.makedirs(p["base"], exist_ok=True)
    with open(os.path.join(p["base"], LOCK_FILE), "a") as f:
        t0 = time.monotonic()
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        t1 = time.monotonic()
        try:
            yield
        finally:
            t2 = time.monotonic()
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    _log.debug(f"timing reference source lock: wait {(t1 - t0) * 1000.0:.1f} ms, held {(t2 - t1) * 1000.0:.1f} ms, "
               f"thread {threading.current_thread().name}")


def leftover_helpers(p):
    """Liegengebliebene Hilfsordner abgebrochener Schreibvorgaenge zaehlen, ohne sie anzufassen
    (Stufe E2N Punkt 3). -> Zahl; None, wenn gerade ein Schreiber baut (dann ist nicht zu trennen)."""
    try:
        names = os.listdir(p["base"])
    except FileNotFoundError:
        return 0
    try:
        f = open(os.path.join(p["base"], LOCK_FILE), "rb")
    except FileNotFoundError:                 # nie ein Schreiber dieses Moduls: niemand baut gerade
        return sum(n.startswith(HELPER_PREFIX) for n in names)
    with f:
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return None
        try:
            return sum(n.startswith(HELPER_PREFIX) for n in os.listdir(p["base"]))
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def sha256(data):
    """Pruefsumme von Bytes.
    -> sha256 als Hex-Text."""
    return hashlib.sha256(data).hexdigest()


def set_place(p, ref_id):
    """Wo ein Satz liegt: in refquelle/ oder im Archiv. Hilfsordner zaehlen nie.
    -> (Pfad, PLACE_SOURCE oder PLACE_ARCHIVE) oder (None, None)."""
    if not (isinstance(ref_id, str) and REF_ID_RE.fullmatch(ref_id)):
        return None, None
    for base, place in ((p["base"], PLACE_SOURCE), (p["archive"], PLACE_ARCHIVE)):
        path = os.path.join(base, ref_id)
        if os.path.isdir(path):
            return path, place
    return None, None


def set_folders(p):
    """Die Orte aller Saetze aus je einer Ordnerliste, erst refquelle/, dann Archiv (Bauplan analysen/bauplan_startlesung.md
    Stufe S2): nur Namen nach REF_ID_RE, refquelle/ gewinnt wie in set_place. Ein Satz, den archive zwischen den Listen
    verschiebt, steht so in mindestens einer. Bewusst kein is_dir(): ohne d_type waere das ein stat je Eintrag.
    -> {ref_id: PLACE_SOURCE oder PLACE_ARCHIVE}; ein fehlender Ordner heisst leer, jeder andere Lesefehler geht an den
    Aufrufer."""
    places = {}
    for base, place in ((p["base"], PLACE_SOURCE), (p["archive"], PLACE_ARCHIVE)):
        try:
            names = os.listdir(base)
        except FileNotFoundError:
            continue
        for name in names:
            if REF_ID_RE.fullmatch(name):
                places.setdefault(name, place)
    return places


# ------------------------------------------------------------------ Stoerungsliste (prozesslokal; /health liest sie nicht)
_DISTURBANCES = {}
_DLOCK = threading.Lock()


def report(p, ref_id, part, kind, text):
    """Eine Stoerung festhalten (fehlt, Pruefsumme, fremde Kennung, unlesbar); neu oder
    geaendert heisst eine WARNING-Zeile. -> None."""
    key = (p["data"], ref_id, part)
    entry = {"zeit": time.time(), "ref_id": ref_id, "teil": part, "art": kind, "text": text}
    with _DLOCK:
        old = _DISTURBANCES.get(key)
        _DISTURBANCES[key] = entry
    if old is None or (old["art"], old["text"]) != (kind, text):
        _log.warning(f"reference source: {kind} — set {ref_id} part {part}: {text}")


def clear(p, ref_id, part):
    """Eine Stoerung aufheben, weil dieselbe Pruefung jetzt bestanden ist; das sagt eine INFO-Zeile.
    -> None."""
    with _DLOCK:
        old = _DISTURBANCES.pop((p["data"], ref_id, part), None)
    if old is not None:
        _log.info(f"reference source: resolved — set {ref_id} part {part} ({old['art']})")


def disturbances(cfg):
    """Die offenen Stoerungen dieses data_dir in diesem Prozess, aelteste zuerst (/health liest sie nicht).
    -> Liste von dict zeit, ref_id, teil, art, text."""
    data = paths(cfg)["data"]
    with _DLOCK:
        found = [dict(e) for (d, _r, _t), e in _DISTURBANCES.items() if d == data]
    return sorted(found, key=lambda e: e["zeit"])
