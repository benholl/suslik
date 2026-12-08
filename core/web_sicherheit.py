"""Web-Sicherheits-Helfer (Wave 2 / S1, S2, S4, S5).

Reine Funktionen, ohne Abhaengigkeit vom Dienst, damit sie in Unit-Tests
geprueft werden koennen. verifyd.make_handler nutzt sie fuer Auth-Gate,
Content-Length-Clamping und Pfad-Containment.
"""
import hmac
import os


def clamp_content_length(value, max_bytes):
    """Content-Length auf [0, max_bytes] klemmen. Ungueltige Werte -> 0."""
    try:
        n = int(str(value).strip()) if value is not None else 0
    except (TypeError, ValueError):
        n = 0
    if n < 0:
        n = 0
    if n > int(max_bytes):
        n = int(max_bytes)
    return n


def content_length_ok(value):
    """True, wenn der Wert ein gueltiger (nicht-leerer) Content-Length ist."""
    if value is None:
        return False
    s = str(value).strip()
    if s == "":
        return False
    try:
        int(s)
    except (TypeError, ValueError):
        return False
    return True


def pfad_eingeschlossen(basis, ziel):
    """True, wenn realpath(ziel) unterhalb von realpath(basis) liegt."""
    try:
        b = os.path.realpath(basis)
        z = os.path.realpath(ziel)
    except (OSError, ValueError, TypeError):
        return False
    if z == b:
        return True
    return z.startswith(b + os.sep)


def token_gleich(a, b):
    """Token-Pruefung: leeres erwartetes Token = kein Auth (immer erlaubt).
    Sonst Konstantzeit-Vergleich (hmac.compare_digest)."""
    eb = (b or "").strip() if not isinstance(b, (bytes, bytearray)) else b
    if eb == "" or eb is None:
        return True
    return hmac.compare_digest(str(a or ""), str(eb))


# Aliase (englische Namen fuer moegliche externe Tests)
clamp_cl = clamp_content_length
path_contained = pfad_eingeschlossen
token_equal = token_gleich
