"""Web-Sicherheits-Helfer (Wave 2 / S1, S2, S4, S5).

Reine Funktionen, ohne Abhaengigkeit vom Dienst, damit sie in Unit-Tests
geprueft werden koennen. verifyd.make_handler nutzt sie fuer Auth-Gate,
Content-Length-Parsing und Pfad-Containment.
"""
import hmac
import os
import urllib.parse


def clamp_content_length(value, max_bytes=None):
    """Content-Length parsen -> int oder None (ungueltig).

    Kein Klemmen mehr: negative und uebergrosse Werte bleiben als int
    erhalten, damit der Aufrufer (verifyd._body_bytes) sie als 400/413
    beantworten kann statt sie still zu kappen."""
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        try:
            value = value.decode("ascii")
        except (UnicodeDecodeError, AttributeError):
            return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def content_length_ok(value):
    """True, wenn der Wert ein gueltiger (nicht-leerer) Content-Length ist."""
    if value is None:
        return False
    s = str(value).strip() if not isinstance(value, (bytes, bytearray)) else None
    if s is None:
        try:
            s = value.decode("ascii").strip()
        except (UnicodeDecodeError, AttributeError):
            return False
    if s == "":
        return False
    try:
        n = int(s)
    except (TypeError, ValueError):
        return False
    if n < 0:
        return False
    return True


def pfad_eingeschlossen(basis, ziel):
    """True, wenn realpath(ziel) unterhalb von realpath(basis) liegt."""
    try:
        basis_str = str(basis)
        ziel_str = str(ziel)
        b = os.path.realpath(basis_str)
        # Nur den Teil hinter dem Basis-Pfad dekodieren, damit ein '%' im
        # Basis-Pfad nicht verfaelscht wird (B4); Traversal-Erkennung bleibt.
        if ziel_str.startswith(basis_str):
            ziel_dec = basis_str + urllib.parse.unquote(ziel_str[len(basis_str):])
        else:
            ziel_dec = urllib.parse.unquote(ziel_str)
        z = os.path.realpath(ziel_dec)
    except (OSError, ValueError, TypeError):
        return False
    if z == b:
        return True
    return z.startswith(b + os.sep)


def token_gleich(a, b):
    """Token-Pruefung: leeres erwartetes Token = kein Auth (immer erlaubt).
    Sonst Konstantzeit-Vergleich (hmac.compare_digest)."""

    def _als_text(wert):
        if wert is None:
            return ""
        if isinstance(wert, (bytes, bytearray)):
            try:
                return wert.decode("ascii")
            except UnicodeDecodeError:
                return None
        return str(wert)

    eb = _als_text(b)
    if eb is None:
        return False
    eb = eb.strip()
    if eb == "":
        return True
    a_text = _als_text(a)
    if a_text is None:
        return False
    return hmac.compare_digest(a_text, eb)


# Aliase (englische Namen fuer moegliche externe Tests)
clamp_cl = clamp_content_length
parse_content_length = clamp_content_length
path_contained = pfad_eingeschlossen
token_equal = token_gleich
