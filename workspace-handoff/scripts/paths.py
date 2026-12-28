"""Portable member names for archive readers and writers."""
import unicodedata


def portable(name):
    """Reject names that can be reinterpreted on a different OS."""
    reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    reserved.update(prefix + str(i) for i in range(1, 10) for prefix in ("COM", "LPT"))
    parts = name.split("/")
    if (not name or len(parts) > 128 or any(ch in '\\:*?"<>|' or not ch.isprintable() for ch in name)
            or any(not part or part.endswith((" ", "."))
                   or part.split(".")[0].rstrip().upper() in reserved for part in parts)):
        raise ValueError(f"nonportable member name: {name!r}")
    return tuple(unicodedata.normalize("NFC", part).casefold() for part in parts)


def check_names(names):
    keys = set()
    parents = set()
    for name in names:
        key = portable(name)
        if key in keys or key in parents or any(key[:i] in keys for i in range(1, len(key))):
            raise ValueError(f"duplicate or conflicting path: {name!r}")
        keys.add(key)
        parents.update(key[:i] for i in range(1, len(key)))
