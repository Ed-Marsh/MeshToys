"""Tests for the offline /wiki command (run: python -m unittest tests.test_wiki -v).

The ZIM tests build a tiny file with libzim and are skipped if it is not installed."""

import contextlib
import io
import os
import tempfile
import unittest

import trek
from wiki import WikiError, backend, session, text
from tests.test_zork import import_bridge

try:
    from libzim.writer import Creator, Hint, Item, StringProvider
except ImportError:
    Creator = None

LEAD = """<html><head><style>.x{color:red}</style></head><body><h1>T</h1>
<section data-mw-section-id="0">
<div role="note" class="hatnote">Not to be confused with Y.</div>
<p class="mw-empty-elt"><span></span></p>
<table class="infobox"><tr><td><p>INFOBOX</p><ul><li>BOXITEM</li></ul></td></tr></table>
<figure><figcaption><p>CAPTION</p></figcaption></figure>
<p><b>Hypothermia</b> is   low body_temperature.<sup>[1]</sup><style>p{}</style> It is *serious*.</p>
<p>Second paragraph.</p>
</section>
<section data-mw-section-id="1"><h2>Signs</h2><p>LATER</p></section>
<div id="catlinks"><ul><li>CATEGORY</li></ul></div></body></html>"""


def size(s):
    return len(s.encode("utf-8"))


class TextTests(unittest.TestCase):
    def test_intro_keeps_only_the_lead_paragraphs(self):
        self.assertEqual(text.intro(LEAD),
                         "Hypothermia is low body temperature. It is serious. Second paragraph.")

    def test_stops_at_a_heading_or_categories_without_sections(self):
        self.assertEqual(text.intro("<p>One.</p><h2>H</h2><p>Two.</p>"), "One.")
        self.assertEqual(text.intro('<p>One.</p><div id="catlinks"><ul><li>C</li></ul></div>'), "One.")

    def test_a_lead_ending_in_a_colon_keeps_the_list_after_it(self):
        html = ("<section><p>Mercury may refer to:</p></section><section><h2>Science</h2>"
                "<ul><li>Mercury (planet)</li><li>Mercury (element)</li></ul></section>")
        out = text.intro(html)
        self.assertIn("Mercury (planet); Mercury (element)", out)
        self.assertNotIn("Science", out)

    def test_pages_fit_and_never_cut_characters(self):
        body = " ".join("Température élevée à %d °C — ☃☃☃." % i for i in range(60))
        out = text.pages("Fièvre", body, 3)
        self.assertGreater(len(out), 1)
        self.assertTrue(out[0][0].startswith("Fièvre (Wikipedia): "))
        for i, page in enumerate(out):
            self.assertLessEqual(len(page), 3)
            for msg in page:
                self.assertLessEqual(size(msg), trek.MSG_LIMIT)
            self.assertEqual(page[-1].endswith("\n/more"), i < len(out) - 1)
        joined = " ".join(m.replace("\n/more", "") for p in out for m in p)
        self.assertEqual(joined, "Fièvre (Wikipedia): " + body)

    def test_one_enormous_word_still_fits(self):
        for page in text.pages("T", "é" * 900, 2):
            for msg in page:
                self.assertLessEqual(size(msg), trek.MSG_LIMIT)


class FakeLibrary:
    def __init__(self, articles=None, similar=()):
        self.articles, self.similar = articles or {}, list(similar)

    def lookup(self, topic):
        found = self.articles.get(topic.lower())
        return (topic.title(), found) if found is not None else None

    def suggest(self, topic, n=3):
        return self.similar[:n]


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        long = "<p>%s</p>" % " ".join("Sentence number %d is here." % i for i in range(80))
        self.lib = FakeLibrary({"long": long, "short": "<p>Brief.</p>", "empty": "<table></table>"})
        self.wiki = session.WikiSessions(self.lib, idle_s=60, max_chunks=2, clock=lambda: self.now)

    def test_more_pages_through_for_each_node_separately(self):
        first = self.wiki.search("!a", "long")
        self.assertEqual(len(first), 2)
        self.assertTrue(first[-1].endswith("/more"))
        self.assertIn("Nothing more", self.wiki.more("!b")[0])
        second = self.wiki.more("!a")
        self.assertNotEqual(first, second)
        seen = 0
        while "Nothing more" not in self.wiki.more("!a")[0]:
            seen += 1
            self.assertLess(seen, 50)

    def test_new_search_replaces_and_idle_state_expires(self):
        self.wiki.search("!a", "long")
        self.assertEqual(self.wiki.search("!a", "short"), ["Short (Wikipedia): Brief."])
        self.assertIn("Nothing more", self.wiki.more("!a")[0])
        self.wiki.search("!a", "long")
        self.now += 61
        self.assertIn("Nothing more", self.wiki.more("!a")[0])

    def test_no_match_offers_similar_titles_or_says_so(self):
        self.assertEqual(self.wiki.search("!a", "zzz"), ["No article found for 'zzz'"])
        self.lib.similar = ["Alpha", "Beta", "Gamma", "Delta"]
        out = "\n".join(self.wiki.search("!a", "zzz"))
        self.assertIn("/wiki Alpha", out)
        self.assertNotIn("Delta", out)

    def test_empty_article_empty_topic_and_huge_topic(self):
        self.assertIn("no readable", self.wiki.search("!a", "empty")[0])
        self.assertIn("Usage", self.wiki.search("!a", "  ")[0])
        for msg in self.wiki.search("!a", "é" * 500):
            self.assertLessEqual(size(msg), trek.MSG_LIMIT)


