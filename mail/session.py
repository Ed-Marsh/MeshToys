"""The /mail, /reply and /inbox commands.

Replies are a string, a list of messages, or None. The sender is always the node
id from the packet header, never anything typed.
"""

import time

from mail import MailError, resolve
from mail.delivery import Deliverer
from mail.store import Store

DEFAULT_MODE = "push"
MODES = ("push", "notify")
DEFAULT_PUSH_MAX = 3
DEFAULT_EXPIRY_DAYS = 7.0
DEFAULT_MAX_PER_NODE = 5
DEFAULT_SEND_INTERVAL_S = 30.0
SNIPPET_CHARS = 20
MAX_CANDIDATES = 3

USAGE = "Usage: /mail name message"
MENU = ("/mail name message\n/reply message\n/inbox  read your mail\n"
        "/mail cancel\n/mail off  or  on")


class MailBox:
    def __init__(self, path, nodes, has_key, send, my_id, pack, clock=time.time,
                 mode=DEFAULT_MODE, push_max=DEFAULT_PUSH_MAX,
                 expiry_days=DEFAULT_EXPIRY_DAYS, max_per_node=DEFAULT_MAX_PER_NODE,
                 send_interval_s=DEFAULT_SEND_INTERVAL_S, gap_s=3.0, limit=200):
        for ok, what in ((mode in MODES, "mail-delivery must be push or notify"),
                         (push_max >= 1, "mail-push-max must be at least 1"),
                         (expiry_days > 0, "mail-expiry-days must be more than 0"),
                         (max_per_node >= 1, "mail-max-per-node must be at least 1"),
                         (send_interval_s >= 0, "mail-send-interval cannot be negative")):
            if not ok:
                raise MailError(what)
        self.nodes, self.has_key, self.my_id = nodes, has_key, my_id
        self.pack, self.clock, self.limit = pack, clock, limit
        self.max_per_node, self.send_interval_s = max_per_node, send_interval_s
        self.ttl_s = expiry_days * 86400
        self.last_queued = {}       # sender -> when, for the rate limit
        self.store = Store(path, clock=clock)
        self.delivery = Deliverer(self.store, send, has_key, my_id, clock=clock, mode=mode,
                                  push_max=push_max, ttl_s=self.ttl_s, gap_s=gap_s)
        self.heard = self.delivery.heard
        self.routing = self.delivery.routing
        self.tick = self.delivery.tick

    def close(self):
        self.store.close()

    # --- commands -------------------------------------------------------------
    def mail(self, sender, args):
        sender, args = sender.lower(), args.strip()
        words = args.split()
        if not words:
            return MENU
        first = words[0].lower()
        if len(words) == 1 and first in ("on", "off"):
            return self._switch(sender, first == "off")
        if first == "cancel" and (len(words) == 1 or
                                  (len(words) == 2 and words[1].lstrip("#").isdecimal())):
            return self._cancel(sender, int(words[1].lstrip("#")) if words[1:] else None)
        nodes = self.nodes()
        matches = resolve.split_target(nodes, args)
        if not matches:
            if len(words) == 1:
                return USAGE
            return "No node called %s in my list. Try its !id" % words[0][:40]
        if len(matches) > 1:
            return self._which(nodes, [node for node, _ in matches])
        recipient, text = matches[0]
        with self.store.lock:
            return self._queue(sender, recipient, text)

    def reply(self, sender, args):
        sender, text = sender.lower(), args.strip()
        with self.store.lock:
            to = self.store.last_from(sender)
            if not to:
                return "Nobody has mailed you yet. Use /mail name message"
            nodes = self.nodes()
            if to not in nodes:
                return "%s is no longer in my list" % to
            if not text:
                return "Usage: /reply message (goes to %s)" % resolve.name_of(nodes, to)
            return self._queue(sender, to, text)

    def inbox(self, sender):
        sender = sender.lower()
        with self.store.lock:
            waiting = self.store.queued(recipient=sender, kind="mail")
            if not waiting:
                return "No mail waiting"
            if not self.has_key(sender):
                return "I don't have your key yet, so I can't send your mail"
            # Delivery does the rest; saying so here would only use airtime.
            self.store.set_stage([row["id"] for row in waiting], "wanted")
        return None

    # --- helpers --------------------------------------------------------------
    def _switch(self, sender, off):
        self.store.set_off(sender, off)
        if off:
            return "Mail is off: nobody can mail you. /mail on to undo"
        return "Mail is on"

    def _which(self, nodes, ids):
        lines = ["Several nodes match, use the !id:"]
        for node in ids[:MAX_CANDIDATES]:
            user = (nodes.get(node) or {}).get("user") or {}
            lines.append("%s %s" % (node, user.get("longName") or user.get("shortName") or ""))
        return self.pack(lines)

    def _queue(self, sender, recipient, text):
        if recipient == (self.my_id() or "").lower():
            return "That's me, I can't mail myself"
        nodes = self.nodes()
        to_name = resolve.name_of(nodes, recipient)
        if self.store.is_off(recipient):
            return "%s has mail switched off, not queued" % to_name
        from_name = resolve.name_of(nodes, sender)
        room = self.limit - len(("From %s: " % from_name).encode("utf-8"))
        size = len(text.encode("utf-8"))
        if size > room:
            return "Too long, max %d bytes (yours is %d)" % (room, size)
        last = self.last_queued.get(sender)
        if last is not None and self.clock() - last < self.send_interval_s:
            return "Too soon, wait %ds" % max(1, round(self.send_interval_s - (self.clock() - last)))
        if len(self.store.queued(recipient=recipient, kind="mail")) >= self.max_per_node:
            return "%s's mailbox is full (%d waiting), try later" % (to_name, self.max_per_node)
        mail_id = self.store.add("mail", sender, from_name, recipient, to_name, text, self.ttl_s)
        self.last_queued[sender] = self.clock()
        reply = "Queued for %s (#%d)" % (to_name, mail_id)
        if not self.has_key(recipient):
            reply += ". I have no key for them yet, so it waits until I do"
        return reply

    def _cancel(self, sender, mail_id):
        with self.store.lock:
            if mail_id is None:
                waiting = self.store.queued(sender=sender, kind="mail")
                if not waiting:
                    return "You have no mail waiting to be sent"
                lines = []
                for row in waiting:
                    text = " ".join(row["text"].split())
                    if len(text) > SNIPPET_CHARS:
                        text = text[:SNIPPET_CHARS] + "..."
                    lines.append("#%d to %s: %s" % (row["id"], row["recipient_name"], text))
                return self.pack(lines + ["/mail cancel number"])
            # SQLite cannot hold huge numbers, and no such mail exists anyway.
            row = self.store.get(mail_id) if mail_id < 2 ** 62 else None
            if not (row and row["kind"] == "mail" and row["sender"] == sender
                    and self.store.finish(mail_id, "cancelled")):
                return "No waiting mail #%d of yours" % mail_id
            return "Cancelled #%d to %s" % (mail_id, row["recipient_name"])
