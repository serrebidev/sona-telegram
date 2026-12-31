# Sona Telegram: public channel search, Saved Messages tags and channel inboxes.
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

from . import wording
from .pages import PageList


class Discovery:
    """Finding channels and posts, tags, and channel inboxes (a part of window.Window)."""

    inbox = (0, None)           # the channel's inbox, and the list of who wrote, on its page

    def similar_channels(self, chat_id):
        def visit(other):
            self.app.client.request({"@type": "openChatSimilarChat", "chat_id": chat_id, "opened_chat_id": other})
            self.open_chat(other)

        def show(result):
            self.list_page("Channels similar to " + self.model.chat(chat_id), "Similar channels",
                           [(cid, self.public_words(cid, "")) for cid in result.get("chat_ids", [])],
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
                                check=lambda v: "Use at most 12 characters." if len(v["label"].strip()) > 12 else "")
                if got:
                    self.ask({"@type": "setSavedMessagesTagLabel", "tag": tags[i]["tag"], "label": got["label"].strip()},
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
        """The messages that a search finds, as a page; more of them come
        while you go down the list."""
        saved = request["@type"] == "searchSavedMessages"
        cursor, following = ("from_message_id", "next_from_message_id") if saved else ("offset", "next_offset")
        query, found, now = dict(request, limit=50), [], {"list": None, "busy": False, "end": False, "over": ""}

        def go(key):
            self.open_chat(key[0], target=key[1])

        def fill(box):
            now["list"] = PageList(self, "Messages" if saved else "Posts", found, open_row=go,
                                   buttons=(("Open", go, "Enter"),), empty="Searching.", more=load)
            box.pack_start(now["list"], True, True, 0)
            if now["over"]:
                # The search is over: a page built again (Settings was
                # over it, say) shows its answer, not "Searching.".
                now["list"].placeholder.set_text(now["over"])
            elif not found:
                load()

        def load():
            if not now["busy"] and not now["end"]:
                now["busy"] = True
                self.app.client.request(query.copy(), answer)

        def answer(result):
            now["busy"] = False
            view = now["list"]
            if view.get_parent() is None:
                return                      # you left the page
            wrong = ""
            if result.get("@type") == "error":
                wrong = wording.error_words(result)
            elif result.get("are_limits_exceeded"):
                now["end"] = True
                now["over"] = wrong = "Your free searches for today are used up. No Stars were spent."
            if wrong:
                view.placeholder.set_text(wrong)
                self.announce(wrong)
                return
            # First of all: a row that is selected may ask for more at once.
            offset = result.get(following)
            now["end"] = not offset or offset == query[cursor]
            query[cursor] = offset
            before = len(found)
            there = {key for key, _words in found}
            for m in result.get("messages") or []:
                key = m["chat_id"], m["id"]
                if key not in there:
                    words = self.model.message_words(m)
                    found.append((key, words if saved else self.model.chat(key[0]) + ". " + words))
                    view.put(*found[-1])
            if len(found) == before and not now["end"]:
                load()                      # TDLib may give none at a time, and still have more
            elif not found:
                now["over"] = "No matches."
                view.placeholder.set_text(now["over"])
                self.announce(now["over"])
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
        """Who wrote to a channel of yours, as a page."""
        def more(then=None):
            # They come as updates, also when all are here (an error).
            self.app.client.request({"@type": "loadDirectMessagesChatTopics", "chat_id": chat_id, "limit": 50}, then)

        def show(result):
            if result.get("@type") == "error" and result.get("code") != 404:
                self.announce(wording.error_words(result))
            here = (self.model.open_topic or {}).get("direct_messages_chat_topic_id")
            if leave and self.current_chat == chat_id:
                self.leave_chat()
                self.show_right("none")

            def go(tid):
                self.open_chat(chat_id, topic={"@type": "messageTopicDirectMessages",
                                               "direct_messages_chat_topic_id": tid})

            def fill(box):
                topics = self.model.direct_topics.get(chat_id) or {}
                order = sorted(topics, key=lambda t: int(topics[t]["order"]), reverse=True)
                view = PageList(self, "Conversations", [(t, self.direct_words(chat_id, t)) for t in order], open_row=go,
                                search=len(order) > 12, buttons=(("Open", go, "Enter"),),
                                empty="Nobody has written to this channel yet.", more=more)
                box.pack_start(view, True, True, 0)
                self.inbox = (chat_id, view)
                row = view.row_of(here)
                if row is not None:
                    view.list.select_row(row)
            self.open_page("Direct messages in " + self.model.chat(chat_id), fill)
        more(show)

    def direct_words(self, chat_id, tid):
        topic = self.model.direct_topics[chat_id][tid]
        last = topic.get("last_message")
        return wording.chat_words(self.model.sender(topic["sender_id"]), topic.get("unread_count", 0),
                                  about=["marked as unread"] if topic.get("is_marked_as_unread") else (),
                                  preview=wording.preview_words(last, self.model, True) if last else "",
                                  when=wording.time_words(last["date"]) if last else "")

    def came_direct(self, chat_id, tid):
        if self.current_chat == chat_id and self.model.open_topic:
            self.update_header()
            if (self.model.open_topic or {}).get("direct_messages_chat_topic_id") == tid:
                # They read your messages in the conversation that is
                # open: its rows say "Seen" now, not only the header.
                self.refresh_all()
        shown, view = self.inbox
        if shown != chat_id or view.get_parent() is None:
            return
        topics = self.model.direct_topics[chat_id]
        if tid not in topics:
            view.take(tid)
            return
        # One that is there stays where it is while you read; a new one
        # goes where it belongs.
        mine = int(topics[tid]["order"])
        view.put(tid, self.direct_words(chat_id, tid), sum(
            1 for row in view.list.get_children() if row.key in topics and int(topics[row.key]["order"]) > mine))
