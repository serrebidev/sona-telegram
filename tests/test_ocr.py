# The words in a picture (ocr.py): which messages have one, the language,
# the picture as Tesseract gets it, and what you hear.

import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import helpers

assert helpers.HERE  # it puts the program on the path

try:
    from gi.repository import GdkPixbuf
    from sona_telegram import actions, ocr
except (ImportError, ValueError):
    ocr = None


def message(kind, **content):
    return {"id": 5, "chat_id": 1, "content": dict({"@type": kind}, **content)}


PHOTO = message("messagePhoto")


@unittest.skipIf(ocr is None, "GTK is not here")
class Pictures(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tg-ocr-")
        self.addCleanup(shutil.rmtree, self.dir)

    def picture(self, color, width=40, height=30, alpha=False):
        path = os.path.join(self.dir, "p.png")
        made = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, alpha, 8, width, height)
        made.fill(color)
        made.savev(path, "png", [], [])
        return path

    def test_which_messages(self):
        def sticker(kind):
            return message("messageSticker", sticker={"format": {"@type": "stickerFormat" + kind}})

        def file(mime):
            return message("messageDocument", document={"mime_type": mime})
        for m in (PHOTO, sticker("Webp"), file("image/png")):
            self.assertTrue(ocr.has_words(m), m)
        for m in (None, message("messageText"), sticker("Tgs"), sticker("Webm"), file("application/pdf"),
                  file("image/svg+xml")):
            self.assertFalse(ocr.has_words(m), m)

    def test_language(self):
        self.assertEqual(ocr.language(["deu", "eng", "fra"], "fr_FR"), "fra")
        self.assertEqual(ocr.language(["deu", "eng"], "ja_JP"), "eng")
        self.assertEqual(ocr.language(["deu"], "ja_JP"), "deu")
        self.assertEqual(ocr.language(["chi_sim", "chi_tra"], "zh_TW"), "chi_tra")
        self.assertEqual(ocr.language(["chi_sim", "eng"], "zh_TW"), "chi_sim")
        self.assertEqual(ocr.language([], "en_US"), "")

    def test_dark_on_light(self):
        """Grey, larger, and never light words on a dark ground; what one
        can look through is white."""
        for color, alpha in ((0x101010FF, False), (0xF0F0F0FF, False), (0x00000000, True)):
            dots, dpi = ocr.grey(self.picture(color, alpha=alpha))
            head, rest = dots[:14], dots[14:]
            self.assertEqual((head, len(rest), dpi), (b"P5\n120 90\n255\n", 120 * 90, 288))
            self.assertGreater(min(rest), 200, hex(color))

    def test_no_larger_than_needed(self):
        for size in ((4000, 3000), (2560, 2560)):
            self.assertLessEqual(ocr.larger(*size) ** 2 * size[0] * size[1], ocr.MOST + 1)
        self.assertEqual(ocr.larger(1000, 1000), 2)

    def test_what_goes_wrong(self):
        path = self.picture(0xFFFFFFFF)
        with mock.patch.object(ocr, "program", return_value=None):
            self.assertEqual(ocr.read(path), ("", ocr.MISSING))
        with mock.patch.object(ocr, "program", return_value="tesseract"):
            with mock.patch.object(ocr, "installed", return_value=[]):
                self.assertIn("no language", ocr.read(path)[1])
            with mock.patch.object(ocr, "installed", return_value=["eng"]):
                with open(os.path.join(self.dir, "no.png"), "w") as f:
                    f.write("no picture")
                self.assertIn("can't be read", ocr.read(f.name)[1])
                for error, words in ((subprocess.TimeoutExpired("t", 1), "too long"), (OSError(), "could not"),
                                     (subprocess.CalledProcessError(1, "t"), "could not")):
                    with mock.patch.object(ocr.subprocess, "run", side_effect=error):
                        self.assertIn(words, ocr.read(path)[1])

    @unittest.skipUnless(shutil.which("tesseract"), "Tesseract is not here")
    def test_with_tesseract(self):
        import cairo
        for ground, ink in ((1, 0), (0, 1)):
            path = os.path.join(self.dir, "words.png")
            surface = cairo.ImageSurface(cairo.FORMAT_RGB24, 420, 60)
            cr = cairo.Context(surface)
            cr.set_source_rgb(ground, ground, ground)
            cr.paint()
            cr.set_source_rgb(ink, ink, ink)
            cr.set_font_size(24)
            cr.move_to(20, 38)
            cr.show_text("Meet me at noon")
            surface.write_to_png(path)
            self.assertEqual(ocr.read(path), ("Meet me at noon", ""))


