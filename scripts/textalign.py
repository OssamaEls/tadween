"""Arabic word normalisation and time formatting."""
import re

DIAC = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
LETTER = re.compile(r"\w", re.U)


def key(token):
    """Normalised comparison key for one whitespace token ('' if it has no letters/digits)."""
    t = DIAC.sub("", token)
    t = re.sub("[إأآٱ]", "ا", t)
    t = t.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    t = t.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    return "".join(ch for ch in t if LETTER.match(ch) and ch != "_")


def norm_words(text):
    return [k for k in (key(t) for t in text.split()) if k]


def fmt_ts(sec):
    sec = int(sec)
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"
