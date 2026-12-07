"""Greets new nodes once, by direct message, for the --greet option.

The decision logic lives here so it can be tested without a radio. A node is
greeted only when all of these hold:

* it has never been greeted (the list is kept in a small JSON file)
* it is not this node, an admin, or reached via MQTT
* it is within --greet-max-hops (when the hop count is known)
* the local node database holds its public key, so the direct message can be
  encrypted and the reply read. Without the key the greeting is put off and
  tried again the next time that node announces itself.
* the previous greeting went out at least --greet-gap seconds ago

On the very first run the nodes already in the database are recorded as greeted,
so installing this does not message everyone the node has ever heard.

What it cannot check is whether the new node holds *our* public key.
"""

import json
import logging
import os
import re
import time

log = logging.getLogger("mesh_bridge.greeter")

DEFAULT_MAX_HOPS = 3
DEFAULT_GAP_S = 30.0
PLACEHOLDER_RE = re.compile(r"\{(name|longname|short|myname|id)\}")


def render(template, entry, my_id, my_short, my_long, limit):
    """Fill in the greeting for the node described by entry. If the result is over
    limit bytes, {longname} and {myname} use the short names instead."""
    user = (entry or {}).get("user") or {}
    short = my_short or my_id
    values = {"id": my_id, "short": short, "myname": my_long or short,
              "name": user.get("shortName") or "there"}
    values["longname"] = user.get("longName") or values["name"]

    def fill():
        # One pass, so a placeholder inside a node's own name is left as it is.
        return PLACEHOLDER_RE.sub(lambda m: values[m.group(1)], template)

    text = fill()
    if len(text.encode("utf-8")) > limit:
        values.update(longname=values["name"], myname=short)
        text = fill()
    return text


class Greeter:
    def __init__(self, path, max_hops=DEFAULT_MAX_HOPS, gap_s=DEFAULT_GAP_S,
                 clock=time.time):
        self.path = path
        self.max_hops = max_hops
        self.gap_s = gap_s
        self.clock = clock
        self.last_sent = None
        self.greeted = {}
        self.first_run = not os.path.exists(path)
        if not self.first_run:
            self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
            self.greeted = dict(data["greeted"])
        except (OSError, ValueError, KeyError, TypeError) as e:
            bad = self.path + ".bad"
            log.warning("Greeted list unreadable (%s); keeping it as %s", e, bad)
            try:
                os.replace(self.path, bad)
            except OSError:
                pass
            # Unknown history: do not greet everyone again; reseed instead.
            self.first_run = True
            self.greeted = {}

    def _save(self):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"v": 1, "greeted": self.greeted}, fh)
            os.replace(tmp, self.path)
        except OSError:
            log.exception("Could not write greeted list")

    def seed(self, node_ids):
        """First run only: treat every node already known as greeted."""
        if not self.first_run:
            return 0
        now = self.clock()
        for n in node_ids:
            self.greeted[n.lower()] = now
        self.first_run = False
        self._save()
        return len(self.greeted)

    @staticmethod
    def public_key(entry):
        user = (entry or {}).get("user") or {}
        return user.get("publicKey") or None

    def check(self, node_id, entry, my_id, admins):
        """Return (ok, reason). ok means send the greeting now."""
        nid = node_id.lower()
        if nid == (my_id or "").lower():
            return False, "self"
        if nid in self.greeted:
            return False, "already greeted"
        if nid in admins:
            return False, "admin"
        entry = entry or {}
        if entry.get("viaMqtt"):
            return False, "via MQTT"
        hops = entry.get("hopsAway")
        if hops is not None and hops > self.max_hops:
            return False, "too far (%s hops)" % hops
        if not self.public_key(entry):
            return False, "no public key yet"
        if self.last_sent is not None and self.clock() - self.last_sent < self.gap_s:
            return False, "rate limit"
        return True, "ok"

    def mark(self, node_id):
        self.greeted[node_id.lower()] = self.clock()
        self.last_sent = self.clock()
        self._save()
