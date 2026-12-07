"""Settings file support for mesh_bridge.py.

Every command-line option can also be set in a TOML file. Order of precedence,
lowest first: built-in defaults, the file, the command line. So an existing
start-up line keeps working, and a flag still overrides the file for a quick test.

Keys are the option names without the leading dashes, using either "-" or "_"
(``greet_max_hops`` or ``greet-max-hops``). The table is flat. An unknown key,
or a value of the wrong type, stops the bridge with a message naming the key.
Secrets such as SUDO_PASSWORD stay in .env, not here.

Reading TOML needs Python 3.11+ (tomllib), or ``pip install tomli`` on older Pythons.
"""

import argparse
import os
import sys

try:
    import tomllib
except ImportError:  # Python < 3.11
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

DEFAULT_NAME = "meshtoys.toml"
_SKIP = {"help", "config"}


def find_config(argv, here):
    """Return (path, explicit). The --config value if given, else meshtoys.toml next
    to the script if it exists, else (None, False)."""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--config", default=None)
    known, _ = pre.parse_known_args(argv)
    if known.config:
        return known.config, True
    default = os.path.join(here, DEFAULT_NAME)
    return (default, False) if os.path.exists(default) else (None, False)


def _actions(ap):
    """Map every accepted setting name (each long option, "-" as "_") to its action."""
    names = {}
    for a in ap._actions:
        if a.dest in _SKIP:
            continue
        for opt in a.option_strings:
            if opt.startswith("--"):
                names[opt[2:].replace("-", "_")] = a
    return names


def _convert(ap, action, key, value):
    """Check one value against its option and return it in the right type."""
    def bad(what):
        ap.error("config file: %s must be %s, got %r" % (key, what, value))

    if isinstance(action, argparse.BooleanOptionalAction) or action.nargs == 0:
        if not isinstance(value, bool):
            bad("true or false")
        return value
    if action.nargs in ("*", "+"):
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            bad("a list of strings")
        return value
    if action.type in (int, float):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            bad("a number")
        if action.type is int and value != int(value):
            bad("a whole number")
        return action.type(value)
    if not isinstance(value, str):
        bad("text")
    if action.choices and value not in action.choices:
        bad("one of " + ", ".join(action.choices))
    return value


def load(ap, path):
    """Read the TOML file at path and return {dest: value} for ap.set_defaults()."""
    if tomllib is None:
        ap.error("reading %s needs Python 3.11+, or: pip install tomli" % path)
    try:
        with open(path, "rb") as fh:
            raw = tomllib.load(fh)
    except OSError as e:
        ap.error("cannot read config file %s: %s" % (path, e))
    except tomllib.TOMLDecodeError as e:
        ap.error("config file %s is not valid TOML: %s" % (path, e))
    actions = _actions(ap)
    out = {}
    for key, value in raw.items():
        action = actions.get(key.replace("-", "_"))
        if action is None:
            ap.error("config file %s: unknown setting %r" % (path, key))
        if action.dest in out:
            ap.error("config file %s: %r is set twice" % (path, key))
        out[action.dest] = _convert(ap, action, key, value)
    return out


def parse(ap, argv=None, here="."):
    """parse_args with the settings file applied underneath the command line.
    Returns (cfg, path_used_or_None)."""
    argv = sys.argv[1:] if argv is None else argv
    path, explicit = find_config(argv, here)
    if path:
        if not explicit or os.path.exists(path):
            ap.set_defaults(**load(ap, path))
        else:
            ap.error("config file not found: %s" % path)
    return ap.parse_args(argv), path
