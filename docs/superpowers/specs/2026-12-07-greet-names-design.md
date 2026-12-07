# Long names in the welcome DM

**Why:** the existing `--greet` DM should be able to read "Hi [name] this is the
[myName] system sending you a one off welcome message..." using full node names.

**Goals:** two new placeholders in the greeting, `{longname}` (the new node's long
name) and `{myname}` (this node's long name). The suggested wording goes in
`meshtoys.example.toml`, and the docs and tests are updated.

**Non-goals:** no change to when or whom the greeter messages, and no change to
`/announce`. Greeting stays off unless `greet` is set. Enabling it on the Pi is a
separate step.

**Anti-goals:** a greeting that loses its closing `/help` to truncation, or an
existing configured greeting that changes meaning.

**Constraints:** a message is cut at 200 bytes (`MAX_REPLY_BYTES`).

**Approaches:** adding new placeholders (chosen) leaves `{name}`, `{short}` and
`{id}` as they are. Redefining `{name}` as the long name needs no new syntax but
silently alters greetings already configured.

**Decided:** if the filled-in text is over 200 bytes, `{longname}` and `{myname}`
are filled with the short names instead.

**Left to the builder (my calls):** a missing long name falls back to the short
name; a new node with neither is called "there", as `{name}` does today.

Wording:

    greet = "Hi {longname} this is the {myname} system sending you a one off welcome message. If you want to see what I can do, simply send a direct message of /help"
