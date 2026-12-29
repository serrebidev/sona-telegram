"""QR links rotate while Telegram waits for a phone."""
import unittest
from unittest.mock import Mock, patch

import helpers  # noqa: F401
from sona_telegram.login import Gtk, Login


@unittest.skipUnless(Gtk.init_check()[0], "needs a display")
class QrLogin(unittest.TestCase):
    @patch("sona_telegram.login.shutil.which", return_value=None)
    def test_refresh_and_exit(self, _which):
        window = Login()
        window.page = window.wait_page()
        window.show_page = Mock()
        window.announce = Mock()
        window.copy = Mock()
        window.locked = False
        window.app = Mock()
        window.app.account.adding = False
        for link in ("first", "second"):
            window.show_qr_confirmation(link)
            self.assertNotIn(link, window.wait_label.get_text())
            self.assertEqual(len(window.qr_box.get_children()), 2)
        window.qr_copy.clicked()
        window.copy.assert_called_once_with("second")
        window.show_auth({"@type": "authorizationStateClosing"})
        self.assertFalse(window.qr_box.get_visible())
        self.assertFalse(window._qr_link)
