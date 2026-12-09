"""core.refquelle — das eine Modul fuer Speichern und Lesen der Referenzen (Referenz-Quelle).

HERKUNFT: Bauplan analysen/bauplan_refquelle_einbau.md, Stufen E2 und E2N, mit den Entscheiden 1 bis 21,
I1 bis I15 und V1 bis V4 (Eigentuemer 06.10.2026); Konzept analysen/konzept_referenzquelle.md
Abschnitte 1 bis 4; Felder der heutigen Bestaende aus analysen/refquelle_inventur.md Tabelle 2.
Der Eigentuemer 06.10.2026 13:04:23: „jede Funktion in meinem Programm muss über diese neue Funktion aus der
Bibliothek lesen und auch schreiben, nichts daran vorbei."

ZWECK: Aufrufer importieren nur dieses Paket (`from core import refquelle`). Hier stehen
Ordneraufbau, Dateinamen, Felder, Pruefsummen-Verfahren und Lese-Regeln, und nur hier. Das Modul
rechnet nichts (keine Modelle, kein Schneiden): es prueft, hasht und speichert, was der Aufrufer
liefert; die Regel „erst Bild, dann Zahl" und der Filter, was gespeichert wird, liegen beim
Aufrufer. Es entscheidet nichts ueber Export und spricht nicht mit Frigate.

AUFBAU AUF DER PLATTE (alles unter dem data_dir der uebergebenen Config):
    refquelle/<ref_id>/            ein Satz, unveraenderlich (Entscheid 10), ohne Personennamen (I9):
        rechen112.png              112 x 112, verlustfrei; ref_id = sha256 dieser Bytes (Entscheid 21)
        fingerabdruck.npy          512 x float32, L2-normiert (Entscheid 3)
        profil.png | profil.<Endung>   Profilbild; auf dem Datei-Weg die Originaldatei
        person.png                 Personenausschnitt (Entscheid 2); fehlt er, steht der Grund in quelle.json
        quelle.json                Herkunft, Rechenwerk-Kennung, Messwerte mit Kennung, Pruefsummen
    refquelle/katalog.jsonl        anhaengend je ref_id: Bindung, Status, Urteile, Nachtraege, Export-Merker
    refquelle/lesekopie.jsonl      anhaengend je geschriebenem Satz: Kopf und Fingerabdruck (abgeleitet, Stufe D1)
    refquelle/.sperre              Dateisperre der Schreiber
    refquelle/.neu-<ref_id>-*      Hilfsordner eines Satzes im Bau; keine Lese-Stufe sieht ihn
    state/archiv/refquelle/<ref_id>/   archivierte Saetze (I1); liegt mit state/ in der Sicherung
    refquelle/koerperbilder/       die Schublade der Koerperbilder (Teil koerper, Namen basis.BODY_DIR und BODY_FILE)
    faces/<Person>/<ref_id>.<Endung>   abgeleitete Kopie des Profilbilds, nur Anzeige und Export (Entscheid 6)
    state/archiv/personenordner/<Person>/<Datei>   veraltete abgeleitete Kopien (Stufe E2N Punkt 4)

KENNUNGSPRUEFUNG (Stufe E2N Punkte 1 und 2): beim Lesen ist ein Satz gegen das laufende
Rechenwerk gleich, altbestand oder fremd. Verglichen werden nur die Felder basis.ENGINE_COMPARED;
batch und image_variante stehen in der Kennung, zaehlen aber nicht. Die Marke des Altbestands
steht an einer Stelle (basis.LEGACY_FIELD = "rechenweg", basis.LEGACY_MARK = "Altbestand"); der
Umzug (E4) schreibt sie. Altbestand ist keine Stoerung, Lese-Stufe a zaehlt ihn (fuer /health, E3).

TEILE DES PAKETS (je Teil eine Datei): basis (Namen, Config, Sperre, Pruefsummen, Stoerungsliste),
satz (Schreiben eines Satzes, Pflichtfelder im Kopf dort), katalog (Zeilen, Stand-Kennung),
lesen (Lese-Stufen a bis d), ablage (Personenordner, Archivieren, Sicherungs-Auswahl), papierkorb (nie gewaehlte
Saetze nach der Angebotsfrist samt Katalogzeilen in den Papierkorb, Leeren nach der Papierkorbfrist; Bauplan
analysen/bauplan_datenordner_klein.md Stufe DK1: trash_sets, trash_lines, trash_dir, empty_trash, dazu catalog_ref_ids
fuer die strenge Lesekontrolle der Anlern-Warteschlange und der Gruppenaufloesung, Nachtrag 28.10.; ersetzt expire;
dazu trash_old_usage_journal, das fruehere Nutzungsjournal einmal in den Papierkorb, Bauplan
analysen/bauplan_weniger_schreiben_d.md Stufe D1),
altbestand (Alt-Leser und Pruefmodus, Stufe E4 Punkt 1; der einzige Teil, der den alten Aufbau kennt, Entscheid 13),
umzug (der Umzug in vier Schritten, Stufe E4 Punkt 2; liest den alten Aufbau nur ueber den Alt-Leser und schreibt ueber
den zweiten Schreibweg satz.write_legacy_set), kopie (die Lese-Kopie refquelle/lesekopie.jsonl: je Satz eine anhaengende
Zeile mit Kopf und Fingerabdruck, geschrieben nur vom Schreibweg, verdichtet im Papierkorb-Zug, nachgetragen vom Dienst
nach dem Start; die Lese-Stufen a und b und die anderen Leser nehmen Kopf und Fingerabdruck von dort und lesen nur einen
Satz ohne gueltige Zeile laut aus seinem Ordner; Bauplan analysen/bauplan_lesen_drei_dateien.md Stufen D1 bis D3),
koerper (die Schublade der Koerperbilder, Bauplan analysen/bauplan_koerperweg_neu.md Stufe KW2: je Bild ein PNG und eine
Zeile mit Person, Ereignis, Zeit, Bildnummer, Ansicht, Ankerwert, Fingerabdruck und Zustand offen, gueltig oder verworfen;
der Ordner passt nicht zu basis.REF_ID_RE, kein Leser der Gesichter sieht ihn; auch dieser Teil rechnet nichts, Bild und
Fingerabdruck liefert der Aufrufer).

DIE OEFFENTLICHEN FUNKTIONEN (Bezeichner englisch nach AGENTS.md Abschnitt 4; die Woerter des
Bauplans in Klammern): write_set (Satz schreiben), append (Katalogzeile), state_id
(Stand-Kennung), read_matrix, read_catalog, read_set, read_image (Lese-Stufen a, b, c, d), persons_view (Lese-Stufe e
„Personen": je Person die ref_ids ihrer Referenzen, einmal je Referenz-Stand, ohne Kopie; Bauplan
analysen/bauplan_namensliste.md N1), copies_fill (was der Lese-Kopie fehlt, aus den Saetzen nachtragen, mit Pruefrunde
per os.stat, danach die Koepfe aus der Kopie in den Kopf-Speicher; der Nachlauf des Dienstes nach dem Start, an der
Stelle des frueheren heads_warm; Bauplan analysen/bauplan_lesen_drei_dateien.md D1 Punkt 5 und D3 Punkt 1),
copies_state (der Zustand der Lese-Kopie in diesem Prozess aus dem Speicher: Zeilen, fehlende Saetze nach dem
Nachtrag, Phase, Rueckfaelle auf die Saetze, letzter Fehler; der Block lesekopie in /health des Dienstes, rot nur bei
einem Fehler; D2 Punkt 7),
model_sieve (Sieb der Lese-Stufe a nach Modell, fuer jeden Leser der Matrix, E3b-1a; mit einer
Kennung, die nur den Modellnamen traegt, allein nach dem Namen, J11), person_matrices (der Lese-Weg
der Leser ausserhalb des Worker-Dienstes: read_matrix mit engine None, also ohne Zustandsurteil und
ohne Stoerung, Zustand STATE_UNCHECKED, gesiebt nur nach Modellname, je Person gruppiert; J11, E3b-1b),
disturbances (prozesslokale Stoerungsliste; /health liest sie nicht), build_person_folders (abgeleiteter Personenordner),
archive (archivieren), rename_person (alle aktiven Referenzen einer Person an einen neuen Namen binden,
Bindung-Zeilen, kein Satz angefasst; E3b-3b), backup_paths (Sicherungs-Auswahl; die Vollsicherung
/backup_voll und der Support-Bereich faces lesen sie, E3d), after_restore (nach einer Wiederherstellung: Kandidaten-
und Verworfen-Zeilen ohne Satz bekommen die Statuszeile verworfen mit Grund „nicht in der Sicherung", Lese-Stufe b
meldet sie dann nicht als fehlend; E3d), protected_dirs
(die geschuetzten Orte fuer die Sperrliste des Nachtjobs, I6, E3c-2), gate_names (die Personennamen der Namens-Gates
aus Lese-Stufe b, dazu die Personenordner des Altbestands, solange dessen Katalog liegt, vor dem Umzug laut; I7, E3c-3),
read_legacy (der
Alt-Leser: die Bestaende aus Ist 1 je (Person, Datei) zusammengefuehrt nach I11, I12, I14, I15, mit ref_id nach
Entscheid 21 und Stoerungen je Bestand; schreibt nichts; E4-1), legacy_check (der Pruefmodus: Zahlen des Altbestands
ohne Namen, Groesse von refquelle/ und der Sicherung nach V1, genau ein Bericht unter state/; E4-1), write_legacy_set
(der zweite Schreibweg: ein Altbestand-Satz, Teile duerfen fehlen, Kennung mit der Marke des Altbestands, Katalogzeilen
mit der Statuszeile zuletzt; nur der Umzug benutzt ihn; E4-2), migrate (der Umzug: Soll und Kopie ins Archiv
state/archiv/vor_refquelle_<Datum>/, Saetze schreiben wieder aufnehmbar, Ist gegen Soll, bei gruen Fertig-Marke, die alten
Orte bleiben liegen (Rueckweg auf 0.1.1.010); Themen- und Merker-Namen vom Aufrufer; E4-2; seit E4-3 danach der
abgeleitete Personenordner), migration_state (der Zustand des Umzugs aus den Dateien unter state/: gruen, laeuft, rot,
ausstehend, kein_altbestand, fuer Log, /health und die Ampel; E4-3), migration_summary (ein Ergebnis von migrate gekuerzt
und ohne Namen fuer /health und die Job-Antwort des Workers; E4-3), body_add, body_state, body_read, body_rename,
body_remove_person, body_age, body_event_done und body_events (die Schublade der Koerperbilder: Bild ablegen, Zustand
setzen, lesen aus genau einer Datei, umbenennen, eine Person ins Archiv, Alterung in den Papierkorb, ein bearbeitetes
Ereignis ohne Bild festhalten, alle bearbeiteten Ereignisse; Teil koerper, Stufe KW2; rename_person ruft body_rename nach
seiner Sperre, backup_paths nimmt Zeilen-Datei und Bilder offen und gueltig mit), body_image und body_remove (die
PNG-Bytes eines Bilds der Schublade fuer die Seite, ein einzelnes Bild ins Archiv; Stufe KW4 Punkt 4), caller_names (die Themen-Namen der Aufrufer fuer
migrate an einer Stelle: Unterbefehl umzug, Worker-Auftrag; Nachtrag E4-3). Ob der Bestand noch alt ist, beantwortet
EINE Funktion, altbestand.still_legacy (Fix 0.1.1.013 Stufe F1, Entscheid 1): keine Fertig-Marke und ein alter Bestand
(Katalog alt oder refs/; weder eine Bilddatei ohne Pruefsummen-Namen im Personenordner noch die Matrizen-Datei allein
zaehlen, Nachtraege 12.10.2026 12:55:10 und 13:38:29); der Dienst fragt sie beim Start und
faehrt bei alt das Migrationsskript `anlernen.py umzug` als eigenen Prozess vor dem Worker-Start, migration_state und
V2 fragen dieselbe. Fix 0.1.1.013 Stufe F5 (Entscheid 5, Nachtrag 4): computable_sets (die Auswahl „Saetze ohne Zahl,
rechenbar"), complete_set (die Vervollstaendigung eines solchen Satzes mit den Zahlen aus seinem Profilbild, ref_id
bleibt, Statuszeile referenz), note_no_face (Vermerk „kein Gesicht" mit Kennung), note_data_failed (Vermerk
Datenfehler mit gekuerztem Grund und Kennung, F5 Punkt 6), heads_clear (Kopf-Speicher des
Prozesses leeren) und COMPUTE_STATE_FILE (die Standdatei des Rechenschritts, den core/rechenschritt.py ausserhalb des
Moduls rechnet; migration_state zeigt ihn als Teil rechnung); die Rechenwerk-Kennung traegt die Pruefsumme der
Quelldatei des Modells (basis.MODEL_SOURCE_FIELD), model_sieve vergleicht sie. Bauplan
analysen/bauplan_verbraucher_unbekannt.md Stufe V1a Punkt 1 (Entscheid 10): die Katalog-Art unbekannt bindet Saetze an
eine Unbekannt-Identitaet; unknown_bind (binden), unknown_release (loesen, aktiv falsch), unknown_rebind (umhaengen),
unknown_members (Mitglieder je Identitaet mit Ereignis), unknown_member_rows (dieselben mit Zeit und Kamera aus dem
Satz, fuer die Oberflaeche, Stufe V1c), unknown_bound (gebunden?), read_fingerprints (nur die
Fingerabdruck-Dateien einzelner Saetze, W16); Papierkorb (an lebende Gruppen), Referenz-Matrix und Wiederherstellung
lassen Gebundenes stehen,
die Sicherungs-Auswahl nimmt es mit (W7). Bauplan analysen/bauplan_feldtempo.md Stufe T1 (T-E1 bis T-E3, T-E11): matrix_watch
(der Entscheidungsstand nach einem vollen Lesen der Matrix: Lesestand, Eintraege, ref_ids der Matrix, ob eine Referenz
fehlte) und matrix_affected (betreffen neue Katalogzeilen seit dem Lesestand die Matrix? sonst wird der Stand
fortgeschrieben); der Worker-Dienst liest damit nur bei einer Aenderung der Matrix neu. Fall V2 (E4-3): solange der Umzug aussteht oder rot ist, liefert read_matrix ohne Filter laut die Matrix des Alt-Lesers, write_set und append
lehnen ab, und build_person_folders fasst faces/ nicht an; steht kein Umzug aus (auch auf einer frischen Anlage ohne
Altbestand), baut und zieht es den abgeleiteten Personenordner nach (Nachtrag E4-3), ausser solange
der Katalog alt in faces/ liegt. backup_paths nimmt seit dem Nachtrag
E4-3 auch die Saetze mit Status nicht_ueberfuehrt (basis.BACKUP_STATUS). Fuer die Shell-Werkzeuge
liefert `python3 -m core.refquelle --personen <data_dir>` dieselben Namen (__main__.py). Jede nimmt die Config
als erstes Argument; `data_dir` kommt nur von dort, ohne eigenen Werkswert. Ein fehlender Schluessel, ein fehlendes Pflichtfeld oder eine unbekannte ref_id ist
eine ERROR-Zeile und RefquelleError, und es wird nichts geschrieben.

EHRLICHE GRENZEN:
  - Die Sperre wirkt nur zwischen Schreibern, die dieses Modul benutzen; wer an ihm vorbei in
    refquelle/ schreibt, sieht sie nicht (dafuer Stufe E5, Deckungspruefung).
  - Ein Satz, dessen Ordner umbenannt wurde, waehrend die erste Katalogzeile noch nicht
    geschrieben war (Absturz genau dazwischen), ist fuer alle Lese-Stufen unsichtbar, bis ein
    zweites Schreiben derselben ref_id die Zeile nachtraegt (WARNING, Stoerungsliste; Stufe E2N
    Punkt 3); das Lesen allein findet ihn nicht. Der Hilfsordner eines abgebrochenen Schreibens
    bleibt liegen (unsichtbar, nicht geloescht); Lese-Stufe a und b zaehlen und melden ihn, aber
    nur, wenn gerade kein Schreiber die Sperre haelt (sonst ist ein Bau im Gang nicht von einem
    Rest zu trennen, die Zahl ist dann None).
  - Die Marke des Altbestands wird ohne Blick auf den Modellnamen erkannt: ein alter
    Fingerabdruck eines anderen Modells waere altbestand, nicht fremd.
  - Die Stoerungsliste lebt im Speicher des Prozesses; sie zeigt, was die Lese-Stufen in diesem
    Prozess gefunden haben, nicht den Zustand der Platte ohne Lesen. Einen fehlenden Ordner meldet schon das Lesen des
    Katalogs, eine kaputte quelle.json oder fingerabdruck.npy der Nachtrag der Lese-Kopie (copies_fill, einmal je Satz)
    und jeder meldende Leser, der den Satz im Rueckfall aus seinem Ordner liest (read_catalog, read_matrix mit Kennung);
    eine Prueflesung aller Saetze je Start gibt es nicht mehr (Bauplan analysen/bauplan_lesen_drei_dateien.md D3, E6).
  - Die Lese-Kopie ist eine Abschrift: geht eine Datei eines Satzes nach ihrer Aufnahme in die Kopie auf der Platte
    kaputt, merkt das kein Leser der Kopie (E6); vervollstaendigt eine aeltere Version ohne Kopie einen Satz (Rueckweg),
    gelten dessen alter Kopf und Fingerabdruck bis zum naechsten Nachtrag (Pruefrunde per os.stat). Fehlt die Kopie oder
    eine Zeile, lesen die Leser laut aus den Saetzen (WARNING, aus_saetzen, Block lesekopie in /health); weitere Grenzen
    im Kopf von kopie.py.
  - Die Ordnerlisten des vollen Lesens (basis.set_folders) fragen nicht, ob ein Eintrag ein Ordner ist: eine Datei mit
    dem Namen eines Satzes in refquelle/ gilt als Ordner, das trifft auch Namenssicht und Sicherungsauswahl; der naechste
    Leser ihres Kopfs meldet sie laut. Ein unlesbares Archiv laesst das volle Lesen laut scheitern.
  - Mit bekanntem Ort (head mit place) kann ein gerade archivierter Satz einmal als unlesbar erscheinen; die naechste
    Katalogzeile des Satzes berichtigt den Ort.
  - Ein Lesen ohne Zustandsurteil (J11) fasst die Stoerungsliste nicht an. Liest es eine vorher
    unlesbare quelle.json als erstes wieder gut und legt sie in den Speicher, hebt kein spaeterer
    Leser die alte Stoerung „unreadable" dieses Satzes auf (er findet den Kopf im Speicher).
  - Der abgeleitete Personenordner wird ergaenzt und berichtigt: vom Modul gemachte Dateien
    (Name <ref_id>.<Endung>), die nicht mehr dorthin gehoeren, verschiebt build_person_folders
    nach state/archiv/personenordner/ (nichts geloescht); die heutigen Dateien dort mit anderem
    Namen fasst es nicht an.
  - Die Stand-Kennung erkennt angehaengte Zeilen; wird der Katalog durch eine Datei mit genau
    gleicher Laenge und gleicher letzter Zeile ersetzt, sieht sie das nicht.
  - Ob ein Profilbild oder Personenausschnitt das zeigt, was die Box sagt, prueft das Modul nicht;
    es prueft Form (PNG-Kopf, Masse des 112ers, Form des Fingerabdrucks) und Pruefsummen.
"""
from core.refquelle.ablage import (after_restore, archive, backup_paths, build_person_folders, rename_person,
                                   unknown_rebind, unknown_release)
