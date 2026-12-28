# Sona Telegram: read text inside photos and other images using Tesseract OCR,
# matching Linda's invocation (OMP_THREAD_LIMIT=1, stdin/stdout, --dpi, grey PGM
# with dark-on-light auto-invert and resizing up to MAX_PIXELS).
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import locale
import math
import os
import shutil
import subprocess

TIMEOUT = 60
MAX_PIXELS = 6_000_000
_NOT_LANGUAGES = frozenset({"osd", "equ", "snum"})

# Common locale prefix -> Tesseract 3-letter code.
_LOCALE_LANGS = {
    "af": "afr", "am": "amh", "ar": "ara", "as": "asm", "az": "aze",
    "be": "bel", "bg": "bul", "bn": "ben", "bo": "bod", "br": "bre",
    "bs": "bos", "ca": "cat", "cs": "ces", "cy": "cym", "da": "dan",
    "de": "deu", "el": "ell", "en": "eng", "eo": "epo", "es": "spa",
    "et": "est", "eu": "eus", "fa": "fas", "fi": "fin", "fr": "fra",
    "ga": "gle", "gl": "glg", "gu": "guj", "he": "heb", "hi": "hin",
    "hr": "hrv", "hu": "hun", "hy": "hye", "id": "ind", "is": "isl",
    "it": "ita", "ja": "jpn", "ka": "kat", "kk": "kaz", "km": "khm",
    "kn": "kan", "ko": "kor", "ky": "kir", "la": "lat", "lo": "lao",
    "lt": "lit", "lv": "lav", "mk": "mkd", "ml": "mal", "mn": "mon",
    "mr": "mar", "ms": "msa", "mt": "mlt", "my": "mya", "nb": "nor",
    "ne": "nep", "nl": "nld", "nn": "nor", "no": "nor", "pa": "pan",
    "pl": "pol", "pt": "por", "ro": "ron", "ru": "rus", "si": "sin",
    "sk": "slk", "sl": "slv", "sq": "sqi", "sr": "srp", "sv": "swe",
    "sw": "swa", "ta": "tam", "te": "tel", "th": "tha", "tr": "tur",
    "uk": "ukr", "ur": "urd", "uz": "uzb", "vi": "vie", "yi": "yid",
    "zh": "chi_sim",
}


def find_program():
    """The tesseract program: SONA_TESSERACT / LINDA_TESSERACT if executable,
    else the first one on PATH; None when not installed."""
    for var in ("SONA_TESSERACT", "LINDA_TESSERACT"):
        named = os.environ.get(var)
        if named:
            return named if os.path.isfile(named) and os.access(named, os.X_OK) else None
    return shutil.which("tesseract")


_languages = None


