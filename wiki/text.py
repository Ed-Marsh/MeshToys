"""Article HTML to plain text, and plain text to mesh messages."""

import re
from html.parser import HTMLParser

import trek
from game_session import MD_TABLE, _split_line

MORE = "\n/more"
SKIP_TAGS = {"table", "figure", "sup", "style", "script", "math"}
SKIP_CLASSES = {"hatnote", "noprint"}


class _Done(Exception):
    pass


class _Lead(HTMLParser):
    """Collect the paragraphs and list items of an article's introduction."""

    def __init__(self):
        super().__init__()
        self.blocks = []            # [tag, text]
        self.open = False           # inside a <p> or <li> being collected
        self.skip, self.depth = None, 0

    def end_of_lead(self):
        # "X may refer to:" is followed by the list that matters, so carry on.
        for _, body in reversed(self.blocks):
            if body.strip():
                if not body.rstrip().endswith(":"):
                    raise _Done
                return

    def handle_starttag(self, tag, attrs):
        if self.skip:
            self.depth += tag == self.skip
            return
        attrs = dict(attrs)
        if attrs.get("id") == "catlinks":
            raise _Done
        if tag in SKIP_TAGS or SKIP_CLASSES & set((attrs.get("class") or "").split()):
            self.skip, self.depth = tag, 1
        elif tag == "h2":
            self.end_of_lead()
        elif tag in ("p", "li"):
            self.blocks.append([tag, ""])
            self.open = True

    def handle_endtag(self, tag):
        if self.skip:
            self.depth -= tag == self.skip
            if not self.depth:
                self.skip = None
        elif tag in ("p", "li"):
            self.open = False
        elif tag == "section":
            self.end_of_lead()

    def handle_data(self, data):
        if self.open and not self.skip:
            self.blocks[-1][1] += data


def intro(html):
    """The introduction of an article as one line of plain text ("" if none)."""
    parser = _Lead()
    try:
        parser.feed(html)
        parser.close()
    except _Done:
        pass
    out, last = "", None
    for tag, body in parser.blocks:
        body = " ".join(body.split())
        if body:
            if out:
                out += "; " if tag == last == "li" else " "
            out, last = out + body, tag
    out = re.sub(r"\(\s*[;,]?\s*\)", "", out)       # left behind by removed markup
    return " ".join(clean(out).split())


def clean(text):
    """Remove the characters the phone app would treat as Markdown."""
    return text.translate(MD_TABLE)


def pages(title, text, max_chunks):
    """Split an article into pages of at most max_chunks messages each. The first
    message names the article and Wikipedia; every page but the last ends /more."""
    limit = trek.MSG_LIMIT - len(MORE)
    parts = [p for p in _split_line("%s (Wikipedia): %s" % (clean(title), text), limit) if p]
    size = max(1, max_chunks)
    out = [parts[i:i + size] for i in range(0, len(parts), size)]
    for page in out[:-1]:
        page[-1] += MORE
    return out
