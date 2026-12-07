"""Read articles from one or more Kiwix ZIM files.

Needs libzim: "sudo apt install python3-libzim" on Raspberry Pi OS, or
"pip install libzim" where there is a wheel for the machine. The version apt
ships is older than the one on PyPI and names one method differently.

libzim's searches are not thread safe. The bridge runs every command on one
worker thread, so there is no lock here.
"""

import logging
import os

from . import WikiError

log = logging.getLogger("mesh_bridge")

CANDIDATES = 20         # title suggestions examined for a match ignoring case


class ZimLibrary:
    """The ZIM files, searched in the order given."""

    def __init__(self, paths):
        try:
            from libzim.reader import Archive
            from libzim.suggestion import SuggestionSearcher
        except ImportError as e:
            raise WikiError("wiki needs libzim (sudo apt install python3-libzim, and let the "
                            "venv see system packages): %s" % e) from e
        self._suggester = SuggestionSearcher
        self.archives, self.missing = [], []
        for path in paths:
            try:
                if not os.path.isfile(path):
                    raise OSError("no such file")
                self.archives.append(Archive(path))
            except Exception as e:  # noqa: BLE001  libzim raises various types
                self.missing.append("%s (%s)" % (path, e))
        if not self.archives:
            raise WikiError("wiki is on but no ZIM file could be opened: %s"
                            % ("; ".join(self.missing) or "wiki-zim is empty"))
        for why in self.missing:
            log.warning("Wiki: skipping %s", why)

    def _similar(self, archive, topic, count):
        """Entries whose titles are like topic."""
        search = self._suggester(archive).suggest(topic)
        results = getattr(search, "get_results", None) or search.getResults
        return [archive.get_entry_by_path(path) for path in results(0, count)]

    def _find(self, archive, topic):
        for title in (topic, topic[:1].upper() + topic[1:]):
            try:
                return archive.get_entry_by_title(title)
            except KeyError:
                pass
        for entry in self._similar(archive, topic, CANDIDATES):
            if entry.title.casefold() == topic.casefold():
                return entry
        return None

    def lookup(self, topic):
        """(title, html) of the article called topic, ignoring case, or None."""
        topic = " ".join(topic.split())
        for archive in self.archives:
            entry = self._find(archive, topic)
            if entry is None:
                continue
            for _ in range(5):                      # redirects, but never a loop
                if not entry.is_redirect:
                    break
                entry = entry.get_redirect_entry()
            html = bytes(entry.get_item().content).decode("utf-8", "replace")
            return entry.title, html
        return None

    def suggest(self, topic, n=3):
        """Up to n titles like topic."""
        titles = []
        for archive in self.archives:
            for entry in self._similar(archive, " ".join(topic.split()), n):
                if entry.title not in titles:
                    titles.append(entry.title)
        return titles[:n]