from core.refquelle.altbestand import legacy_check, read_legacy
from core.refquelle.basis import COMPUTE_STATE_FILE, STATUS, RefquelleError, disturbances, protected_dirs
from core.refquelle.katalog import append, state_id, unknown_bind
from core.refquelle.koerper import (body_add, body_age, body_event_done, body_events, body_image, body_read,
                                    body_remove, body_remove_person, body_rename, body_state)
from core.refquelle.kopie import fill as copies_fill
from core.refquelle.kopie import state as copies_state
from core.refquelle.lesen import (MODEL_OTHER, STATE_UNCHECKED, computable_sets, gate_names, heads_clear,
                                  matrix_affected, matrix_watch, model_sieve, person_matrices, persons_view,
                                  read_catalog, read_fingerprints, read_image, read_matrix, read_set, unknown_bound,
                                  unknown_member_rows, unknown_members)
from core.refquelle.papierkorb import (catalog_ref_ids, empty_trash, trash_dir, trash_lines, trash_old_usage_journal,
                                       trash_sets)
from core.refquelle.satz import complete_set, note_data_failed, note_no_face, write_legacy_set, write_set
from core.refquelle.umzug import caller_names, migrate, migration_state, migration_summary

__all__ = ["COMPUTE_STATE_FILE", "MODEL_OTHER", "STATE_UNCHECKED", "STATUS", "RefquelleError", "after_restore",
           "append", "archive", "backup_paths", "body_add", "body_age", "body_event_done", "body_events", "body_image",
           "body_read", "body_remove", "body_remove_person", "body_rename", "body_state",
           "build_person_folders", "caller_names", "catalog_ref_ids", "complete_set", "computable_sets", "copies_fill",
           "copies_state",
           "disturbances", "empty_trash",
           "gate_names", "heads_clear", "legacy_check", "matrix_affected", "matrix_watch", "migrate",
           "migration_state", "migration_summary", "model_sieve", "note_data_failed", "note_no_face",
           "person_matrices", "persons_view", "protected_dirs", "read_catalog", "read_fingerprints", "read_image",
           "read_legacy",
           "read_matrix", "read_set", "rename_person", "state_id", "trash_dir", "trash_lines", "trash_old_usage_journal",
           "trash_sets",
           "unknown_bind", "unknown_bound", "unknown_member_rows",
           "unknown_members",
           "unknown_rebind", "unknown_release", "write_legacy_set", "write_set"]
