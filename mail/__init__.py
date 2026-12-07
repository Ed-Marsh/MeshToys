"""Store-and-forward mail for the /mail, /reply and /inbox commands.

store.py keeps the queue in SQLite, resolve.py finds the node a message is for,
session.py runs the commands and delivery.py decides when to send. None of it
talks to the radio: the node list, the send function and the clock are passed in.
"""


class MailError(Exception):
    """Mail cannot be started; the message says why."""


INFO = {
    "mail": "Leave a message for a node: /mail BOB see you at 8. Also /mail cancel, /mail off, "
            "/mail on",
    "reply": "Send mail to whoever last mailed you: /reply message",
    "inbox": "Read the mail waiting for you",
}
