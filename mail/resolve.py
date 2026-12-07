"""Finds the node a /mail is addressed to, in the radio's node list.

A node may be given by short name, long name or !id, ignoring case. Names can
contain spaces, so every way of splitting "name message" is tried.
"""

import re


def _names(node_id, entry):
    user = (entry or {}).get("user") or {}
    names = (node_id, user.get("shortName"), user.get("longName"))
    return {n.casefold() for n in names if n}


def split_target(nodes, args):
    """Return [(node_id, message)] for every node that args could be addressed to.
    More than one entry means the sender has to be asked which they meant."""
    known = [(node_id, _names(node_id, entry)) for node_id, entry in list(nodes.items())]
    found = {}
    for gap in re.finditer(r"\s+", args):
        name, message = args[:gap.start()].casefold(), args[gap.end():].strip()
        if not message:
            continue
        for node_id, names in known:
            if name in names:
                found[node_id.lower()] = message    # a node's longer name wins
    return list(found.items())


def name_of(nodes, node_id):
    """The node's short name, or its !id when it has none."""
    user = (nodes.get(node_id) or {}).get("user") or {}
    return user.get("shortName") or node_id
