"""Tests for the mail/ package (run: python -m unittest tests.test_mail -v)."""

import os
import sqlite3
import tempfile
import unittest

from mail import MailError
from mail import resolve
from mail.store import Store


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


if __name__ == "__main__":
    unittest.main()