def get_languages(refresh=False):
    """Languages tesseract has data for, as its -l option takes them."""
    global _languages
    if _languages and not refresh:
        return list(_languages)
    program = find_program()
    if program is None:
        _languages = None
        return []
    try:
        done = subprocess.run(
            [program, "--list-langs"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    langs = sorted(
        lang
        for lang in done.stdout.splitlines()[1:]
        if lang and lang not in _NOT_LANGUAGES and "/" not in lang
    )
    _languages = langs or None
    return list(langs)


def unavailable_reason():
    """Plain-language reason OCR cannot run, or None when it can."""
    if find_program() is None:
        return "Text recognition is not available: tesseract is not installed."
    if not get_languages():
        return "Text recognition is not available: tesseract has no language data installed."
    return None


def pick_language(installed=None, lang_hint=None):
    """Pick the best Tesseract language code for the user's locale."""
    installed = get_languages() if installed is None else installed
    if not installed:
        return None
    if lang_hint is None:
        loc = locale.getlocale()[0] or os.environ.get("LANG", "")
        lang_hint = loc.split(".", 1)[0]
    primary = (lang_hint or "").split("_", 1)[0].lower()
    if primary in ("zh",) and ("tw" in (lang_hint or "").lower() or "hk" in (lang_hint or "").lower()):
        wanted_codes = ["chi_tra", "chi_sim", "eng"]
    else:
        mapped = _LOCALE_LANGS.get(primary)
        wanted_codes = [c for c in (mapped, "eng") if c]
    for code in wanted_codes:
        if code in installed:
            return code
    return installed[0]


def resize_factor(width, height):
    """Scale small images up for better OCR and cap large ones at MAX_PIXELS."""
    area = width * height
    if area <= 0:
        return 1
    wanted = 3 if area < 500_000 else 2 if area < 4_000_000 else 1
    return min(wanted, math.sqrt(MAX_PIXELS / area))


def to_pgm_from_path(path):
    """Load an image file with GdkPixbuf as grey PGM bytes (dark text on light)
    and return (pgm_bytes, dpi), or (None, 96) if GdkPixbuf cannot read it."""
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        pixbuf = GdkPixbuf.Pixbuf.new_from_file(path)
    except Exception:
        return None, 96
    width, height = pixbuf.get_width(), pixbuf.get_height()
    if width <= 0 or height <= 0:
        return None, 96
    factor = resize_factor(width, height)
    new_w = max(1, int(round(width * factor)))
    new_h = max(1, int(round(height * factor)))
    if new_w != width or new_h != height:
        pixbuf = pixbuf.scale_simple(new_w, new_h, GdkPixbuf.InterpType.BILINEAR) or pixbuf
        width, height = pixbuf.get_width(), pixbuf.get_height()
    n_channels = pixbuf.get_n_channels()
    rowstride = pixbuf.get_rowstride()
    pixels = pixbuf.get_pixels()
    grey = bytearray(width * height)
    pos = 0
    for y in range(height):
        row = pixels[y * rowstride: y * rowstride + width * n_channels]
        if n_channels >= 3:
            for x in range(width):
                off = x * n_channels
                grey[pos] = (row[off] * 77 + row[off + 1] * 150 + row[off + 2] * 29) >> 8
                pos += 1
        else:
            grey[pos: pos + width] = row[:width]
            pos += width
    sample = grey[::97]
    if sample and sum(sample) < 128 * len(sample):
        grey = grey.translate(bytes(range(255, -1, -1)))
    dpi = max(70, int(96 * factor))
    return (b"P5\n%d %d\n255\n" % (width, height)) + bytes(grey), dpi


def build_command(program, input_arg, language=None, dpi=None):
    """Build the tesseract CLI command matching Linda's invocation."""
    cmd = [program, input_arg, "stdout"]
    if language:
        cmd += ["-l", language]
    if dpi:
        cmd += ["--dpi", str(int(dpi))]
    cmd.append("txt")
    return cmd


def recognize_file(path, language=None, timeout=TIMEOUT):
    """Run Tesseract OCR on an image file. Returns (text, error_message)."""
    program = find_program()
    if program is None:
        return "", "Text recognition is not available: tesseract is not installed."
    lang = language or pick_language()
    if not lang:
        return "", "Text recognition is not available: tesseract has no language data installed."
    pgm, dpi = to_pgm_from_path(path)
    env = {"OMP_THREAD_LIMIT": "1", **os.environ}
    if pgm is not None:
        cmd = build_command(program, "stdin", language=lang, dpi=dpi)
        input_bytes = pgm
    else:
        cmd = build_command(program, path, language=lang)
        input_bytes = None
    try:
        done = subprocess.run(
            cmd,
            input=input_bytes,
            capture_output=True,
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return "", "Text recognition took too long and was stopped."
    except OSError as exc:
        return "", "Text recognition failed: %s" % exc
    if done.returncode != 0:
        err = (done.stderr or b"").decode("utf-8", errors="replace").strip()
        return "", "Text recognition failed." + (" " + err if err else "")
    text = (done.stdout or b"").decode("utf-8", errors="replace").strip()
    return text, ""


def is_image_message(m):
    """Whether a message holds a photo, static sticker, or image document."""
    if not m:
        return False
    content = m.get("content") or {}
    kind = content.get("@type", "")
    if kind == "messagePhoto":
        return True
    if kind == "messageSticker":
        sticker = content.get("sticker") or {}
        fmt = (sticker.get("format") or {}).get("@type", "")
        return fmt in ("stickerFormatWebp", "")
    if kind == "messageDocument":
        doc = content.get("document") or {}
        mime = (doc.get("mime_type") or "").lower()
        return mime.startswith("image/")
    return False
