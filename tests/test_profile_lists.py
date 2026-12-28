"""The Categories and Results lists of a profile: what they ask TDLib
for, and where Tab goes between them. Needs a display: run it with
xvfb-run -a python3 -m unittest tests.test_profile_lists, or it is
skipped."""

import unittest
from types import SimpleNamespace

import helpers

assert helpers.HERE  # it puts the program on the path

try:
    from sona_telegram.model import Model
    from sona_telegram.profile import GLib, ProfileLists
    from sona_telegram.widgets import Gtk, Stops
    checked = Gtk.init_check()
    HAVE = checked[0] if isinstance(checked, tuple) else bool(checked)
except Exception:
    HAVE = False


def settle():
    loop = GLib.MainLoop()
    GLib.timeout_add(260, loop.quit)
    loop.run()


def run():
    requests = []
    window = Gtk.Window()
    window.model = Model()
    window.model.chats[7] = {"type": {"@type": "chatTypePrivate", "user_id": 7}}
    window.app = SimpleNamespace(client=SimpleNamespace(request=lambda q, cb: requests.append((q, cb))))
    window.announce = print
    profile = ProfileLists(window)
    window.add(profile)
    window.show_all()
    profile.reset(7)
    categories, results = profile.categories, profile.results
    categories.focus()
    settle()
    query, stale = requests.pop()
    assert query["filter"]["@type"] == "searchMessagesFilterPhoto"
    categories.list.select_row(categories.row_of("video"))
    categories.list.select_row(categories.row_of("file"))
    settle()
    assert len(requests) == 1
    query, answer = requests.pop()
    assert query["filter"]["@type"] == "searchMessagesFilterDocument"
    answer({"messages": [{"chat_id": 7, "id": 8, "content": {"@type": "messageDocument",
                                                            "document": {"file_name": "Example.txt"}}}]})
    stale({"messages": []})
    assert Stops.tab_from(window, 1)
    assert window.get_focus() == results.row_of(8)
    assert "Example.txt" in results.row_of(8).text
    assert Stops.tab_from(window, -1)
    assert window.get_focus() == categories.row_of("file")
    categories.list.select_row(categories.row_of("messageChecklist"))
    settle()
    query, answer = requests.pop()
    assert query["@type"] == "getChatHistory"
    answer({"messages": [{"id": 6, "content": {"@type": "messageText"}}]})
    profile.activate("more")
    query, answer = requests.pop()
    assert query["from_message_id"] == 6
    answer({"messages": [{"id": 6, "content": {"@type": "messageText"}},
                         {"id": 5, "content": {"@type": "messageChecklist", "list": {"title": {"text": "Tasks"}}}}]})
    assert "Tasks" in results.row_of(5).text
    categories.list.select_row(categories.row_of("gifts"))
    settle()
    query, answer = requests.pop()
    assert query["@type"] == "getReceivedGifts" and query["owner_id"]["user_id"] == 7
    answer({"gifts": [{"gift": {"gift": {"title": "Ring", "number": 2}}}]})
    assert "Ring #2" in results.list.get_row_at_index(0).text
    categories.list.select_row(categories.row_of("groups"))
    settle()
    query, answer = requests.pop()
    assert query["@type"] == "getGroupsInCommon"
    answer({"chat_ids": []})
    assert Stops.tab_from(window, 1) and window.get_focus() == results.list
    assert Stops.tab_from(window, -1) and window.get_focus() == categories.row_of("groups")
    for channel in (False, True):
        window.model.chats[-2] = {"type": {"@type": "chatTypeSupergroup", "supergroup_id": 22, "is_channel": channel}}
        profile.reset(-2)
        assert categories.row_of("groups") is None
        assert bool(categories.row_of("gifts")) == channel
        categories.list.select_row(categories.row_of("linked"))
        settle()
        query, answer = requests.pop()
        assert query["supergroup_id"] == 22
        answer({"linked_chat_id": -3})
        assert results.row_of(-3)
        if channel:
            categories.list.select_row(categories.row_of("gifts"))
            settle()
            query, answer = requests.pop()
            assert query["owner_id"] == {"@type": "messageSenderChat", "chat_id": -2}
    profile.reset(0)
    answer({"gifts": [{"gift": {"gift": {"title": "Late"}}}]})
    assert not profile.get_visible() and not results.list.get_children()
    window.destroy()
    print("Profile lists passed")


@unittest.skipUnless(HAVE, "GTK is not here, or there is no display")
class ProfileListsTest(unittest.TestCase):
    def test_profile_lists(self):
        run()


if __name__ == "__main__":
    unittest.main()
