"""Tests for the mail/ package (run: python -m unittest tests.test_mail -v)."""

import os
import sqlite3
import tempfile
import unittest

from mail import MailError
from mail import resolve
from mail.session import MailBox
from mail.store import Store
from trek.engine import pack


class Clock:
    def __init__(self):
        self.now = 1000000.0

    def __call__(self):
        return self.now


def entry(short=None, long=None, key="KEY"):
    user = {}
    if short:
        user["shortName"] = short
    if long:
        user["longName"] = long
    if key:
        user["publicKey"] = key
    return {"user": user}


ME, ALICE, BOB, BOB2, CAROL = "!000000ff", "!000000a1", "!000000b1", "!000000b2", "!000000c1"


def node_list():
    return {ME: entry("MTOY", "Mesh Toys"), ALICE: entry("EDMA", "Alice Base"),
            BOB: entry("BOB", "Bob Hill Top"), CAROL: entry("CAZ", "Carol")}


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "mail.db")
        self.clock = Clock()


class ResolveTests(unittest.TestCase):
    def test_short_id_and_long_name_ignoring_case(self):
        for args in ("bob hello there", "!000000B1 hello there", "bob HILL top hello there"):
            with self.subTest(args=args):
                self.assertEqual(resolve.split_target(node_list(), args), [(BOB, "hello there")])

    def test_ambiguous_short_name_gives_every_match(self):
        nodes = node_list()
        nodes[BOB2] = entry("Bob", "Other")
        self.assertEqual(sorted(n for n, _ in resolve.split_target(nodes, "BOB hi")), [BOB, BOB2])

    def test_one_nodes_name_opening_anothers_is_ambiguous(self):
        nodes = node_list()
        nodes[BOB2] = entry("XYZ", "BOB is")
        self.assertEqual(len(resolve.split_target(nodes, "bob is here")), 2)

    def test_unknown_or_no_message(self):
        self.assertEqual(resolve.split_target(node_list(), "zed hi"), [])
        self.assertEqual(resolve.split_target(node_list(), "BOB"), [])

    def test_message_keeps_its_own_spacing(self):
        self.assertEqual(resolve.split_target(node_list(), "caz  one\ntwo  three"),
                         [(CAROL, "one\ntwo  three")])

    def test_name_falls_back_to_id(self):
        self.assertEqual(resolve.name_of(node_list(), BOB), "BOB")
        self.assertEqual(resolve.name_of({BOB: {}}, BOB), BOB)
        self.assertEqual(resolve.name_of({}, BOB), BOB)


class StoreTests(TempCase):
    def open(self):
        s = Store(self.path, clock=self.clock)
        self.addCleanup(s.close)
        return s

    def add(self, s, text="hi", ttl=100):
        return s.add("mail", ALICE, "EDMA", BOB, "BOB", text, ttl)

    def test_survives_a_reopen(self):
        s = self.open()
        n = self.add(s)
        s.set_off(CAROL, True)
        s.set_last_from(BOB, ALICE)
        s.close()
        s = self.open()
        self.assertEqual([(r["id"], r["text"]) for r in s.queued(recipient=BOB)], [(n, "hi")])
        self.assertEqual((s.is_off(CAROL), s.is_off(BOB), s.last_from(BOB)), (True, False, ALICE))

    def test_finishing_clears_the_text_once(self):
        s = self.open()
        n = self.add(s)
        self.assertTrue(s.finish(n, "delivered"))
        self.assertFalse(s.finish(n, "cancelled"))
        self.assertEqual((s.get(n)["state"], s.get(n)["text"]), ("delivered", ""))
        self.assertEqual(s.queued(), [])

    def test_expiry_returns_each_message_once(self):
        s = self.open()
        n = self.add(s, ttl=100)
        self.clock.now += 99
        self.assertEqual(s.expire(), [])
        self.clock.now += 1
        self.assertEqual([r["id"] for r in s.expire()], [n])
        self.assertEqual(s.expire(), [])
        self.assertIsNone(s.get(n))

    def test_newer_schema_is_refused_and_left_alone(self):
        self.open().close()
        db = sqlite3.connect(self.path)
        db.execute("UPDATE meta SET version = 99")
        db.commit()
        db.close()
        with self.assertRaises(MailError):
            Store(self.path)

    def test_unreadable_database_is_refused(self):
        with open(self.path, "wb") as fh:
            fh.write(b"this is not a database" * 100)
        with self.assertRaises(MailError):
            Store(self.path)


