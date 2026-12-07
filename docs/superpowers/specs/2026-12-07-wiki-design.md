# /wiki: offline Wikipedia over the mesh

## Why
Look things up when the internet is down. A short wait is fine; no answer is not.

## Goals
- `/wiki <topic>` sends the article's introduction, a few messages at a time; `/more` continues.
- On or off in `meshtoys.toml`. When off, `/wiki` and `/more` do not exist and are not in `/help`.

## Not doing
No live API. No full-text search (it returned irrelevant articles in testing). No spelling correction.

## Approaches
- **`python3-libzim` from apt (picked).** Three small packages; the venv has to see system packages.
- `pip install libzim`: no 32-bit ARM wheel for current releases.
- `kiwix-serve` over HTTP: a second service to run and keep alive.

## Behaviour
- Settings: `wiki` (bool, default false), `wiki-zim` (list of files, searched in order),
  `wiki-max-chunks` (messages per reply, default 3).
- `wiki` on and no file opens (or libzim is missing): the bridge stops at startup and says why.
  Some files missing: a warning, and the rest are used.
- Matching ignores case. No match: up to 3 similar titles, or a "no article" reply.
- Each message is at most 200 bytes of UTF-8, split on sentences, never mid-word.
- `/more` state is per node, in memory, dropped after `session-idle-min` or a new `/wiki`.
- Replies name Wikipedia as the source; the README notes the CC BY-SA licence.
- As with other commands, `/wiki` is not available while a node is in a game.

## Hardware and test results (2026-12-07)
Pi Zero 2 W, 32-bit Raspbian trixie, python3-libzim 3.6.0 (PC releases are newer and name
the search results method differently). `wikipedia_en_medicine_mini_2026-10` (166 MB):
peak 32 MB, every operation under 0.5 s, possibly with the file cached. A file of many GB
is untested; it needs a larger SD card.
