"""Tests for the /help menus (run: python -m unittest tests.test_help -v)."""

import unittest

from mail.session import MENU as MAIL_MENU
from tests.test_zork import import_bridge
from wiki.session import USAGE as WIKI_MENU


class HelpTests(unittest.TestCase):
    def setUp(self):
        self.mb = import_bridge()
        self.addCleanup(self.mb.set_mail_commands, False)
        self.addCleanup(self.mb.set_wiki_commands, False)
        self.mb.set_mail_commands(False)
        self.mb.set_wiki_commands(False)

    def ask(self, name, args="", admin=False):
        reply = self.mb.COMMANDS[name](None, {"args": args, "is_admin": admin})
        return reply if isinstance(reply, str) else "\n".join(reply)

    def listed(self, text):
        return [line.split()[0] for line in text.splitlines()
                if line.startswith("/") and not line.startswith("/help name")]

    def test_help_is_a_menu_of_menus(self):
        self.assertEqual(self.listed(self.ask("help")), ["/tools", "/games"])
        self.mb.set_mail_commands(True)
        self.mb.set_wiki_commands(True)
        self.assertEqual(self.listed(self.ask("help")), ["/tools", "/games", "/mail", "/wiki"])
        self.assertEqual(self.listed(self.ask("help", admin=True))[-1], "/admin")
        self.assertIn("/help name", self.ask("help"))

    def test_tools(self):
        self.mb.set_mail_commands(True)
        self.mb.set_wiki_commands(True)
        self.assertEqual(self.listed(self.ask("tools", admin=True)),
                         ["/weather", "/temperature", "/forecast", "/signal", "/nodes",
                          "/ping", "/status", "/calc"])

    def test_a_newly_added_command_shows_under_tools(self):
        self.mb.command("uptime", info="x")(lambda cfg, ctx: "up")
        self.addCleanup(self.mb.COMMANDS.pop, "uptime")
        self.assertEqual(self.listed(self.ask("tools"))[-1], "/uptime")

    def test_admin_menu_is_admin_only(self):
        self.assertIn("admin", self.mb.ADMIN_COMMANDS)
        self.assertEqual(self.listed(self.ask("admin", admin=True)),
                         ["/announce", "/reboot", "/say", "/stats"])

    def test_help_name_still_works(self):
        self.assertTrue(self.ask("help", "calc").startswith("/calc\n"))
        self.assertTrue(self.ask("help", "tools").startswith("/tools\n"))
        self.assertIn("Unknown", self.ask("help", "admin"))

    def test_every_menu_fits_one_message(self):
        self.mb.set_mail_commands(True)
        self.mb.set_wiki_commands(True)
        for text in (self.ask("help", admin=True), self.ask("tools"),
                     self.ask("admin", admin=True), MAIL_MENU, WIKI_MENU):
            self.assertLessEqual(len(text.encode("utf-8")), 200, text)


if __name__ == "__main__":
    unittest.main()