class BoxCase(TempCase):
    """A MailBox on a fake radio: sends are recorded, the clock is moved by hand."""

    def setUp(self):
        super().setUp()
        self.nodes = node_list()
        self.sent = []          # (packet id, node, text)
        self.broken = False

    def send(self, node, text):
        if self.broken:
            raise OSError("unplugged")
        self.sent.append((len(self.sent) + 1, node, text))
        return len(self.sent)

    def box(self, **settings):
        box = MailBox(self.path, nodes=lambda: self.nodes,
                      has_key=lambda n: bool(self.nodes.get(n, {}).get("user", {}).get("publicKey")),
                      send=self.send, my_id=lambda: ME, pack=pack, clock=self.clock,
                      **{"send_interval_s": 0, **settings})
        self.addCleanup(box.close)
        return box

    def run_for(self, box, seconds):
        for _ in range(int(seconds)):
            self.clock.now += 1
            box.tick()

    def sighting(self, box, node, seconds=6):
        box.heard(node)
        self.run_for(box, seconds)

    def ack(self, box, frm=None, error="NONE", seconds=4):
        packet_id, node, _ = self.sent[-1]
        box.routing(packet_id, frm or node, error)
        self.run_for(box, seconds)

    def texts(self, node):
        return [t for _, n, t in self.sent if n == node]


class CommandTests(BoxCase):
    def test_queues_and_says_so(self):
        box = self.box()
        self.assertEqual(box.mail(ALICE, "bob see you at 8"), "Queued for BOB (#1)")
        self.assertEqual(self.sent, [])

    def test_no_key_is_queued_but_said(self):
        self.nodes[BOB] = entry("BOB", key=None)
        box = self.box()
        reply = box.mail(ALICE, "BOB hi")
        self.assertIn("Queued for BOB (#1)", reply)
        self.assertIn("no key", reply)
        self.sighting(box, BOB)
        self.assertEqual(self.sent, [])
        self.nodes[BOB] = entry("BOB")
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB), ["From EDMA: hi"])

    def test_unknown_ambiguous_self_and_usage(self):
        self.nodes[BOB2] = entry("BOB", "Second Bob")
        box = self.box()
        self.assertIn("No node called zed", box.mail(ALICE, "zed hi"))
        reply = "\n".join(box.mail(ALICE, "BOB hi"))
        for word in ("!id", BOB, BOB2, "Second Bob"):
            self.assertIn(word, reply)
        self.assertIn("can't mail myself", box.mail(ALICE, "MTOY hi"))
        for args in ("", "CAZ"):
            self.assertIn("Usage", box.mail(ALICE, args))
        self.assertEqual(box.store.queued(), [])

    def test_ambiguous_lists_at_most_three(self):
        for n in range(5):
            self.nodes["!0000d00%d" % n] = entry("DUP", "Duplicate %d" % n)
        parts = self.box().mail(ALICE, "dup hi")
        self.assertEqual("\n".join(parts).count("!0000d00"), 3)
        self.assertTrue(all(len(p.encode()) <= 200 for p in parts))

    def test_length_limit_counts_bytes_with_the_prefix(self):
        box = self.box()
        room = 200 - len("From EDMA: ")                      # 189
        fits = "\u00e9" * 94 + "a"                            # 189 bytes, 95 characters
        self.assertIn("Queued", box.mail(ALICE, "BOB " + fits))
        self.assertIn("Too long, max %d" % room, box.mail(ALICE, "BOB " + fits + "a"))
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB), ["From EDMA: " + fits])
        self.assertEqual(len(self.texts(BOB)[0].encode()), 200)

    def test_sender_without_a_name_is_shown_by_id(self):
        box = self.box()
        box.mail("!000000ee", "BOB hi")
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB), ["From !000000ee: hi"])

    def test_cap_per_recipient(self):
        box = self.box(max_per_node=2)
        box.mail(ALICE, "BOB one")
        box.mail(CAROL, "BOB two")
        self.assertIn("full", box.mail(ALICE, "BOB three"))
        self.assertIn("Queued", box.mail(ALICE, "CAZ one"))

    def test_rate_limit_per_sender(self):
        box = self.box(send_interval_s=30)
        box.mail(ALICE, "BOB one")
        self.assertEqual(box.mail(ALICE, "BOB two"), "Too soon, wait 30s")
        self.assertIn("Queued", box.mail(CAROL, "BOB two"))
        self.clock.now += 30
        self.assertIn("Queued", box.mail(ALICE, "BOB two"))

    def test_cancel_lists_and_cancels_only_your_own(self):
        box = self.box()
        self.assertIn("no mail", box.mail(ALICE, "cancel").lower())
        box.mail(ALICE, "BOB first message")
        box.mail(CAROL, "BOB not yours")
        listing = "\n".join(box.mail(ALICE, "cancel"))
        self.assertIn("#1 to BOB: first message", listing)
        self.assertNotIn("not yours", listing)
        self.assertIn("No waiting mail #2", box.mail(ALICE, "cancel 2"))
        self.assertEqual(box.mail(ALICE, "cancel #1"), "Cancelled #1 to BOB")
        self.assertIn("No waiting mail #1", box.mail(ALICE, "cancel 1"))
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB), ["From CAZ: not yours"])

    def test_off_refuses_new_and_holds_queued(self):
        box = self.box()
        box.mail(ALICE, "BOB early")
        self.assertIn("off", box.mail(BOB, "off"))
        self.assertIn("BOB has mail switched off", box.mail(ALICE, "BOB late"))
        self.sighting(box, BOB)
        self.assertEqual(self.sent, [])
        self.assertIn("on", box.mail(BOB, "ON"))
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB), ["From EDMA: early"])

    def test_reply_goes_to_the_last_sender(self):
        box = self.box()
        self.assertIn("Nobody", box.reply(BOB, "hello"))
        box.mail(ALICE, "BOB ping")
        self.sighting(box, BOB)
        self.assertIn("EDMA", box.reply(BOB, ""))
        self.assertIn("Queued for EDMA", box.reply(BOB, "pong"))
        self.assertEqual([r["text"] for r in box.store.queued(recipient=ALICE)], ["pong"])
        del self.nodes[ALICE]
        self.assertIn("no longer in my list", box.reply(BOB, "again"))

    def test_bad_settings_are_refused(self):
        for bad in ({"mode": "shout"}, {"push_max": 0}, {"expiry_days": 0},
                    {"max_per_node": 0}, {"send_interval_s": -1}):
            with self.subTest(bad=bad), self.assertRaises(MailError):
                self.box(**bad)


