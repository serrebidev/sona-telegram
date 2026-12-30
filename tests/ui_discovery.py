#!/usr/bin/env python3
"""Similar channels, posts of public channels, tags of Saved Messages, and
what people wrote to a channel of yours. One of the window tests:
ui_test.py runs them all.

    python3 tests/ui_discovery.py tests/standin_td.py [COMMAND]
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import driver  # noqa: E402
from standin_discovery import INBOX, direct  # noqa: E402
from standin_world import ALICE, BOB, M, NEWS, TALK, msg, plain, user_id  # noqa: E402


def inbox(r):
    r.open_chat("Sona News, ")
    r.options("Direct messages")
    r.expect("TITLE Direct messages in Sona News Messages", "a channel's inbox opens as who wrote")
    r.expect("FOCUS list item|Alice Example, 2 unread. More of that!", "the newest first")
    r.key("Down")
    r.expect("FOCUS list item|Bob Example, marked as unread. When is the next issue?", "then the others")
    r.key("Return")
    r.expect("FOCUS list|Bob Example", "Enter: what Bob wrote")
    r.expect("FOCUS list item|Bob Example: When is the next issue?", "only that")
    r.requested("getDirectMessagesChatTopicHistory", lambda q: (q["chat_id"], q["topic_id"]) == (INBOX, BOB), "asked for")
    r.requested("setDirectMessagesChatTopicIsMarkedAsUnread", lambda q: (q["topic_id"], q["is_marked_as_unread"]) == (
        BOB, False), "and not marked any more")
    r.key("alt+t")
    r.expect("SAY Bob Example, in Sona News Messages", "Alt+T says where you are")
    r.type("In May")
    r.key("Return")
    r.requested("sendMessage", lambda q: q["chat_id"] == INBOX and q["topic_id"] == direct(BOB), "the answer goes to Bob")
    r.key("alt+d")
    r.press_to("Down", "list item|You: In May", what="back at your answer")
    if "Not seen" not in r.last_focus():
        driver.fail("your answer does not say Not seen: " + r.last_focus())
    print("ok: your answer says Not seen")
    r.inject({"@type": "updateDirectMessagesChatTopic", "topic": {
        "@type": "directMessagesChatTopic", "chat_id": INBOX, "id": BOB,
        "sender_id": user_id(BOB), "order": str(M(700)), "unread_count": 0,
        "is_marked_as_unread": False, "last_read_inbox_message_id": M(700),
        "last_read_outbox_message_id": M(950),
        "last_message": msg(M(700), INBOX, BOB, plain("When is the next issue?"), 90, topic_id=direct(BOB))}})
    r.wait_for(lambda: r.key("Up", "Down") or ("In May" in r.last_focus() and "Seen" in r.last_focus()),
               "Bob has seen your answer: its row says Seen")
    r.new(INBOX, 950, "And the one after?", BOB, topic_id=direct(BOB))
    r.expect("SAY Bob Example: And the one after?", "what he says to it is read out")
    r.key("Escape")
    r.expect("TITLE Direct messages in Sona News Messages", "Escape: who wrote")
    r.expect("FOCUS list item|Bob Example", "at the one you were in")


def similar(r):
    r.open_chat("Sona News, ")
    r.options("Similar channels")
    r.expect("TITLE Channels similar to Sona News", "similar ones")
    r.expect("FOCUS list item|Sona News Chat", "by their names")
    r.key("Return")
    r.requested("openChatSimilarChat", lambda q: (q["chat_id"], q["opened_chat_id"]) == (NEWS, TALK), "Telegram hears it")
    r.expect("FOCUS list|Sona News Chat", "Enter opens it")


def posts(r):
    def search(words):
        r.key("alt+1")
        r.choose("Search public posts...", key="F10")
        r.expect("FOCUS text|Words, hashtag or cashtag", "what to look for")
        r.type(words)
        r.key("Return")
    search("sona")
    q = r.requested("searchPublicPosts", lambda q: q["query"] == "sona", "the posts of all public channels")
    if q["star_count"] != 0:
        driver.fail("it costs something: %s" % q)
    r.expect("TITLE Public posts matching sona", "a page of them")
    r.expect("FOCUS list item|Sona News. ", "each with its channel first")
    r.requested("searchPublicPosts", lambda q: q["offset"] == "2", "more come by themselves")
    r.key("Return")
    r.expect("FOCUS list|Sona News", "Enter: at the post, in its channel")
    search("nothing like this")
    r.expect("SAY No matches.", "none: said")
    r.key("Escape")
    search("too often")
    r.expect("SAY Your free searches for today are used up. No Stars were spent.", "no more today: said")
    r.key("Escape")
    search("#sona")
    r.requested("searchPublicMessagesByTag", lambda q: q["tag"] == "#sona", "a hashtag")
    r.key("Escape")


def tags(r):
    r.key("ctrl+0")
    r.expect("FOCUS text|Message", "Saved Messages")
    r.type("Buy bread")
    r.key("Return")
    r.expect("SAY Sent.", "something in it")
    r.options("Saved Messages tags")
    r.expect("SAY Filtering Saved Messages by tag requires Telegram Premium.", "without Premium: said")
    r.premium()
    r.options("Saved Messages tags")
    r.expect("TITLE Saved Messages tags", "your tags")
    r.expect("FOCUS list item|open book, 2", "the reaction's name, and how many")
    r.choose("Edit label...")
    r.expect("FOCUS text|Label", "a name for it")
    r.type("Much too long a name")
    r.key("Return")
    r.expect("SAY Use at most 12 characters.", "too long: said")
    r.press_to("Tab", "text|Label", 4)
    r.key("ctrl+a")
    r.type("Reading")
    r.key("Return")
    r.requested("setSavedMessagesTagLabel", lambda q: q["label"] == "Reading", "saved")
    r.expect("FOCUS list item|Reading, 2", "the list says it")
    r.key("Return")
    r.expect("TITLE Saved Messages tagged Reading", "Enter: what has the tag")
    r.requested("searchSavedMessages", lambda q: q["tag"]["emoji"] == "\U0001F4D6", "asked for")
    r.expect("FOCUS list item|You: Buy bread.", "a list of them")
    r.key("Escape")
    r.expect("FOCUS list item|Reading, 2", "Escape: the tags")
    r.key("Escape")
    r.premium(False)


def run(r):
    r.open()
    driver.through(r, inbox, similar, posts, tags)


if __name__ == "__main__":
    driver.main(run, __doc__)