@unittest.skipIf(ocr is None, "GTK is not here")
class Said(unittest.TestCase):
    """What becomes of it in the window."""

    def read(self, answer, m=PHOTO, while_reading=lambda w: None):
        w = actions.Actions()
        w.app, w.announce, w.text_dialog, w.was_opened = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
        w.app.closed_to_others.return_value = False
        w.app.when_free.side_effect = lambda then: then()
        w.with_file = lambda _m, then, **kw: then("p.png", "photo")

        def read(_path):
            while_reading(w)
            return answer
        with mock.patch.object(ocr, "program", return_value="tesseract"), \
                mock.patch.object(ocr, "read", side_effect=read), \
                mock.patch.object(actions.threading, "Thread", side_effect=lambda target, daemon: mock.Mock(
                    start=target)), \
                mock.patch.object(actions.GLib, "idle_add", side_effect=lambda then: then()):
            w.read_picture(m)
        self.assertFalse(w.reading_picture)
        return w

    def test_words(self):
        w = self.read(("Meet me", ""))
        w.text_dialog.assert_called_once_with("Words in the picture", "Meet me")
        w.was_opened.assert_not_called()

    def test_none(self):
        w = self.read(("", ""))
        w.announce.assert_called_with("No words found in the picture.")
        w.text_dialog.assert_not_called()

    def test_wrong(self):
        self.read(("", "Too long.")).announce.assert_called_with("Too long.")

    def test_what_they_see_once_counts_as_opened(self):
        m = dict(PHOTO, self_destruct_type={"@type": "messageSelfDestructTypeImmediately"})
        self.read(("Meet me", ""), m).was_opened.assert_called_once_with(m)
        self.read(("", "Too long."), m).was_opened.assert_not_called()
        self.read(("", ""), m).was_opened.assert_not_called()

    def test_a_thread_error_is_said_and_the_next_try_can_start(self):
        w = actions.Actions()
        w.app, w.announce, w.text_dialog, w.was_opened = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
        w.app.closed_to_others.return_value = False
        w.app.when_free.side_effect = lambda then: then()
        w.with_file = lambda _m, then, **kw: then("p.png", "photo")
        with mock.patch.object(ocr, "program", return_value="tesseract"), \
                mock.patch.object(ocr, "read", side_effect=RuntimeError("bang")), \
                mock.patch.object(actions.threading, "Thread", side_effect=lambda target, daemon: mock.Mock(
                    start=target)), \
                mock.patch.object(actions.GLib, "idle_add", side_effect=lambda then: then()):
            w.read_picture(PHOTO)
        w.announce.assert_called_with("Reading the picture went wrong.")
        self.assertFalse(w.reading_picture)
        w2 = self.read(("Meet me", ""))
        w2.text_dialog.assert_called_once_with("Words in the picture", "Meet me")

    def test_too_large_a_picture_is_refused(self):
        big = message("messagePhoto", photo={"sizes": [
            {"width": 100, "height": 100, "photo": {"id": 7, "size": ocr.BIGGEST + 1}}]})
        w = actions.Actions()
        w.app, w.announce, w.with_file = mock.Mock(), mock.Mock(), mock.Mock()
        with mock.patch.object(ocr, "program", return_value="tesseract"):
            w.read_picture(big)
        w.with_file.assert_not_called()
        self.assertIn("too large to read", w.announce.call_args[0][0])

    def test_still_downloading_is_still_reading(self):
        coming = message("messagePhoto", photo={"sizes": [
            {"width": 100, "height": 100, "photo": {"id": 7, "size": 10,
                                                   "local": {"is_downloading_active": True}}}]})
        w = actions.Actions()
        w.app, w.announce, w.with_file = mock.Mock(), mock.Mock(), mock.Mock()
        with mock.patch.object(ocr, "program", return_value="tesseract"):
            w.read_picture(coming)
        w.with_file.assert_not_called()
        w.announce.assert_called_once_with("Still reading the last picture.")

    def test_a_stickers_file_is_handed_over(self):
        sticker = {"@type": "file", "id": 9, "size": 10}
        m = message("messageSticker", sticker={"format": {"@type": "stickerFormatWebp"}, "sticker": sticker})
        handed = []
        w = actions.Actions()
        w.app, w.announce, w.text_dialog, w.was_opened = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
        w.app.closed_to_others.return_value = False
        w.app.when_free.side_effect = lambda then: then()
        w.with_file = lambda _m, then, **kw: (handed.append(kw.get("given")), then("p.webp", "sticker"))[1]
        with mock.patch.object(ocr, "program", return_value="tesseract"), \
                mock.patch.object(ocr, "read", return_value=("A cat", "")), \
                mock.patch.object(actions.threading, "Thread", side_effect=lambda target, daemon: mock.Mock(
                    start=target)), \
                mock.patch.object(actions.GLib, "idle_add", side_effect=lambda then: then()):
            w.read_picture(m)
        self.assertEqual(handed, [(sticker, "sticker-5.webp")])
        w.text_dialog.assert_called_once_with("Words in the picture", "A cat")

    def test_another_account_or_locked(self):
        for change in (lambda w: setattr(w.app, "account", mock.Mock()),
                       lambda w: setattr(w.app.closed_to_others, "return_value", True)):
            self.read(("Meet me", ""), while_reading=change).text_dialog.assert_not_called()

    def test_one_at_a_time(self):
        w = self.read(("Meet me", ""), while_reading=lambda w: w.read_picture(PHOTO))
        w.announce.assert_called_with("Still reading the last picture.")
        w.text_dialog.assert_called_once()


if __name__ == "__main__":
    unittest.main()