class DeliveryTests(BoxCase):
    def queued(self, box, kind="mail"):
        return [r["text"] for r in box.store.queued(kind=kind)]

    def test_nothing_until_heard_then_delivered_and_sender_told(self):
        box = self.box()
        box.mail(ALICE, "BOB hi")
        self.run_for(box, 3600)
        self.assertEqual(self.sent, [])
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB), ["From EDMA: hi"])
        self.ack(box)
        self.assertEqual(self.queued(box), [])
        self.sighting(box, ALICE)
        self.assertEqual(self.texts(ALICE), ["Mail #1 to BOB delivered"])
        self.ack(box)
        self.assertEqual(box.store.queued(), [])             # no notice about the notice

    def test_our_own_nodes_ack_is_not_delivery(self):
        box = self.box()
        box.mail(ALICE, "BOB hi")
        self.sighting(box, BOB)
        self.ack(box, frm=ME)
        self.assertEqual(self.queued(box), ["hi"])
        self.ack(box)                                        # then the real one
        self.assertEqual(self.queued(box), [])

    def test_retries_at_one_then_ten_minutes_then_on_sighting(self):
        box = self.box()
        box.mail(ALICE, "BOB hi")
        self.sighting(box, BOB, seconds=5)
        self.assertEqual(len(self.sent), 1)
        self.ack(box, frm=ME, error="MAX_RETRANSMIT", seconds=0)
        self.run_for(box, 59)
        self.assertEqual(len(self.sent), 1)
        self.run_for(box, 1)
        self.assertEqual(len(self.sent), 2)
        self.run_for(box, 599)                               # no answer at all this time
        self.assertEqual(len(self.sent), 2)
        self.run_for(box, 1)
        self.assertEqual(len(self.sent), 3)
        self.run_for(box, 7200)
        self.assertEqual(len(self.sent), 3)
        self.sighting(box, BOB)
        self.assertEqual(len(self.sent), 4)
        self.sighting(box, BOB, seconds=60)                  # throttled
        self.assertEqual(len(self.sent), 4)

    def test_late_ack_counts_and_stops_retries(self):
        box = self.box()
        box.mail(ALICE, "BOB hi")
        self.sighting(box, BOB, seconds=5)
        self.run_for(box, 130)                               # timed out, resent
        self.assertEqual(len(self.sent), 2)
        box.routing(1, BOB, "NONE")
        self.assertEqual(self.queued(box), [])
        box.routing(2, BOB, "NONE")
        self.assertEqual(len(self.queued(box, "notice")), 1)

    def test_one_message_in_flight(self):
        box = self.box()
        box.mail(ALICE, "BOB one")
        box.mail(ALICE, "CAZ two")
        box.heard(BOB)
        self.sighting(box, CAROL, seconds=30)
        self.assertEqual(len(self.sent), 1)
        self.ack(box)
        self.assertEqual([n for _, n, _ in self.sent], [BOB, CAROL])

    def test_send_failure_keeps_the_mail(self):
        box = self.box()
        box.mail(ALICE, "BOB hi")
        self.broken = True
        self.sighting(box, BOB)
        self.assertEqual(self.queued(box), ["hi"])
        self.broken = False
        self.run_for(box, 60)
        self.assertEqual(self.texts(BOB), ["From EDMA: hi"])

    def test_push_sends_each_in_order(self):
        box = self.box()
        for n in ("one", "two", "three"):
            box.mail(ALICE, "BOB " + n)
        self.sighting(box, BOB)
        self.ack(box)
        self.ack(box)
        self.ack(box)
        self.assertEqual(self.texts(BOB),
                         ["From EDMA: one", "From EDMA: two", "From EDMA: three"])

    def test_over_push_max_sends_one_line_then_inbox_delivers(self):
        box = self.box(push_max=2)
        for n in ("one", "two", "three"):
            box.mail(ALICE, "BOB " + n)
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB), ["You have 3 messages, send /inbox"])
        self.ack(box)
        self.sighting(box, BOB, seconds=700)
        self.assertEqual(len(self.texts(BOB)), 1)
        self.assertIsNone(box.inbox(BOB))
        self.sighting(box, BOB)
        for _ in range(3):
            self.ack(box)
        self.assertEqual(self.texts(BOB)[1:4],
                         ["From EDMA: one", "From EDMA: two", "From EDMA: three"])

    def test_notify_announces_once_per_batch(self):
        box = self.box(mode="notify")
        box.mail(ALICE, "BOB one")
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB), ["You have 1 message, send /inbox"])
        self.ack(box)
        self.sighting(box, BOB, seconds=700)
        self.assertEqual(len(self.texts(BOB)), 1)
        box.mail(ALICE, "BOB two")
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB)[-1], "You have 2 messages, send /inbox")
        self.assertEqual(self.queued(box), ["one", "two"])   # announced is not delivered

    def test_inbox_works_while_off_and_says_when_empty(self):
        box = self.box(mode="notify")
        self.assertEqual(box.inbox(BOB), "No mail waiting")
        box.mail(ALICE, "BOB one")
        box.mail(BOB, "off")
        self.assertIsNone(box.inbox(BOB))
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB), ["From EDMA: one"])

    def test_expiry_tells_the_sender(self):
        box = self.box(expiry_days=1)
        box.mail(ALICE, "BOB hi")
        self.clock.now += 86400
        self.run_for(box, 1)
        self.sighting(box, ALICE)
        self.assertEqual(self.texts(ALICE), ["Mail #1 to BOB expired undelivered"])
        self.assertEqual(self.queued(box), [])

    def test_queue_survives_a_restart(self):
        box = self.box()
        box.mail(ALICE, "BOB hi")
        box.close()
        box = self.box()
        self.sighting(box, BOB)
        self.assertEqual(self.texts(BOB), ["From EDMA: hi"])


if __name__ == "__main__":
    unittest.main()
