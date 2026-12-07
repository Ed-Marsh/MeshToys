"""What each node gets from /wiki, and what is left over for its /more."""

import time

import trek

from . import text

DEFAULT_MAX_CHUNKS = 3
USAGE = "/wiki topic  e.g. /wiki hypothermia\n/more  next part"
NOTHING = "Nothing more. Send /wiki topic"


class WikiSessions:
    def __init__(self, library, idle_s, max_chunks=DEFAULT_MAX_CHUNKS, clock=time.time):
        self.library = library
        self.idle_s = idle_s
        self.max_chunks = max_chunks
        self.clock = clock
        self._left = {}             # node -> (pages still to send, last used)

    def _expire(self):
        old = self.clock() - self.idle_s
        for node in [n for n, (_, used) in self._left.items() if used < old]:
            del self._left[node]

    def _next(self, node, pages):
        if len(pages) > 1:
            self._left[node] = (pages[1:], self.clock())
        return pages[0]

    def search(self, node, topic):
        """The messages answering /wiki topic."""
        self._expire()
        topic = topic.strip()
        if not topic:
            return [USAGE]
        self._left.pop(node, None)
        shown = topic if len(topic) <= 40 else topic[:40] + "..."
        found = self.library.lookup(topic)
        if found is None:
            similar = self.library.suggest(topic, 3)
            if not similar:
                return trek.pack(["No article found for '%s'" % text.clean(shown)])
            return trek.pack(["No article '%s'. Try:" % text.clean(shown)]
                             + ["/wiki %s" % text.clean(t) for t in similar])
        title, html = found
        body = text.intro(html)
        if not body:
            return trek.pack(["%s: no readable introduction" % text.clean(title)])
        return self._next(node, text.pages(title, body, self.max_chunks))

    def more(self, node):
        """The messages answering /more."""
        self._expire()
        pages, _ = self._left.pop(node, (None, None))
        return self._next(node, pages) if pages else [NOTHING]
