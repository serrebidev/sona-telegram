# Sona Telegram: categories and their results on chat profiles.
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import gi

gi.require_version('Gdk', '3.0')

from . import shared, wording
from .pages import PageList

gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk

# TDLib has no search filters for these. Read history only on demand.
HISTORY = {
    "messageChecklist": "Checklists", "messageSticker": "Stickers",
    "messageContact": "Contacts", "messageLocation": "Locations",
    "messageVenue": "Venues", "messageCall": "Calls", "messageDice": "Dice",
    "messageGame": "Games", "messageStory": "Shared stories",
    "messageLiveLocation": "Live locations", "messageInvoice": "Invoices",
    "messagePaidMedia": "Paid media", "messageGroupCall": "Group calls",
    "messageGift": "Gifts in this chat", "messageUpgradedGift": "Upgraded gifts in this chat",
}


def gift_words(item, model):
    gift = item["gift"]["gift"]
    title = gift.get("title") or (gift.get("sticker") or {}).get("emoji") or "Gift"
    if gift.get("number"):
        title += f" #{gift['number']}"
    elif gift.get("star_count"):
        title += ", " + wording.plural(gift["star_count"], "Star")
    sender = item.get("sender_id")
    return wording.sentences([title, "From " + model.sender(sender) if sender and not item.get("is_private") else "",
                              wording.text_of(item.get("text")), wording.time_words(item.get("date"))])


class ProfileLists(Gtk.Box):
    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, homogeneous=True)
        self.window = window
        self.categories = PageList(window, "Categories", [], open_row=lambda _: self.results.focus())
        self.results = PageList(window, "Results", [], open_row=self.activate)
        self.pack_start(self.categories, True, True, 0)
        self.pack_start(self.results, True, True, 0)
        self.categories.list.connect("row-selected", self.select)
        self.timer = 0
        self.chat_id = 0
        self.request = None

    def reset(self, chat_id):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.request = None
        self.chat_id = 0
        for view in (self.categories, self.results):
            for row in view.list.get_children():
                view.list.remove(row)
        model = self.window.model
        self.set_visible(bool(chat_id))
        if not self.get_visible():
            return
        for key, name, *_ in shared.KINDS:
            if key != "photo_video":
                self.categories.put(key, name)
        for key, name in HISTORY.items():
            self.categories.put(key, name)
        if model.is_private(chat_id) or model.kind(chat_id) == "channel":
            self.categories.put("gifts", "Gifts")
        if model.type_of(chat_id).get("supergroup_id"):
            self.categories.put("linked", "Discussion group" if model.kind(chat_id) == "channel" else "Linked channel")
        if model.user_of(chat_id) and model.user_of(chat_id) != model.me and not model.is_bot(chat_id):
            self.categories.put("groups", "Groups in common")
            self.categories.put("channel", "Profile channel")
        self.categories.put("folders", "Your folders containing this chat")
        self.chat_id = chat_id
        first = self.categories.list.get_row_at_index(0)
        if self.categories.list.get_selected_row() is first:
            self.select(self.categories.list, first)
        else:
            self.categories.list.select_row(first)

    def select(self, _list, row):
        if not self.chat_id or row is None:
            return
        if self.timer:
            GLib.source_remove(self.timer)
        self.request = None
        self.kind = row.key
        self.offset = None
        self.media = shared.MediaList(self.chat_id, row.key) if row.key in shared.KIND else None
        self.results.list.get_accessible().set_name(row.text)
        self.results.placeholder.set_text("Loading " + wording.small(row.text) + ".")
        for child in self.results.list.get_children():
            self.results.list.remove(child)
        self.results.settle()
        self.timer = GLib.timeout_add(200, self.load)

    def load(self):
        self.timer = 0
        model, chat, kind = self.window.model, self.chat_id, self.kind
        user = model.user_of(chat)
        if kind == "folders":
            self.finish([(key, name) for key, name in model.lists()
                         if key.startswith("folder:") and model.in_list(chat, key)])
            return
        if self.media:
            query = self.media.next_query()
        elif kind == "groups":
            query = {"@type": "getGroupsInCommon", "user_id": user, "offset_chat_id": self.offset or 0, "limit": 100}
        elif kind == "channel":
            query = {"@type": "getUserFullInfo", "user_id": user}
        elif kind == "linked":
            query = {"@type": "getSupergroupFullInfo", "supergroup_id": model.type_of(chat)["supergroup_id"]}
        elif kind == "gifts":
            owner = ({"@type": "messageSenderUser", "user_id": user} if user else
                     {"@type": "messageSenderChat", "chat_id": chat})
            query = {"@type": "getReceivedGifts", "owner_id": owner,
                     "exclude_unsaved": True, "offset": self.offset or "", "limit": 50}
        else:
            query = {"@type": "getChatHistory", "chat_id": chat, "from_message_id": self.offset or 0,
                     "offset": 0, "limit": 100, "only_local": False}
        self.request = query

        def answer(result):
            if self.request is not query:
                return
            self.request = None
            if result.get("@type") == "error":
                self.finish([], error=wording.error_words(result))
            elif self.media:
                items = self.media.add(result)
                self.finish([(m["id"], shared.item_words(kind, m, model)) for m in items],
                            self.media.next_from)
            elif kind == "groups":
                ids = result.get("chat_ids") or []
                self.finish([(i, model.chat(i)) for i in ids], ids[-1] if len(ids) == 100 else None)
            elif kind in ("channel", "linked"):
                channel = result.get("personal_chat_id" if kind == "channel" else "linked_chat_id")
                self.finish([(channel, model.chat(channel))] if channel else [])
            elif kind == "gifts":
                self.finish([((self.offset, i), gift_words(g, model)) for i, g in enumerate(result.get("gifts", []))],
                            result.get("next_offset"))
            else:
                messages = result.get("messages") or []
                self.finish([(m["id"], wording.message_words(m, model)) for m in messages
                             if m["id"] != self.offset and m["content"]["@type"] == kind],
                            messages[-1]["id"] if messages else None)
        self.window.app.client.request(query, answer)

    def finish(self, items, offset=None, error=""):
        view = self.results
        more = offset and offset != self.offset
        old = view.row_of("more")
        for key, text in items:
            view.put(key, text)
        if old and error:
            old.set_text(error + " Press Enter to retry.")
            if old.is_focus():
                self.window.announce(old.text)
            return
        if old:
            view.take("more")
        if more:
            self.offset = offset
            label = "Load more"
            if self.kind in HISTORY:
                label = "Search older messages" if items else "No matches on this page. Search older messages"
            view.put("more", label)
        view.placeholder.set_text(error or "Nothing here.")
        if view.list.is_focus() and not view.list.get_children():
            self.window.announce(view.placeholder.get_text())

    def activate(self, key):
        if key == "more":
            if self.request is None:
                self.load()
        elif self.kind == "folders":
            self.window.to_folder(key)
        elif self.kind in ("groups", "channel", "linked"):
            self.window.open_chat(key)
        elif self.kind == "gifts":
            self.window.announce(self.results.row_of(key).text)
        else:
            self.window.open_chat(self.chat_id, target=key)
