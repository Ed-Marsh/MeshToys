"""Tests for greeter.py and the --greet hook (run: python -m unittest tests.test_greeter -v)."""

import json
import os
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

import trek
from greeter import Greeter, render
from tests.test_stats import Clock
from tests.test_zork import import_bridge

KEY = "c29tZWtleQ=="


def entry(key=KEY, hops=0, mqtt=False, short="NEW"):
    e = {"user": {"shortName": short}, "hopsAway": hops}
    if key:
        e["user"]["publicKey"] = key
    if mqtt:
        e["viaMqtt"] = True
    return e


class GreeterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "greeted.json")
        self.clock = Clock()
        self.g = Greeter(self.path, max_hops=3, gap_s=30, clock=self.clock)

    def check(self, node="!new", e=None, admins=()):
        return self.g.check(node, entry() if e is None else e, "!me", set(admins))

    def test_new_node_with_key_is_greeted(self):
        self.assertEqual(self.check(), (True, "ok"))

    def test_waits_for_public_key(self):
        self.assertEqual(self.check(e=entry(key=None)), (False, "no public key yet"))

    def test_once_only_and_persisted(self):
        self.g.mark("!new")
        self.assertEqual(self.check(), (False, "already greeted"))
        again = Greeter(self.path, clock=self.clock)
        self.assertFalse(again.first_run)
        self.assertEqual(again.check("!NEW", entry(), "!me", set()), (False, "already greeted"))

    def test_skips_self_admin_mqtt_and_far_nodes(self):
        self.assertEqual(self.check("!me"), (False, "self"))
        self.assertEqual(self.check(admins={"!new"}), (False, "admin"))
        self.assertEqual(self.check(e=entry(mqtt=True)), (False, "via MQTT"))
        self.assertEqual(self.check(e=entry(hops=4)), (False, "too far (4 hops)"))
        self.assertTrue(self.check(e=entry(hops=3))[0])

    def test_unknown_hops_is_allowed(self):
        e = entry()
        del e["hopsAway"]
        self.assertTrue(self.check(e=e)[0])

    def test_rate_limit(self):
        self.g.mark("!one")
        self.assertEqual(self.check("!two"), (False, "rate limit"))
        self.clock.t += 31
        self.assertTrue(self.check("!two")[0])

    def test_first_run_seeds_known_nodes_once(self):
        self.assertTrue(self.g.first_run)
        self.assertEqual(self.g.seed(["!Old1", "!old2"]), 2)
        self.assertEqual(self.check("!old1"), (False, "already greeted"))
        self.assertEqual(self.g.seed(["!late"]), 0)        # not first run any more
        self.assertTrue(self.check("!late")[0])

    def test_corrupt_file_is_kept_and_reseeded(self):
        with open(self.path, "w") as fh:
            fh.write("{not json")
        g = Greeter(self.path, clock=self.clock)
        self.assertTrue(g.first_run)
        self.assertTrue(os.path.exists(self.path + ".bad"))


class RenderTests(unittest.TestCase):
    def render(self, template, user, my_long="Mesh Base", limit=200):
        return render(template, {"user": user}, "!me", "MTOY", my_long, limit)

    def test_long_and_short_placeholders(self):
        self.assertEqual(
            self.render("{longname}|{name}|{myname}|{short}|{id}",
                        {"longName": "Dave T-Beam", "shortName": "DAVE"}),
            "Dave T-Beam|DAVE|Mesh Base|MTOY|!me")

    def test_missing_names_fall_back(self):
        self.assertEqual(self.render("{longname}", {"shortName": "DAVE"}), "DAVE")
        self.assertEqual(self.render("{longname} {name}", {}), "there there")
        self.assertEqual(self.render("{myname}", {}, my_long=None), "MTOY")

    def test_over_limit_uses_short_names_counting_bytes(self):
        user = {"longName": "é" * 10, "shortName": "DAVE"}    # 20 bytes, 10 chars
        template = "{longname} {myname} /help"                # 36 bytes filled
        self.assertEqual(self.render(template, user, limit=36), "é" * 10 + " Mesh Base /help")
        self.assertEqual(self.render(template, user, limit=35), "DAVE MTOY /help")

    def test_placeholder_inside_a_name_is_not_expanded(self):
        self.assertEqual(self.render("{longname}", {"longName": "{myname}"}), "{myname}")


class BridgeGreetTests(unittest.TestCase):
    def setUp(self):
        self.mb = import_bridge()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patch = mock.patch.object(self.mb, "TREK", trek.TrekGames(
            os.path.join(self.tmp.name, "trek.json")))
        patch.start()
        self.addCleanup(patch.stop)
        self.cfg = types.SimpleNamespace(
            allow=None, admin=["!boss"], dm_only=False, reply_gap=0, session_idle_min=30,
            zork_max_chunks=None, zork_save_dir=os.path.join(self.tmp.name, "z"),
            adventure_save_dir=os.path.join(self.tmp.name, "a"),
            wumpus_save_dir=os.path.join(self.tmp.name, "w"),
            stats_file=os.path.join(self.tmp.name, "stats.json"),
            greet="Welcome {name}! I'm {short}. DM me /help",
            greet_file=os.path.join(self.tmp.name, "greeted.json"),
            greet_max_hops=3, greet_gap=0,
            lat=0, lon=0, near_km=2, announce=None, announce_channel=0)
        self.bridge = self.mb.Bridge(self.cfg)
        self.bridge.my_id, self.bridge.my_short = "!me", "MTOY"
        self.bridge.greeter.first_run = False
        self.bridge.iface = types.SimpleNamespace(nodes={})
        self.sent = []
        self.bridge.send = lambda dest, text: self.sent.append((dest, text))
        self.bridge.node_name = lambda node: "X"
        threading.Thread(target=self.bridge.worker, daemon=True).start()

    def announce(self, node, e):
        self.bridge.iface.nodes[node] = e
        self.bridge.on_user({"fromId": node}, None)
        deadline = time.time() + 2
        while not self.sent and time.time() < deadline:
            time.sleep(0.01)
        time.sleep(0.05)

    def test_greets_new_node_by_dm_once(self):
        self.announce("!new", entry())
        self.assertEqual(self.sent, [("!new", "Welcome NEW! I'm MTOY. DM me /help")])
        self.bridge.on_user({"fromId": "!new"}, None)
        time.sleep(0.1)
        self.assertEqual(len(self.sent), 1)

    def test_no_key_means_no_greeting_until_key_arrives(self):
        self.announce("!new", entry(key=None))
        self.assertEqual(self.sent, [])
        self.announce("!new", entry())
        self.assertEqual(len(self.sent), 1)

    def test_greeting_is_not_counted_as_a_visitor(self):
        self.announce("!new", entry())
        self.assertNotIn("!new", self.bridge.stats.data["nodes"])

    def test_off_by_default(self):
        cfg = types.SimpleNamespace(**{**vars(self.cfg), "greet": None})
        b = self.mb.Bridge(cfg)
        self.assertIsNone(b.greeter)


if __name__ == "__main__":
    unittest.main()
