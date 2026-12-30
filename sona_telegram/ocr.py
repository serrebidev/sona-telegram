# Sona Telegram: the words in a picture, read by Tesseract on this
# computer. Nothing is sent anywhere.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import locale
import math
import os
import shutil
import subprocess

from gi.repository import GdkPixbuf, GLib

from . import files

TIMEOUT = 60                # seconds
MOST = 6_000_000            # pixels; more takes long and reads no better
BIGGEST = 20_000_000        # bytes; a larger file decodes to far more than MOST
NO_LANGUAGES = {"osd", "equ", "snum"}       # other data of Tesseract
MISSING = "Reading text in pictures needs the program Tesseract, which is not installed."
# The two letters of a locale, and the three of Tesseract.
LANGUAGES = dict(pair.split(":") for pair in (
    "af:afr am:amh ar:ara as:asm az:aze be:bel bg:bul bn:ben bo:bod br:bre bs:bos ca:cat cs:ces cy:cym da:dan de:deu "
    "el:ell en:eng eo:epo es:spa et:est eu:eus fa:fas fi:fin fr:fra ga:gle gl:glg gu:guj he:heb hi:hin hr:hrv hu:hun "
    "hy:hye id:ind is:isl it:ita ja:jpn ka:kat kk:kaz km:khm kn:kan ko:kor ky:kir la:lat lo:lao lt:lit lv:lav mk:mkd "
    "ml:mal mn:mon mr:mar ms:msa mt:mlt my:mya nb:nor ne:nep nl:nld nn:nor no:nor pa:pan pl:pol pt:por ro:ron ru:rus "
    "si:sin sk:slk sl:slv sq:sqi sr:srp sv:swe sw:swa ta:tam te:tel th:tha tr:tur uk:ukr ur:urd uz:uzb vi:vie yi:yid "
    "zh:chi_sim").split())


def program():
    return shutil.which("tesseract")


def has_words(message):
    """Whether a message is a picture, which may have words in it."""
    content = (message or {}).get("content") or {}
    kind = content.get("@type")
    if kind == "messageSticker":
        return ((content.get("sticker") or {}).get("format") or {}).get("@type") == "stickerFormatWebp"
    if kind == "messageDocument":
        return (content.get("document") or {}).get("mime_type") in files.PHOTOS
    return kind == "messagePhoto"


def installed(tesseract):
    """The languages that Tesseract has data for."""
    done = subprocess.run([tesseract, "--list-langs"], capture_output=True, encoding="utf-8", errors="replace",
                          timeout=TIMEOUT, check=True)
    return [x for x in done.stdout.splitlines()[1:] if x and x not in NO_LANGUAGES and "/" not in x]


def language(there, yours=None):
    """The one to read with: yours, or English, or what there is."""
    yours = (yours if yours is not None else locale.getlocale()[0] or "").lower()
    wanted = [LANGUAGES.get(yours.split("_")[0]), "eng"]
    if yours.startswith(("zh_tw", "zh_hk", "zh_mo")):
        wanted.insert(0, "chi_tra")
    return next((x for x in wanted if x in there), there[0] if there else "")


def larger(width, height):
    """How much larger a picture is made: Tesseract wants letters of some
    height, and those on a screen are small."""
    area = width * height
    return min(3 if area < 500_000 else 2 if area < 4_000_000 else 1, math.sqrt(MOST / area))


def grey(path):
    """(the picture as a grey PGM, with dark words on a light ground; its
    dots per inch)"""
    picture = files.picture_of(path)
    by = larger(picture.get_width(), picture.get_height())
    width, height = max(1, int(picture.get_width() * by)), max(1, int(picture.get_height() * by))
    picture = picture.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR)
    picture.saturate_and_pixelate(picture, 0.0, False)
    # Red, green and blue are the same now: one of them is enough.
    pixels, line, step = picture.get_pixels(), picture.get_rowstride(), picture.get_n_channels()
    dots = b"".join(pixels[y * line:y * line + width * step:step] for y in range(height))
    some = dots[::97]
    if sum(some) < 128 * len(some):
        dots = dots.translate(bytes(range(255, -1, -1)))
    return b"P5\n%d %d\n255\n" % (width, height) + dots, max(70, int(96 * by))


def read(path):
    """(the words in a picture, what went wrong). It takes seconds."""
    tesseract = program()
    if not tesseract:
        return "", MISSING
    try:
        code = language(installed(tesseract))
        if not code:
            return "", "Tesseract has no language installed."
        dots, dpi = grey(path)
        done = subprocess.run([tesseract, "stdin", "stdout", "-l", code, "--dpi", str(dpi)], input=dots,
                              capture_output=True, timeout=TIMEOUT, check=True,
                              env=dict(os.environ, OMP_THREAD_LIMIT="1"))
    except subprocess.TimeoutExpired:
        return "", "Reading the picture took too long."
    except GLib.Error as e:
        return "", "This picture can't be read: %s." % e.message
    except (OSError, subprocess.SubprocessError):
        return "", "Tesseract could not read this picture."
    return done.stdout.decode("utf-8", "replace").strip(), ""
