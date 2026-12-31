"""QR links rotate while Telegram waits for a phone."""
import unittest
from unittest.mock import Mock, patch

import helpers  # noqa: F401
from sona_telegram.login import Gtk, Login


@unittest.skipUnless(Gtk.init_check()[0], "needs a display")
class QrLogin(unittest.TestCase):
    def a_window(self):
        window = Login()
        window.page = window.wait_page()
        window.show_page = Mock()
        window.announce = Mock()
        window.copy = Mock()
        window.locked = False
        window.app = Mock()
        window.app.account.adding = False
        return window

    @patch("sona_telegram.login.shutil.which", return_value=None)
    def test_refresh_and_exit(self, _which):
        window = self.a_window()
        for link in ("first", "second"):
            window.show_qr_confirmation(link)
            self.assertNotIn(link, window.wait_label.get_text())
            self.assertEqual(len(window.qr_box.get_children()), 2)
        self.assertIn("qrencode is not installed", window.wait_label.get_text())
        self.assertIn("cannot log in from the link itself", window.wait_label.get_text())
        window.qr_copy.clicked()
        window.copy.assert_called_once_with("second")
        window.show_auth({"@type": "authorizationStateClosing"})
        self.assertFalse(window.qr_box.get_visible())
        self.assertFalse(window._qr_link)

    @patch("sona_telegram.login.shutil.which", return_value=None)
    def test_said_again_after_unlock(self, _which):
        window = self.a_window()
        window.show_qr_confirmation("first")
        self.assertEqual(window.announce.call_count, 1)
        window.locked = True
        window.show_qr_confirmation("first")
        self.assertEqual(window.announce.call_count, 1)     # nothing new is said
        window.locked = False
        window.show_qr_confirmation("first")
        self.assertEqual(window.announce.call_count, 2)     # and it is said when you are back

    @patch("sona_telegram.login.shutil.which", return_value=None)
    def test_stopping_only_while_it_waits(self, _which):
        window = self.a_window()
        window.key_stop_adding = Mock(return_value=False)
        window.model = Mock()
        for state, stopped in (("authorizationStateWaitOtherDeviceConfirmation", True),
                               ("authorizationStateReady", False),
                               ("authorizationStateWaitPassword", False)):
            window.app.account.destroy.reset_mock()
            window.model.auth = {"@type": state}
            window.stop_qr_login()
            self.assertEqual(window.app.account.destroy.called, stopped, state)
