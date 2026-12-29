# Sona Telegram: public channel search, Saved Messages tags and channel inboxes.
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

from . import wording
from .pages import PageList


class Discovery:
    def similar_channels(self, chat_id):
        def visit(other):
            self.app.client.request({"@type": "openChatSimilarChat", "chat_id": chat_id, "opened_chat_id": other})
            self.open_chat(other)

        def show(result):
            self.list_page("Channels similar to " + self.model.chat(chat_id), "Similar channels",
                           [(cid, self.public_words(cid)) for cid in result.get("chat_ids", [])],
                           open_row=visit, buttons=(("Open", visit, "Enter"),), empty="No similar channels.")
        self.ask({"@type": "getChatSimilarChats", "chat_id": chat_id}, show)

    def saved_tags(self):
        if not self.model.options.get("is_premium"):
            self.announce("Filtering Saved Messages by tag requires Telegram Premium.")
            return

        def show(result):
            tags = result.get("tags", [])

            def name(i):
                entry = tags[i]
                return entry.get("label") or self.reaction_name(entry["tag"])

            def find(i, query=""):
                self.post_results("Saved Messages tagged " + name(i),
                                  {"@type": "searchSavedMessages", "saved_messages_topic_id": 0,
                                   "tag": tags[i]["tag"], "query": query, "from_message_id": 0, "offset": 0})

            def search(i):
                words = self.ask_text("Search tagged messages", "Search", ok="_Search")
                if words is not None:
                    find(i, words.strip())

            def rename(i):
                got = self.form("Edit tag label", [("text", "label", "Label", tags[i].get("label", ""))],
                                about="Leave blank to remove the label.",
                                check=lambda v: "Use at most 12 characters." if len(v["label"]) > 12 else "")
                if got:
                    self.ask({"@type": "setSavedMessagesTagLabel", "tag": tags[i]["tag"], "label": got["label"]},
                             lambda _: self.saved_tags())

            self.list_page("Saved Messages tags", "Tags",
                           [(i, f"{name(i)}, {entry['count']}") for i, entry in enumerate(tags)],
                           open_row=find, buttons=(("Open", find, "Enter"), ("Search...", search),
                                                   ("Edit label...", rename)),
                           empty="No tags yet. React to a message in Saved Messages to tag it.")
        self.ask({"@type": "getSavedMessagesTags", "saved_messages_topic_id": 0}, show)

    def search_public_posts(self):
        query = (self.ask_text("Search public posts", "Words, hashtag or cashtag", ok="_Search",
                               about="Searches public channels. Only free searches are used.") or "").strip()
        if not query:
            return
        if query.startswith(("#", "$")) and len(query.split()) == 1:
            request = {"@type": "searchPublicMessagesByTag", "tag": query, "offset": ""}
        else:
            request = {"@type": "searchPublicPosts", "query": query, "offset": "", "star_count": 0}
        self.post_results("Public posts matching " + query, request)

    def post_results(self, title, request):
        saved = request["@type"] == "searchSavedMessages"
        cursor = "from_message_id" if saved else "offset"

        def fill(box):
            def go(key):
                self.open_chat(key[0], target=key[1])

            view = PageList(self, "Messages" if saved else "Posts", [], open_row=go,
                            buttons=(("Open", go, "Enter"),), empty="Searching.")
            box.pack_start(view, True, True, 0)
            query = dict(request, limit=50)

            def load():
                more.set_sensitive(False)
                self.app.client.request(query.copy(), answer)

            def answer(result):
                if box is not self.page_body:
                    return
                error = ""
                if result.get("@type") == "error":
                    more.set_sensitive(True)
                    error = wording.error_words(result)
                elif result.get("are_limits_exceeded"):
                    error = "Free public post searches are used up. No Stars were spent."
                if error:
                    view.placeholder.set_text(error)
                    self.announce(error)
                    return
                first = None
                for m in result.get("messages", []):
                    key = (m["chat_id"], m["id"])
                    if view.row_of(key) is not None:
                        continue
                    text = wording.message_words(m, self.model)
                    if not saved:
                        text = self.model.chat(key[0]) + ". " + text
                    row = view.put(key, text)
                    first = first or row
                offset = result.get("next_from_message_id" if saved else "next_offset")
                more.set_sensitive(bool(offset and offset != query[cursor]))
                if first and query[cursor]:
                    first.grab_focus()
                    view.list.select_row(first)
                query[cursor] = offset
                if not view.list.get_children():
                    view.placeholder.set_text("No matches.")
                    self.announce("No matches.")

            more = self.add_button(box, "Load more", load)
            load()
        self.open_page(title, fill)

    def channel_messages(self, channel):
        def got(full):
            chat_id = full.get("direct_messages_chat_id")
            if chat_id:
                self.open_chat(chat_id)
            else:
                self.announce("Direct messages are unavailable for this channel.")
        self.ask({"@type": "getSupergroupFullInfo",
                  "supergroup_id": self.model.type_of(channel)["supergroup_id"]}, got)

    def direct_inbox(self, chat_id, leave=False):
        if leave:
            self.leave_chat()
            self.show_right("none")

        def fill(box):
            def go(tid):
                self.open_chat(chat_id, topic={"@type": "messageTopicDirectMessages",
                                               "direct_messages_chat_topic_id": tid})

            view = PageList(self, "Conversations", [], open_row=go, buttons=(("Open", go, "Enter"),),
                            empty="Loading conversations.")
            box.pack_start(view, True, True, 0)
            self.inbox = (chat_id, view)
            topics = self.model.direct_topics.setdefault(chat_id, {})
            def order(a, b):
                left, right = int(topics[a.key]["order"]), int(topics[b.key]["order"])
                return (right > left) - (right < left)

            view.list.set_sort_func(order)
            for tid in list(topics):
                self.came_direct(chat_id, tid)

            def load():
                more.set_sensitive(False)
                self.app.client.request({"@type": "loadDirectMessagesChatTopics", "chat_id": chat_id,
                                         "limit": 50}, done)

            def done(result):
                if box is not self.page_body:
                    return
                end = result.get("code") == 404
                more.set_sensitive(not end)
                words = "No conversations." if end else "Load more conversations."
                if result.get("@type") == "error" and not end:
                    words = wording.error_words(result)
                    self.announce(words)
                view.placeholder.set_text(words)
                if end and not topics:
                    self.announce(words)

            more = self.add_button(box, "Load more conversations", load)
            load()
        self.open_page("Direct messages in " + self.model.chat(chat_id), fill)

    def came_direct(self, chat_id, tid):
        if self.current_chat == chat_id and self.model.open_topic:
            self.update_header()
        shown, view = getattr(self, "inbox", (None, None))
        if shown != chat_id or self.page_body is None or view.get_parent() is not self.page_body:
            return
        topic = self.model.direct_topics[chat_id].get(tid)
        if not topic:
            view.take(tid)
            return
        last = topic.get("last_message")
        words = wording.chat_words(self.model.sender(topic["sender_id"]), topic.get("unread_count", 0),
                                   preview=wording.preview_words(last, self.model, True),
                                   when=wording.time_words(last.get("date")) if last else "")
        view.put(tid, words).changed()
