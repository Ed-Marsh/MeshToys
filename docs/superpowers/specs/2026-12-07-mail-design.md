# /mail: store-and-forward mailbox

**Why:** leave a message for a node that is out of range or switched off; MToys
delivers it by DM when it next hears that node.

**Goals:** `/mail <node> <message>`, `/mail cancel [n]`, `/mail on|off`, `/reply`,
`/inbox`; delivery confirmed by the recipient's own ack; queue survives reboots.

**Non-goals:** channel mail, attachments, forwarding between bridges, deploying to
the Pi (separate step).

**Anti-goals:** mail marked delivered when it was not, a silently cut message,
guessing between two nodes, flooding the mesh with retries. Off unless `mail = true`.

## What the radio and library do (checked: library 2.7.11, firmware master)

- A DM to a node whose key the radio lacks is refused (`PKI_SEND_FAIL_PUBLIC_KEY`).
- Hearing a neighbour relay our DM produces a success ack **from our own node**.
  Only an ack from the recipient counts.
- `sendText` drops successful acks for ordinary callbacks, and a callback runs
  once. So we watch `meshtastic.receive.routing` and match `requestId` ourselves.
- No answer after 3 transmissions gives `MAX_RETRANSMIT`.
- A DM the radio cannot decrypt still reaches us, encrypted.

## Approaches

1. **One tick-driven queue, one DM in flight** (chosen): listeners only record
   what was heard; the main loop sends. Predictable airtime, testable with a
   fake clock. One unreachable node delays others by up to the ack timeout.
2. A thread or timer per recipient: faster, but several DMs on air at once and
   harder to test.
3. The library's `onResponse` callback: less code, but loses the real ack after
   a relay ack.

## Decided (brief and discussion)

- `mail-delivery` push (default) or notify; `mail-push-max` 3; `mail-expiry-days`
  7; `mail-max-per-node` 5; `mail-send-interval` 30. Admins get no bypass.
- Sender is the packet header. Delivered as `From EDMA: text` (short name, else `!id`).
- Maximum length is 200 bytes minus that prefix; over it, refuse with the maximum.
- Mail commands work by DM only, and still work during a game.
- Names match short name, `!id` or long name (spaces allowed), ignoring case.
  Several matches: list up to 3 and ask for the `!id`.
- Without a key for the recipient: queue, say so, do not attempt.
- Retry after 1 minute, then 10 minutes, then on the next sighting.
- Undecryptable DMs to this node are logged, whether or not mail is on.

## My calls

- Mail text is kept out of the log; it is cleared from the database once the
  message is delivered, cancelled or expired.
- Sender notices ("delivered", "expired") are queued and acked like mail, pushed
  in both modes, never counted in the cap, and produce no notices themselves.
- `/mail off` also holds mail already queued; `/inbox` still reads it.
- `/inbox` makes all waiting mail due at once, oldest first.
- Wait 5 s after hearing a node before sending; give up on an ack after 120 s
  (a late ack still counts).
- `mail-file` sets the database path (default `mail.db` next to the script).
- A lost ack can cause one duplicate delivery. Accepted.

## Changed after the first radio test

Mail waiting only for the next sighting left a reply sitting for three minutes
although its recipient had just been active. A first attempt now also goes out
at once if the recipient was heard in the last 10 minutes. Retries are unchanged.
