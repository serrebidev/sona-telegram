# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for sona_telegram.ocr (Linda-compatible Tesseract OCR)."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sona_telegram import ocr


class TestOcr(unittest.TestCase):
    def test_build_command_matches_linda(self):
        cmd = ocr.build_command("/usr/bin/tesseract", "stdin", language="eng", dpi=192)
        self.assertEqual(cmd, ["/usr/bin/tesseract", "stdin", "stdout", "-l", "eng", "--dpi", "192", "txt"])

    def test_build_command_path_without_dpi(self):
        cmd = ocr.build_command("tesseract", "/tmp/img.png", language="fra")
        self.assertEqual(cmd, ["tesseract", "/tmp/img.png", "stdout", "-l", "fra", "txt"])

    def test_resize_factor_scales_small_and_caps_large(self):
        self.assertEqual(ocr.resize_factor(400, 300), 3)
        self.assertEqual(ocr.resize_factor(1000, 1000), 2)
        large = ocr.resize_factor(4000, 3000)
        self.assertLessEqual(large * large * 4000 * 3000, ocr.MAX_PIXELS + 1)
        self.assertEqual(ocr.resize_factor(0, 0), 1)

    def test_pick_language_prefers_locale_then_eng(self):
        self.assertEqual(ocr.pick_language(["deu", "eng", "fra"], "fr_FR"), "fra")
        self.assertEqual(ocr.pick_language(["deu", "eng"], "ja_JP"), "eng")
        self.assertEqual(ocr.pick_language(["deu", "rus"], "ja_JP"), "deu")
        self.assertEqual(ocr.pick_language(["chi_sim", "chi_tra", "eng"], "zh_TW"), "chi_tra")
        self.assertIsNone(ocr.pick_language([], "en_US"))

    def test_is_image_message(self):
        self.assertTrue(ocr.is_image_message({"content": {"@type": "messagePhoto"}}))
        self.assertTrue(ocr.is_image_message({
            "content": {"@type": "messageSticker", "sticker": {"format": {"@type": "stickerFormatWebp"}}}
        }))
        self.assertFalse(ocr.is_image_message({
            "content": {"@type": "messageSticker", "sticker": {"format": {"@type": "stickerFormatTgs"}}}
        }))
        self.assertTrue(ocr.is_image_message({
            "content": {"@type": "messageDocument", "document": {"mime_type": "image/png"}}
        }))
        self.assertFalse(ocr.is_image_message({
            "content": {"@type": "messageDocument", "document": {"mime_type": "application/pdf"}}
        }))
        self.assertFalse(ocr.is_image_message({"content": {"@type": "messageText"}}))

    def test_unavailable_reason_when_missing(self):
        with mock.patch.object(ocr, "find_program", return_value=None):
            self.assertIn("not installed", ocr.unavailable_reason())
        with mock.patch.object(ocr, "find_program", return_value="/usr/bin/tesseract"), \
                mock.patch.object(ocr, "get_languages", return_value=[]):
            self.assertIn("no language data", ocr.unavailable_reason())

    def test_recognize_file_invokes_tesseract_with_linda_env(self):
        fake = mock.Mock(returncode=0, stdout=b"Hello world\n", stderr=b"")
        with mock.patch.object(ocr, "find_program", return_value="/usr/bin/tesseract"), \
                mock.patch.object(ocr, "pick_language", return_value="eng"), \
                mock.patch.object(ocr, "to_pgm_from_path", return_value=(b"P5\n1 1\n255\n\xff", 288)), \
                mock.patch("subprocess.run", return_value=fake) as run_mock:
            text, err = ocr.recognize_file("/tmp/sample.png")
        self.assertEqual(text, "Hello world")
        self.assertEqual(err, "")
        args, kwargs = run_mock.call_args
        self.assertEqual(args[0], ["/usr/bin/tesseract", "stdin", "stdout", "-l", "eng", "--dpi", "288", "txt"])
        self.assertEqual(kwargs["env"]["OMP_THREAD_LIMIT"], "1")
        self.assertEqual(kwargs["timeout"], ocr.TIMEOUT)


class ReadImage(unittest.TestCase):
    def test_recognized_text_opens_the_message_dialog(self):
        from sona_telegram import actions
        window = mock.Mock(spec=["app", "announce", "with_file", "text_dialog"])
        window.app.closed_to_others.return_value = False
        window.with_file.side_effect = lambda _message, callback: callback("photo.png", "photo")
        with mock.patch.object(ocr, "find_program", return_value="tesseract"), \
                mock.patch.object(ocr, "recognize_file", return_value=("Text here", "")), \
                mock.patch("threading.Thread") as thread, \
                mock.patch.object(actions.GLib, "idle_add", lambda finish: finish()):
            thread.return_value.start.side_effect = lambda: thread.call_args.kwargs["target"]()
            actions.Actions.ocr_message(window, {"content": {"@type": "messagePhoto"}})
        window.text_dialog.assert_called_once_with("Text in image", "Text here")


if __name__ == "__main__":
    unittest.main()
