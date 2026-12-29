"""Run with PYTHONPATH=. xvfb-run -a python3 tests/discovery.py. No Telegram connection."""

from types import SimpleNamespace

from sona_telegram.window import Gtk, Window
from sona_telegram.discovery import Discovery
from sona_telegram.model import Model


class Screen(Discovery):
    add_button = Window.add_button
    list_page = Window.list_page
    reaction_name = Window.reaction_name
    public_words = Window.public_words
    history_query = Window.history_query
    topic_name = Window.topic_name
    send_content = Window.send_content
    current_chat = 0
    editing = False

    def __init__(self):
        self.model = Model()
        self.model.me = 1
        self.model.users[2] = {"id": 2, "first_name": "Alice"}
        self.model.chats[-9] = {"title": "News", "type": {"@type": "chatTypeSupergroup",
                                                         "is_channel": True, "supergroup_id": 9}}
        self.app = SimpleNamespace(client=SimpleNamespace(request=self.ask))
        self.requests = []
        self.spoken = []

    def ask(self, query, callback=None):
        self.requests.append((query, callback))

    def answer(self, kind, result, **expected):
        query, callback = self.requests.pop(0)
        assert query["@type"] == kind, query
        for key, value in expected.items():
            assert query[key] == value, query
        if callback:
            callback(result)

    def ask_text(self, *args, **kwargs):
        return self.query

    def form(self, *args, **kwargs):
        assert kwargs["check"]({"label": "a" * 13})
        return {"label": "Books"}

    def get_focus(self):
        return None

    def announce(self, words):
        self.spoken.append(words)

    def open_page(self, title, fill):
        self.page_body = Gtk.Box()
        fill(self.page_body)
        self.view = self.page_body.get_children()[0]

    def open_chat(self, chat_id, target=0, topic=None):
        self.current_chat = self.model.open_chat = chat_id
        self.target = target
        self.model.open_topic = topic

    def reply_object(self):
        return None

    def reply_sent(self):
        pass


def run():
    w = Screen()
    w.saved_tags()
    assert not w.requests and "Premium" in w.spoken[-1]
    w.model.options["is_premium"] = True
    tag = {"@type": "reactionTypeEmoji", "emoji": "👍"}
    tags = {"tags": [{"tag": tag, "count": 1, "label": "Reading"}]}
    w.saved_tags()
    w.answer("getSavedMessagesTags", tags, saved_messages_topic_id=0)
    assert w.view.row_of(0).text == "Reading, 1"
    w.view.list.select_row(w.view.row_of(0))
    w.view.buttons.get_children()[2].clicked()
    w.answer("setSavedMessagesTagLabel", {}, label="Books", tag=tag)
    w.answer("getSavedMessagesTags", tags)
    w.view.open_row(0)
    w.answer("searchSavedMessages", {"messages": [], "next_from_message_id": 0}, tag=tag)
    w.similar_channels(-1)
    w.answer("getChatSimilarChats", {"chat_ids": [-9]}, chat_id=-1)
    w.view.open_row(-9)
    w.answer("openChatSimilarChat", {}, opened_chat_id=-9)
    assert w.current_chat == -9
    w.query = "news"
    w.search_public_posts()
    post = {"id": 20, "chat_id": -9, "date": 100, "content": {"@type": "messageText", "text": {"text": "Report"}}}
    w.answer("searchPublicPosts", {"messages": [post], "next_offset": "next"}, star_count=0)
    assert "Report" in w.view.row_of((-9, 20)).text
    w.page_body.get_children()[1].clicked()
    w.answer("searchPublicPosts", {"@type": "error", "message": "Offline"}, offset="next", star_count=0)
    assert w.page_body.get_children()[1].get_sensitive()
    w.page_body.get_children()[1].clicked()
    w.answer("searchPublicPosts", {"are_limits_exceeded": True}, offset="next", star_count=0)
    assert "No Stars" in w.spoken[-1]
    w.view.open_row((-9, 20))
    assert w.target == 20
    w.query = "#news"
    w.search_public_posts()
    w.answer("searchPublicMessagesByTag", {"messages": []}, tag="#news")
    w.channel_messages(-9)
    w.answer("getSupergroupFullInfo", {"direct_messages_chat_id": -10}, supergroup_id=9)
    assert w.current_chat == -10
    w.model.chats[-10] = {"type": {"@type": "chatTypeSupergroup", "supergroup_id": 10}}
    w.model.supergroups[10] = {"is_administered_direct_messages_group": True}
    assert w.model.direct_inbox_chat(-10)
    w.direct_inbox(-10)
    for tid, order in [(4, "8"), (5, "10"), (6, "1"), (6, "0")]:
        topic = {"chat_id": -10, "id": tid, "order": order, "unread_count": 2,
                 "sender_id": {"@type": "messageSenderUser", "user_id": 2}}
        for event, cid, key in w.model.apply({"@type": "updateDirectMessagesChatTopic", "topic": topic}):
            getattr(w, "came_" + event)(cid, key)
    w.answer("loadDirectMessagesChatTopics", {"@type": "error", "code": 404}, chat_id=-10)
    assert [r.key for r in w.view.list.get_children()] == [5, 4]
    w.view.open_row(5)
    assert w.topic_name(w.model.open_topic) == "Alice"
    assert w.history_query(0, 0, 30) == {"@type": "getDirectMessagesChatTopicHistory", "chat_id": -10,
                                         "topic_id": 5, "from_message_id": 0, "offset": 0, "limit": 30}
    w.send_content({"@type": "inputMessageText"})
    w.answer("sendMessage", {}, chat_id=-10, topic_id={"@type": "messageTopicDirectMessages",
                                                       "direct_messages_chat_topic_id": 5})
    assert not w.requests
    print("Discovery checks passed")


if __name__ == "__main__":
    run()
