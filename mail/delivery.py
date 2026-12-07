"""Decides when queued mail goes out, and what counts as delivered.

The radio listeners only call heard() and routing(). All sending happens in
tick(), which the bridge calls about once a second, with one DM in flight at a
time.

Delivered means an ack from the recipient itself. The radio also reports success
when it merely hears a neighbour relay the message; that ack comes from our own
node and is ignored.
"""

import collections
import logging
import time

log = logging.getLogger("mesh_bridge.mail")

SETTLE_S = 5            # after hearing a node, let its own traffic finish
RECENT_S = 600          # heard this lately: send new mail without waiting
ACK_TIMEOUT_S = 120     # give up waiting; an ack that comes later still counts
BACKOFF_S = (60, 600)   # after the 1st and 2nd try; later ones need a sighting
REMEMBER_SENDS = 100


class Deliverer:
    def __init__(self, store, send, has_key, my_id, clock=time.time, mode="push",
                 push_max=3, ttl_s=7 * 86400, gap_s=3.0):
        self.store = store
        self.send = send            # (node, text) -> packet id, wanting an ack
        self.has_key = has_key
        self.my_id = my_id
        self.clock = clock
        self.mode, self.push_max, self.ttl_s, self.gap_s = mode, push_max, ttl_s, gap_s
        self.heard_at = {}
        self.sent = collections.OrderedDict()   # packet id -> job
        self.in_flight = None                   # (packet id, give-up time)
        self.ready_at = 0.0

    def heard(self, node):
        with self.store.lock:
            self.heard_at[node.lower()] = self.clock()

    def routing(self, request_id, from_id, error):
        """An ack or nak for packet request_id."""
        with self.store.lock:
            job = self.sent.get(request_id)
            if job is None:
                return
            ok = error in (None, "NONE")
            if ok and from_id.lower() != job["recipient"]:
                return      # relayed, not yet received: keep waiting
            if self.in_flight and self.in_flight[0] == request_id:
                self.in_flight = None
                self.ready_at = self.clock() + self.gap_s
            if not ok:
                log.info("Mail to %s not delivered: %s", job["recipient"], error)
                return
            del self.sent[request_id]
            if job["summary"]:
                self.store.set_stage(job["ids"], "announced")
                return
            row = self.store.get(job["ids"][0])
            if row and self.store.finish(row["id"], "delivered"):
                log.info("Mail #%d delivered to %s", row["id"], row["recipient"])
                self._tell_sender(row, "delivered")

    def tick(self):
        with self.store.lock:
            for row in self.store.expire():
                log.info("Mail #%d for %s expired", row["id"], row["recipient"])
                self._tell_sender(row, "expired undelivered")
            now = self.clock()
            if self.in_flight:
                if now < self.in_flight[1]:
                    return
                self.in_flight = None
            if now < self.ready_at:
                return
            job = self._next_job(now)
            if job:
                self._send(job)

    def _tell_sender(self, row, what):
        if row["kind"] != "mail" or row["sender"] == row["recipient"]:
            return
        self.store.add("notice", (self.my_id() or "").lower(), "", row["sender"],
                       row["sender_name"],
                       "Mail #%d to %s %s" % (row["id"], row["recipient_name"], what),
                       self.ttl_s)

    def _next_job(self, now):
        waiting = collections.OrderedDict()
        for row in self.store.queued():
            waiting.setdefault(row["recipient"], []).append(row)
        for recipient, rows in waiting.items():
            heard = self.heard_at.get(recipient)
            if heard is not None and now - heard < SETTLE_S:
                continue
            if not self.has_key(recipient):
                continue
            job = self._job_for(recipient, rows)
            if job and self._due(job["first"], heard, now):
                return job
        return None

    def _job_for(self, recipient, rows):
        """The one message to send this node next, or None."""
        mails = [r for r in rows if r["kind"] == "mail"]
        options = [self._single(r) for r in rows if r["kind"] == "notice"][:1]
        wanted = [r for r in mails if r["stage"] == "wanted"]
        if wanted:
            options.append(self._single(wanted[0]))
        elif not self.store.is_off(recipient):
            new = [r for r in mails if r["stage"] == "new"]
            if new and (self.mode == "notify" or len(mails) > self.push_max):
                count = len(mails)
                options.append({
                    "recipient": recipient, "summary": True, "first": new[0],
                    "ids": [r["id"] for r in new],
                    "text": "You have %d message%s, send /inbox"
                            % (count, "" if count == 1 else "s")})
            elif new:
                options.append(self._single(new[0]))
        return min(options, key=lambda j: j["first"]["id"]) if options else None

    @staticmethod
    def _single(row):
        text = row["text"]
        if row["kind"] == "mail":
            text = "From %s: %s" % (row["sender_name"], text)
        return {"recipient": row["recipient"], "summary": False, "first": row,
                "ids": [row["id"]], "text": text}

    @staticmethod
    def _due(row, heard, now):
        tries, last = row["attempts"], row["last_attempt"]
        if tries == 0:
            return heard is not None and (heard >= row["created"] or now - heard <= RECENT_S)
        if tries <= len(BACKOFF_S):
            return now - last >= BACKOFF_S[tries - 1]
        return heard is not None and heard > last and now - last >= BACKOFF_S[-1]

    def _send(self, job):
        row, recipient = job["first"], job["recipient"]
        self.store.attempted(job["ids"])
        if row["kind"] == "mail" and not job["summary"]:
            # Set now, so /reply works even if the ack is lost.
            self.store.set_last_from(recipient, row["sender"])
        try:
            packet_id = self.send(recipient, job["text"])
        except Exception:  # noqa: BLE001
            log.exception("Mail send to %s failed", recipient)
            self.ready_at = self.clock() + self.gap_s
            return
        log.info("Mail: sending #%s to %s", ",".join(map(str, job["ids"])), recipient)
        self.sent[packet_id] = job
        while len(self.sent) > REMEMBER_SENDS:
            self.sent.popitem(last=False)
        self.in_flight = (packet_id, self.clock() + ACK_TIMEOUT_S)