def make_zim(path, pages, redirects=()):
    class Page(Item):
        def __init__(self, title, body):
            super().__init__()
            self.title, self.body = title, body

        def get_path(self):
            return self.title.replace(" ", "_")

        def get_title(self):
            return self.title

        def get_mimetype(self):
            return "text/html"

        def get_hints(self):
            return {Hint.FRONT_ARTICLE: True}

        def get_contentprovider(self):
            return StringProvider("<html><body><p>%s</p></body></html>" % self.body)

    with Creator(path).config_indexing(True, "eng") as creator:
        creator.set_mainpath(pages[0][0].replace(" ", "_"))
        for title, body in pages:
            creator.add_item(Page(title, body))
        for title, target in redirects:
            creator.add_redirection(title.replace(" ", "_"), title, target.replace(" ", "_"),
                                    {Hint.FRONT_ARTICLE: True})


@unittest.skipIf(Creator is None, "libzim is not installed")
class ZimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.one = os.path.join(cls.tmp.name, "one.zim")
        cls.two = os.path.join(cls.tmp.name, "two.zim")
        cls.bad = os.path.join(cls.tmp.name, "bad.zim")
        with contextlib.redirect_stdout(io.StringIO()):
            make_zim(cls.one, [("Myocardial infarction", "MI"), ("Hypothermia", "first"),
                               ("Snake Bite", "bite")], [("Heart Attack", "Myocardial infarction")])
            make_zim(cls.two, [("Hypothermia", "second"), ("London", "city")])
        with open(cls.bad, "wb") as fh:
            fh.write(b"not a zim file")

    def test_lookup_ignores_case_and_follows_redirects(self):
        lib = backend.ZimLibrary([self.one])
        # Tiny files written by libzim 3.6.0 (the Pi's) cannot search one-word titles, so
        # anything that needs a search uses two words. Full-size files are not affected.
        for topic in ("Hypothermia", "hypothermia", "snake bite", "SNAKE BITE", "snake  bite"):
            self.assertIsNotNone(lib.lookup(topic), topic)
        title, html = lib.lookup("heart attack")
        self.assertEqual(title, "Myocardial infarction")
        self.assertIn("MI", html)
        self.assertIsNone(lib.lookup("nothing like it"))

    def test_files_are_searched_in_order(self):
        lib = backend.ZimLibrary([self.one, self.two])
        self.assertIn("first", lib.lookup("hypothermia")[1])
        self.assertIn("city", lib.lookup("london")[1])

    def test_suggestions(self):
        lib = backend.ZimLibrary([self.one, self.two])
        self.assertEqual(lib.suggest("myocard"), ["Myocardial infarction"])

    def test_bad_and_missing_files(self):
        gone = os.path.join(self.tmp.name, "gone.zim")
        lib = backend.ZimLibrary([self.bad, gone, self.two])
        self.assertEqual(len(lib.missing), 2)
        self.assertIsNotNone(lib.lookup("london"))
        for paths in ([self.bad, gone], []):
            with self.assertRaises(WikiError):
                backend.ZimLibrary(paths)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.mb = import_bridge()
        # Windows cannot delete a ZIM file that is still open.
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.mb.set_wiki_commands, False)

    def cfg(self, *extra):
        argv = ["--lat", "1", "--lon", "2", "--stats-file",
                os.path.join(self.tmp.name, "s.json"), *extra]
        return self.mb.build_parser().parse_args(argv)

    def help(self):
        return str(self.mb.cmd_help(None, {"args": "", "is_admin": False}))

    def test_off_by_default_and_not_in_help(self):
        bridge = self.mb.Bridge(self.cfg("--wiki-zim", "ignored.zim"))
        self.assertIsNone(bridge.wiki)
        self.assertNotIn("wiki", self.mb.COMMANDS)
        self.assertNotIn("/wiki", self.help())
        self.assertNotIn("/more", self.help())

    def test_on_without_a_usable_file_is_an_error(self):
        with self.assertRaises(WikiError):
            self.mb.Bridge(self.cfg("--wiki", "--wiki-zim", os.path.join(self.tmp.name, "no.zim")))
        with self.assertRaises(WikiError):
            self.mb.Bridge(self.cfg("--wiki"))

    @unittest.skipIf(Creator is None, "libzim is not installed")
    def test_on_adds_the_commands(self):
        path = os.path.join(self.tmp.name, "t.zim")
        with contextlib.redirect_stdout(io.StringIO()):
            make_zim(path, [("London", "A city.")])
        bridge = self.mb.Bridge(self.cfg("--wiki", "--wiki-zim", path))
        self.assertIn("/wiki", self.help())
        self.assertIn("/more", self.help())
        ctx = {"bridge": bridge, "sender": "!a", "args": "london"}
        self.assertEqual(self.mb.COMMANDS["wiki"](None, ctx), ["London (Wikipedia): A city."])
        self.assertIn("Nothing more", self.mb.COMMANDS["more"](None, ctx)[0])


if __name__ == "__main__":
    unittest.main()
