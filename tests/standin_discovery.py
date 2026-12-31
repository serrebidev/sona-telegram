"""The stand-in's channels to find, posts of public channels, tags of
Saved Messages, and what people wrote to a channel (standin_td.py)."""

import standin_world as world
from standin_world import ALICE, BOB, M, ME, NEWS, TALK, msg, user_id

INBOX = -1000000000400          # what people wrote to Sona News
BOOK = {"@type": "reactionTypeEmoji", "emoji": "\U0001F4D6"}
FEW = 2                         # so many found messages at a time


def direct(number):
    return {"@type": "messageTopicDirectMessages", "direct_messages_chat_topic_id": number}


class Discovery:
    def start_discovery(self):
        self.chats[INBOX] = world.a_chat(INBOX, "Sona News Messages", {
            "@type": "chatTypeSupergroup", "supergroup_id": 400, "is_channel": False})
        self.supergroups[400] = {
            "@type": "supergroup", "id": 400, "member_count": 0, "date": world.NOW - 90 * world.DAY, "status": world.OWNER,
            "is_direct_messages_group": True, "is_administered_direct_messages_group": True}
        self.supergroups[200]["has_direct_messages_group"] = True
        self.messages[INBOX] = [
            msg(M(700), INBOX, BOB, world.plain("When is the next issue?"), 90, topic_id=direct(BOB)),
            msg(M(701), INBOX, ALICE, world.plain("I liked the last one."), 60, topic_id=direct(ALICE)),
            msg(M(702), INBOX, ALICE, world.plain("More of that!"), 50, topic_id=direct(ALICE))]
        self.direct_read = {BOB: M(700), ALICE: 0}      # who wrote: how far you read it
        self.direct_seen = {BOB: 0, ALICE: 0}           # who wrote: how far they read yours
        self.direct_marked = {BOB}
        self.direct_told = False
        self.tag_label = ""

    # ----- what people wrote to a channel -----
    def direct_in(self, number):
        return [m for m in self.messages[INBOX] if m["topic_id"]["direct_messages_chat_topic_id"] == number]

    def direct_now(self, number):
        there = self.direct_in(number)
        return {"@type": "directMessagesChatTopic", "chat_id": INBOX, "id": number, "sender_id": user_id(number),
                "order": str(there[-1]["id"]), "is_marked_as_unread": number in self.direct_marked,
                "unread_count": len([m for m in there if m["id"] > self.direct_read[number] and not m["is_outgoing"]]),
                "last_read_inbox_message_id": self.direct_read[number],
                "last_read_outbox_message_id": self.direct_seen[number], "last_message": there[-1]}

    def do_loadDirectMessagesChatTopics(self, q):
        if self.direct_told:
            raise self.error(404, "Not Found")
        self.direct_told = True
        for number in (BOB, ALICE):
            self.send("updateDirectMessagesChatTopic", topic=self.direct_now(number))

    def do_getDirectMessagesChatTopic(self, q):
        return self.direct_now(q["topic_id"])

    def do_getDirectMessagesChatTopicHistory(self, q):
        return self.history(q, self.direct_in(q["topic_id"]))

    def do_setDirectMessagesChatTopicIsMarkedAsUnread(self, q):
        (self.direct_marked.add if q["is_marked_as_unread"] else self.direct_marked.discard)(q["topic_id"])
        self.after("updateDirectMessagesChatTopic", topic=self.direct_now(q["topic_id"]))

    # ----- channels and their posts -----
    def do_getChatSimilarChats(self, q):
        return self.some_chats([TALK])

    def found_posts(self, words, offset):
        there = [m for m in reversed(self.messages[NEWS]) if words in str(m["content"]).lower()]
        start = int(offset or 0)
        return there[start:start + FEW], str(start + FEW) if start + FEW < len(there) else ""

    def do_searchPublicPosts(self, q):
        if q["star_count"]:
            self.problem("a search is paid for")
        found, following = self.found_posts(q["query"].lower(), q["offset"])
        return {"@type": "foundPublicPosts", "messages": found, "next_offset": following,
                "are_limits_exceeded": q["query"] == "too often"}

    def do_searchPublicMessagesByTag(self, q):
        found, following = self.found_posts(q["tag"].lower(), q["offset"])
        return {"@type": "foundMessages", "total_count": -1, "messages": found, "next_offset": following}

    # ----- tags -----
    def do_getSavedMessagesTags(self, q):
        return {"@type": "savedMessagesTags", "tags": [
            {"@type": "savedMessagesTag", "tag": BOOK, "label": self.tag_label, "count": 2}]}

    def do_setSavedMessagesTagLabel(self, q):
        self.tag_label = q["label"]

    def do_searchSavedMessages(self, q):
        there = [m for m in reversed(self.messages[ME]) if q["query"].lower() in str(m["content"]).lower()
                 and m["id"] < (q["from_message_id"] or 1 << 62)]
        return {"@type": "foundChatMessages", "total_count": len(there), "messages": there[:FEW],
                "next_from_message_id": there[FEW - 1]["id"] if len(there) > FEW else 0}
