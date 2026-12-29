"""Coming to the front is little work for the window, so that a screen
reader needs not wait: no animations, and the words of the rows are not
measured again. Needs a display: run it with
xvfb-run -a python3 tests/test_in_front.py, or it is skipped."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import helpers

assert helpers.HERE  # it puts the program on the path

try:
    from sona_telegram.app import App, Gio, GLib, Gtk
    from sona_telegram.widgets import TextRow
    checked = Gtk.init_check()
    HAVE = checked[0] if isinstance(checked, tuple) else bool(checked)
except (ImportError, ValueError):
    HAVE = False


def settle():
    loop = GLib.MainLoop()
    GLib.timeout_add(100, loop.quit)
    loop.run()


@unittest.skipUnless(HAVE, "no display")
class InFront(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="tg-in-front-")
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        cls.settings = Gtk.Settings.get_default()
        cls.settings.set_property("gtk-enable-animations", True)
        cls.settings.set_property("gtk-theme-name", "Adwaita")
        with mock.patch.dict(os.environ, {"XDG_%s_HOME" % k: "%s/%s" % (cls.tmp, k.lower())
                                          for k in ("CONFIG", "DATA", "STATE", "CACHE")}):
            cls.app = App()
            cls.app.set_flags(cls.app.get_flags() | Gio.ApplicationFlags.NON_UNIQUE)
            cls.app.register()

    def test_no_animations(self):
        self.assertFalse(self.settings.get_property("gtk-enable-animations"))

    def window(self):
        """One with rows, not in front; and a row's words."""
        window, rows = Gtk.Window(), Gtk.ListBox()
        self.addCleanup(window.destroy)
        for i in range(3):
            rows.add(TextRow(i, "Some words"))
        window.add(rows)
        window.show_all()
        rows.select_row(rows.get_row_at_index(0))
        settle()                # (while it opens, GTK sets this itself)
        window.set_state_flags(Gtk.StateFlags.BACKDROP, False)
        settle()
        return window, rows.get_row_at_index(2).lab

    def changes(self):
        """How often the words of a row change their looks when the window
        comes to the front."""
        window, lab = self.window()
        again = []
        lab.connect("style-updated", again.append)
        window.unset_state_flags(Gtk.StateFlags.BACKDROP)
        settle()
        self.assertFalse(lab.get_state_flags() & Gtk.StateFlags.BACKDROP)
        return len(again)

    def test_rows_are_not_measured_again(self):
        self.assertEqual(self.changes(), 0)

    def test_a_theme_without_the_color(self):
        self.addCleanup(self.settings.notify, "gtk-theme-name")
        with mock.patch.object(Gtk.StyleContext, "lookup_color", lambda *_: (False, None)):
            self.settings.notify("gtk-theme-name")
        self.assertTrue(self.changes(), "the words have the color of the theme")


if __name__ == "__main__":
    unittest.main()
