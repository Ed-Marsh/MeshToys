"""Offline Wikipedia for the /wiki command, read from Kiwix ZIM files.

text.py turns article HTML into mesh-sized messages, backend.py reads the ZIM
files (it needs libzim) and session.py remembers where each node is for /more.
None of it knows about the radio.
"""


class WikiError(Exception):
    """/wiki cannot be started; the message says why."""


INFO = {
    "wiki": "Look something up in the offline Wikipedia. Example: /wiki hypothermia",
    "more": "The next part of your last /wiki article",
}
