"""Tests for config.py and the TOML settings file (run: python -m unittest tests.test_config -v)."""

import contextlib
import io
import os
import re
import tempfile
import unittest

import config
from tests.test_zork import import_bridge

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipIf(config.tomllib is None, "needs Python 3.11+ or tomli")
class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.mb = import_bridge()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, text, name="meshtoys.toml"):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def parse(self, argv, here=None):
        ap = self.mb.build_parser()
        return config.parse(ap, argv, here or self.tmp.name)

    def fails(self, argv, *words):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
            self.parse(argv)
        for w in words:
            self.assertIn(w, err.getvalue())

    def test_file_supplies_values_with_dash_or_underscore(self):
        p = self.write('lat = 53.4\nlon = -2.7\ndm-only = true\ngreet_max_hops = 2\n'
                       'admin = ["!aaa", "!bbb"]\ngreet = "Hi {name}"\n')
        cfg, used = self.parse(["--config", p])
        self.assertEqual((cfg.lat, cfg.lon, cfg.dm_only, cfg.greet_max_hops),
                         (53.4, -2.7, True, 2))
        self.assertEqual(cfg.admin, ["!aaa", "!bbb"])
        self.assertEqual((cfg.greet, used), ("Hi {name}", p))

    def test_command_line_overrides_file(self):
        p = self.write('lat = 1\nlon = 2\ndm-only = true\nadmin = ["!aaa"]\nport = "COM1"\n')
        cfg, _ = self.parse(["--config", p, "--lat", "9", "--no-dm-only",
                             "--admin", "!zzz", "--port", "COM9"])
        self.assertEqual((cfg.lat, cfg.lon, cfg.dm_only, cfg.port), (9, 2, False, "COM9"))
        self.assertEqual(cfg.admin, ["!zzz"])

    def test_no_file_behaves_as_before(self):
        cfg, used = self.parse(["--lat", "1", "--lon", "2", "--dm-only", "-v"])
        self.assertEqual((cfg.dm_only, cfg.verbose, used), (True, True, None))
        self.assertEqual((cfg.greet_max_hops, cfg.reply_gap), (3, self.mb.REPLY_GAP_S))

    def test_default_file_next_to_script_is_found(self):
        p = self.write("lat = 1\nlon = 2\n")
        cfg, used = self.parse([])
        self.assertEqual((cfg.lat, used), (1, p))

    def test_unknown_key_and_typos_are_rejected(self):
        self.fails(["--config", self.write("lat = 1\nlon = 2\ngret = 'x'\n")], "unknown setting", "gret")

    def test_wrong_types_are_rejected(self):
        for body, word in [('lat = "north"', "lat"), ("dm-only = 'yes'", "dm-only"),
                           ("admin = '!aaa'", "admin"), ("greet-max-hops = 2.5", "greet-max-hops"),
                           ("greet = 5", "greet"), ("port = true", "port")]:
            with self.subTest(body=body):
                self.fails(["--config", self.write("lon = 2\n" + body + "\n")], "must be", word)

    def test_bad_toml_missing_file_and_duplicate_key(self):
        self.fails(["--config", self.write("lat = = 1")], "not valid TOML")
        self.fails(["--config", os.path.join(self.tmp.name, "nope.toml")], "not found")
        self.fails(["--config", self.write("lat = 1\nlon = 2\ngreet-gap = 5\ngreet_gap = 6\n")],
                   "set twice")

    def test_legacy_option_names_work_as_settings(self):
        p = self.write("lat = 1\nlon = 2\nzork-idle-min = 5\ngame-max-chunks = 4\n")
        cfg, _ = self.parse(["--config", p])
        self.assertEqual((cfg.session_idle_min, cfg.zork_max_chunks), (5, 4))

    def test_config_itself_cannot_be_set_in_the_file(self):
        self.fails(["--config", self.write("lat = 1\nlon = 2\nconfig = 'x'\n")], "unknown setting")

    def test_example_file_is_valid_and_covers_every_option(self):
        path = os.path.join(HERE, "meshtoys.example.toml")
        cfg, _ = self.parse(["--config", path])
        self.assertEqual((cfg.lat, cfg.dm_only), (51.5, True))
        text = open(path, encoding="utf-8").read()
        listed = {m.replace("-", "_") for m in re.findall(r"^#?\s*([a-z][a-z_-]*)\s*=", text, re.M)}
        names = config._actions(self.mb.build_parser())
        dests = {a.dest for a in names.values()}
        self.assertEqual(dests - {names[k].dest for k in listed if k in names}, set(),
                         "options missing from the example file")
        self.assertEqual({k for k in listed if k not in names}, set(),
                         "example file lists unknown options")

    def test_commented_example_lines_all_parse(self):
        text = open(os.path.join(HERE, "meshtoys.example.toml"), encoding="utf-8").read()
        live = re.sub(r"^#\s*([a-z][a-z_-]*\s*=)", r"\1", text, flags=re.M)
        cfg, _ = self.parse(["--config", self.write(live)])
        self.assertEqual(cfg.greet_max_hops, 3)


if __name__ == "__main__":
    unittest.main()
