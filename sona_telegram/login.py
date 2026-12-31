# Sona Telegram: the pages before you are logged in: a moment to wait, no
# API ID, and the login, a box at a time.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import shutil
import subprocess

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib, Gtk  # noqa: E402

from . import config, notices, wording  # noqa: E402
from .widgets import label, read_only_text  # noqa: E402

TITLE = "Sona Telegram"
AUTH_WORDS = {
    "authorizationStateWaitTdlibParameters": "Starting Telegram.",
    "authorizationStateLoggingOut": "Logging out.",
    "authorizationStateClosing": "Closing.",
    "authorizationStateClosed": "Closed.",
}

OTHER_WAYS = {
    "authorizationStateWaitRegistration":
        "This phone number has no Telegram account yet. Make one with the Telegram app on a phone.",
    "authorizationStateWaitPremiumPurchase":
        "Telegram asks for a payment to log in with this phone number here. Log in with the Telegram app on a phone.",
}


class Login:
    """The pages before the chats (a part of window.Window)."""

    def page_box(self, heading):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)
        h = label("")
        h.set_markup("<span size='x-large' weight='bold'>%s</span>" % GLib.markup_escape_text(heading))
        box.pack_start(h, False, False, 0)
        return box, h

    def start_qr_login(self):
        """Ask Telegram for a QR code login link confirmed on another device."""
        other_ids = [a.model.me for a in self.app.others() if a.ready() and a.model.me]
        self.login_error.set_text("")
        self.qr_button.set_sensitive(False)

        def answer(result):
            self.qr_button.set_sensitive(True)
            if self.step == "phone" and result.get("@type") == "error":
                self.login_failed(result)
        self.app.client.request({"@type": "requestQrCodeAuthentication", "other_user_ids": other_ids}, answer)

    def show_qr_confirmation(self, link):
        """Refresh in place. Keep the short-lived login link out of speech and process arguments."""
        self.step = None
        first = not self._qr_link or self.qr_again
        self.qr_again = bool(self.locked)       # locked away, it is said and focused when you are back
        self._qr_link = link
        self.qr_image.clear()
        words = "On your phone open Telegram, Settings, Devices, Link Desktop Device."
        program = shutil.which("qrencode")
        if program and link:
            try:
                image = subprocess.run([program, "-o", "-", "-s", "6"], input=link.encode(),
                                       capture_output=True, timeout=5, check=True)
                loader = GdkPixbuf.PixbufLoader.new_with_type("png")
                loader.write(image.stdout)
                loader.close()
                self.qr_image.set_from_pixbuf(loader.get_pixbuf())
            except (OSError, GLib.Error, subprocess.SubprocessError):
                pass
        if self.qr_image.get_pixbuf() is None:
            words = ("No QR code can be shown: the program qrencode is not installed. " if not program
                     else "No QR code can be shown. ") + \
                    "Telegram's phone apps cannot log in from the link itself, only from the picture."
        self.wait("Telegram asks you to confirm this login on another device. " + words, speak=first)
        self.qr_box.show()
        self.qr_copy.set_sensitive(bool(link))
        account = self.app.account
        self.qr_stop.set_label("_Back to " + account.before.name().replace("_", "__") if account.adding
                               else "Use a _phone number")
        if first:
            (self.qr_copy if self.qr_image.get_pixbuf() is not None else self.qr_stop).grab_focus()

    def stop_qr_login(self):
        """TDLib takes no phone number while it waits for the other device:
        it has to start anew. Only while it still waits: if the phone has
        just confirmed, this login is an account now, and is left alone."""
        if (self.model.auth or {}).get("@type") != "authorizationStateWaitOtherDeviceConfirmation":
            return
        if not self.key_stop_adding():
            self.app.account.destroy()

    def _copy_qr_link(self, *_):
        if self._qr_link:
            self.copy(self._qr_link)
            self.announce("Login link copied.")

    def wait_page(self):
        box, _ = self.page_box(TITLE)
        self.wait_label = label("Starting Telegram.")
        box.pack_start(self.wait_label, False, False, 0)
        self._qr_link = ""
        self.qr_again = False
        self.qr_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.qr_box.set_no_show_all(True)
        self.qr_image = Gtk.Image()
        self.qr_image.get_accessible().set_name("QR code to scan with Telegram on your phone")
        self.qr_copy = Gtk.Button.new_with_mnemonic("_Copy link")
        self.qr_copy.connect("clicked", self._copy_qr_link)
        self.qr_stop = Gtk.Button.new_with_mnemonic("Use a _phone number")
        self.qr_stop.connect("clicked", lambda *_: self.stop_qr_login())
        self.qr_box.pack_start(self.qr_image, False, False, 0)
        row = Gtk.Box(spacing=8)
        row.pack_start(self.qr_copy, False, False, 0)
        row.pack_start(self.qr_stop, False, False, 0)
        self.qr_box.pack_start(row, False, False, 0)
        self.qr_image.show()
        row.show_all()
        box.pack_start(self.qr_box, False, False, 0)
        return box

    def missing_page(self):
        box, _ = self.page_box("A Telegram API ID is needed")
        self.missing_text, sc = read_only_text("What is missing", "")
        box.pack_start(sc, True, True, 0)
        row = Gtk.Box(spacing=8)
        again = Gtk.Button.new_with_mnemonic("T_ry again")
        again.connect("clicked", lambda *_: self.app.check_api())
        folder = Gtk.Button.new_with_mnemonic("Open the _folder")
        folder.connect("clicked", lambda *_: self.open_config_folder())
        row.pack_start(again, False, False, 0)
        row.pack_start(folder, False, False, 0)
        box.pack_start(row, False, False, 0)
        return box

    def show_missing(self, problem, fetched=False):
        self.missing_text.get_buffer().set_text(config.missing_api_words(problem, fetched))
        self.show_page("missing")
        notices.test_log("MISSING", "fetch failed" if fetched else "no API ID")
        self.missing_text.grab_focus()

    def open_config_folder(self):
        folder = config.private_dir(config.config_dir())
        notices.start(["xdg-open", folder])

    def login_page(self):
        box, _ = self.page_box("Log in to Telegram")
        self.login_info = label("")
        box.pack_start(self.login_info, False, False, 0)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8)
        self.login_rows = {}
        steps = [
            ("phone", "_Phone number:", "Include country code, e.g. +1 555 123 4567"),
            ("code", "_Code from Telegram:", ""),
            ("password", "Two-step _password:", ""),
            ("recovery", "_Code from your email:", ""),
            ("email", "_Email address:", "Login email"),
            ("email_code", "Code from the _email:", ""),
        ]
        for n, (step, text, hint) in enumerate(steps):
            lab = label(text, mnemonic=True, wrap=False)
            entry = Gtk.Entry()
            entry.set_hexpand(True)
            entry.set_activates_default(True)
            entry.get_accessible().set_name(text.replace("_", "").rstrip(":"))
            if hint:
                entry.set_placeholder_text(hint)
                entry.get_accessible().set_description(hint)
            if step == "password":
                entry.set_visibility(False)
                entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            elif step in ("phone",):
                entry.set_input_purpose(Gtk.InputPurpose.PHONE)
            elif step in ("code", "email_code", "recovery"):
                entry.set_input_purpose(Gtk.InputPurpose.DIGITS)
            lab.set_mnemonic_widget(entry)
            grid.attach(lab, 0, n, 1, 1)
            grid.attach(entry, 1, n, 1, 1)
            self.login_rows[step] = (lab, entry)
        box.pack_start(grid, False, False, 0)
        self.login_error = label("")
        box.pack_start(self.login_error, False, False, 0)
        row = Gtk.Box(spacing=8)
        self.next_button = Gtk.Button.new_with_mnemonic("_Next")
        self.next_button.set_can_default(True)
        self.next_button.connect("clicked", lambda *_: self.login_next())
        self.resend_button = Gtk.Button.new_with_mnemonic("Send the code a_gain")
        self.resend_button.connect("clicked", lambda *_: self.resend_code())
        self.other_number = Gtk.Button.new_with_mnemonic("Use _another number")
        self.other_number.connect("clicked", lambda *_: self.show_step("phone", ""))
        self.forgot_button = Gtk.Button.new_with_mnemonic("_Forgot the password")
        self.forgot_button.connect("clicked", lambda *_: self.forgot_password())
        self.qr_button = Gtk.Button.new_with_mnemonic("Log in with _QR code")
        self.qr_button.connect("clicked", lambda *_: self.start_qr_login())
        self.qr_button.set_no_show_all(True)
        self.login_back = Gtk.Button.new_with_mnemonic("_Back")
        self.login_back.set_tooltip_text("Escape.")
        self.login_back.connect("clicked", lambda *_: self.key_stop_adding())
        for b in (self.next_button, self.qr_button, self.resend_button, self.forgot_button,
                  self.other_number, self.login_back):
            row.pack_start(b, False, False, 0)
        box.pack_start(row, False, False, 0)
        return box

    def show_step(self, step, info):
        self.step = step
        self.show_page("login")
        for name, (lab, entry) in self.login_rows.items():
            lab.set_visible(name == step)
            entry.set_visible(name == step)
        self.resend_button.set_visible(step == "code")
        self.forgot_button.set_visible(step == "password")
        self.qr_button.set_visible(step == "phone")
        self.other_number.set_visible(step in ("code", "password", "recovery", "email", "email_code"))
        self.show_back()
        self.login_info.set_text(info)
        self.login_error.set_text("")
        entry = self.login_rows[step][1]
        # What the step is about is read with the box, as its description.
        hint = info or entry.get_placeholder_text() or ""
        entry.get_accessible().set_description(hint)
        notices.test_log("INFO", hint)
        self.next_button.grab_default()
        entry.grab_focus()

    def show_back(self):
        """The way back to the account that you have, when this is for one
        more."""
        account = self.app.account
        self.login_back.set_visible(account.adding)
        if account.adding:
            self.login_back.set_label("_Back to " + account.before.name().replace("_", "__"))

    def clear_qr(self):
        self._qr_link = ""
        self.qr_box.hide()
        self.qr_image.clear()

    def login_clear(self):
        """What was typed goes, and nothing is waited for any more."""
        self.step = None
        self.clear_qr()
        self.qr_button.set_sensitive(True)
        self.next_button.set_sensitive(True)
        for _label, entry in self.login_rows.values():
            entry.set_text("")

    def login_next(self):
        if not self.step:
            return
        entry = self.login_rows[self.step][1]
        value = entry.get_text().strip()
        if not value:
            self.login_failed({"message": "", "code": 0, "@empty": True})
            return
        queries = {
            "phone": {"@type": "setAuthenticationPhoneNumber", "phone_number": value},
            "code": {"@type": "checkAuthenticationCode", "code": value},
            "password": {"@type": "checkAuthenticationPassword", "password": value},
            "recovery": {"@type": "recoverAuthenticationPassword", "recovery_code": value,
                         "new_password": "", "new_hint": ""},
            "email": {"@type": "setAuthenticationEmailAddress", "email_address": value},
            "email_code": {"@type": "checkAuthenticationEmailCode", "code": {
                "@type": "emailAddressAuthenticationCode", "code": value}},
        }
        self.login_error.set_text("")
        if self.step == "phone" and self.there_already(value):
            return
        self.next_button.set_sensitive(False)

        def answer(result):
            self.next_button.set_sensitive(True)
            if result.get("@type") == "error":
                self.login_failed(result)
        self.app.client.request(queries[self.step], answer)
        if self.step in ("password", "code", "email_code", "recovery"):
            entry.set_text("")

    def there_already(self, phone):
        """Whether that account is logged in here, and only has to be shown."""
        digits = "".join(ch for ch in phone if ch.isdigit())
        for a in self.app.others():
            if a.ready() and digits and digits == (a.model.users.get(a.model.me) or {}).get("phone_number"):
                if self.question("You are logged in to this account already.", a.name() + " is one of your accounts "
                                 "here.", (("_Go to it", 1),)):
                    self.app.stop_adding(a)
                return True
        return False

    def login_failed(self, error):
        words = error.get("@words") or ("Type something first." if error.get("@empty")
                 else wording.error_words(error))
        self.login_error.set_text(words)
        self.announce(words)
        entry = self.login_rows[self.step][1]
        entry.grab_focus()

    def resend_code(self):
        def answer(result):
            words = (wording.error_words(result) if result.get("@type") == "error"
                     else "Telegram is sending the code again.")
            self.login_error.set_text(words)
            self.announce(words)
        self.app.client.request({"@type": "resendAuthenticationCode",
                                 "reason": {"@type": "resendCodeReasonUserRequest"}}, answer)

    def forgot_password(self):
        """Telegram sends a code to your recovery email, which switches the
        two-step password off."""
        if not (self.model.auth or {}).get("has_recovery_email_address"):
            self.login_failed({"message": "", "code": 0, "@words": (
                "Your account has no recovery email, so Telegram can't send you a code. "
                "On a device where you are logged in, you can change the password in Telegram's settings.")})
            return

        def answer(result):
            if result.get("@type") == "error":
                self.login_failed(result)
        self.app.client.request({"@type": "requestAuthenticationPasswordRecovery"}, answer)

    def show_auth(self, state):
        kind = state.get("@type", "")
        if self.locked and self.app.account.adding:
            if kind == "authorizationStateWaitOtherDeviceConfirmation":
                self.qr_again = True      # it is said, and focused, when you unlock
            return          # it is shown when you unlock
        if kind != "authorizationStateWaitOtherDeviceConfirmation":
            self.clear_qr()
        if kind == "authorizationStateWaitPhoneNumber":
            self.show_step("phone", "Include country code. Press Enter.")
        elif kind == "authorizationStateWaitCode":
            self.show_step("code", wording.code_type_words(state.get("code_info"), self.app.client.execute)
                           + " Press Enter to submit.")
        elif kind == "authorizationStateWaitPassword":
            pattern = state.get("recovery_email_address_pattern")
            if pattern:
                self.show_step("recovery", "Code sent to %s. Enter disables the two-step password." % pattern)
                return
            hint = state.get("password_hint")
            self.show_step("password", "Press Enter to submit." + (" Hint: %s." % hint if hint else ""))
        elif kind == "authorizationStateWaitEmailAddress":
            self.show_step("email", "Login email. Press Enter to submit.")
        elif kind == "authorizationStateWaitEmailCode":
            self.show_step("email_code", "Check your email. Press Enter to submit.")
        elif kind in OTHER_WAYS:
            # Nothing can be done about it here, but to try again.
            stays = self.step == "phone"
            self.show_step("phone", OTHER_WAYS[kind] + " Then type the phone number again, or another one.")
            if stays:
                self.announce(self.login_info.get_text())       # else it is read with the box
        elif kind == "authorizationStateWaitOtherDeviceConfirmation":
            self.show_qr_confirmation(state.get("link", ""))
        elif kind == "authorizationStateReady":
            self.step = None
            self.logged_in()
        else:
            self.wait(AUTH_WORDS.get(kind, "Starting Telegram."))

    def wait(self, text, speak=False):
        self.wait_label.set_text(text)
        self.show_page("wait")
        if speak:
            self.announce(text)
