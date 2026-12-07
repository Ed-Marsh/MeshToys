# Bridge reference

Reference for `mesh_bridge.py`: how commands are sent, every option, node setup, adding your own commands, public messages, caller location and security. The short version is in the [README](../README.md).

## Sending commands

- The command must be the very first thing in the message: `/calc 10/2` works, but `what is 10 /x` and `@calc 10` are ignored. This keeps a `/` used for division inside text from triggering anything.
- Command names are not case sensitive. Everything after the name is passed to the command as its arguments.
- Send `/help` for the menus: `/tools` (weather, ping, calculator and so on), `/games`, and `/mail` and `/wiki` when switched on. `/mail` or `/wiki` sent on its own explains how to use it. `/help name` (for example `/help calc`) gives a one-line description of a command.
- Admin commands (`/announce`, `/say`, `/stats`, `/reboot`) are listed by `/admin`. Only nodes in `--admin` see it in `/help` or get an answer from it, and `/help say` from anyone else answers `Unknown /say`.

## Command details

What the tool and admin commands reply. Mail and Wikipedia have sections of their own below, and each game has its own page: [Trek](games/trek.md), [Zork](games/zork.md), [Colossal Cave](games/adventure.md), [Hunt the Wumpus](games/wumpus.md).

| Command | Reply |
|---|---|
| `/temperature` | Current temperature and "feels like" in °C at your base location, plus the same for the caller's location if their node has shared a position. From [Open-Meteo](https://open-meteo.com) (no API key needed). Example: `Home 12.3C (feels 10.1C) \| You 8.8C (feels 6.8C)` |
| `/weather` | Combined reply: the `/temperature` line (base, plus caller if known) then the `/forecast` line. If one lookup fails the other is still sent |
| `/forecast` | Today and tomorrow at your base: high/low in °C and chance of rain. Example: `Today 11/5C rain 40% \| Tmrw 9/3C rain 70%` |
| `/signal` | Radio quality of the caller's message as your node received it: SNR, RSSI and hop count. For a relayed message this is the last hop's link, not the whole path |
| `/nodes` | How many nodes your Heltec has heard in the last hour, how many it knows in total, and the best SNR with that node's short name |
| `/status` | Bridge uptime and host uptime, plus a ping test to the router and to the internet (`Router: ok 1ms`, `Internet: ok 23ms`, or `DOWN`). The addresses are set with `--status-router` and `--status-host` |
| `/ping` | `pong` and the PC's time |
| `/calc expression` | Calculator. Supports `+ - * / // % ** ^` (`^` is power), brackets and `!` for factorial (0 to 170). Examples: `/calc 23 * 5 / (10 * 2)` gives `5.75`, `/calc 4!` gives `24`. Very large results are shown in scientific notation, and oversized powers are refused |
| `/announce` | **Admin only.** Broadcasts the `--announce` preset on the public channel and replies `Sent publicly` |
| `/say text` | **Admin only.** Broadcasts `text` on the public channel. Example: `/say Net tonight 8pm` |
| `/stats` | **Admin only.** Lifetime usage: unique visitors (total, 24h, 7d), commands and games used and how often, errors, and the busiest nodes. Kept in `stats.json` |
| `/reboot yes` | **Admin only.** Reboots the host (Linux only) after a 60 second delay, replying `Rebooting at HH:MM:SS. Send /reboot cancel to stop it`. `/reboot now` goes after about 3 seconds, and `/reboot cancel` stops a pending one. Plain `/reboot` does nothing but remind you of the options. See [Reboot setup](#reboot-setup) |

## Running the bridge

```
# WiFi (TCP) connection to the node
python mesh_bridge.py --lat 51.50 --lon -0.12 --host 192.168.1.50

# USB, specific port
python mesh_bridge.py --lat 51.50 --lon -0.12 --port COM5

# USB, auto-detect
python mesh_bridge.py --lat 51.50 --lon -0.12

# Recommended for an open service: WiFi, direct messages only
python mesh_bridge.py --lat 51.50 --lon -0.12 --host 192.168.1.50 --dm-only
```

Options (any of them can also go in the [settings file](#settings-file)):

- `--lat`, `--lon` (required): location used for the weather lookup.
- `--host`: node IP or hostname for a WiFi connection. Overrides `--port`.
- `--port`: serial port. Default is auto-detect.
- `--allow '!a1b2c3d4' ...`: only obey messages from these node IDs. Default is anyone on the mesh.
- `--dm-only`: only act on direct messages addressed to this node. Public/channel broadcasts are ignored, and the reply goes back as a direct message to the sender only.
- `--near-km`: a caller whose known position is within this many km of the base is treated as being at home and gets `You: near home` instead of a second lookup. Default 2.
- `--admin '!id' ...`: node IDs allowed to run admin commands (`/announce`, `/say`, `/stats`, `/reboot`). Admin commands are disabled unless this is set. Other nodes are ignored silently and the attempt is logged.
- `--announce TEXT`: the preset text sent by `/announce`. `{name}` is replaced with this node's long name, `{short}` with its short name and `{id}` with its ID (for example `!b3725444`).
- `--announce-channel N`: channel index for public sends. Default 0 (the primary channel).
- `--reply-gap SECS`: pause between the parts of a multi-message reply (Trek, Zork and Adventure). Default 3.
- `--stats-file FILE`: where the lifetime usage counters behind `/stats` are kept. Default `stats.json` next to the script. Delete it to reset the totals.
- `--stats-interval-min MIN`: write the stats file at most this often, and only if something has changed since the last write. It is also written when the bridge shuts down cleanly (Ctrl+C or `systemctl stop`), but a power cut can lose up to this long's worth of counts. Default 15.
- `--greet TEXT`: send this text once, as a direct message, to each new node that announces itself. `{name}` and `{longname}` are the new node's short and long name, `{short}` and `{myname}` this node's, and `{id}` this node's ID. If the filled-in text is over 200 bytes, `{longname}` and `{myname}` use the short names instead, so keep your wording short enough to fit with those. Off unless given. A node is greeted only if its public key is already in the node's database (otherwise it waits for the next announcement), it is within `--greet-max-hops` (default 3) and not seen via MQTT, and at least `--greet-gap` seconds (default 30) have passed since the last greeting. On the first run the nodes already known are recorded and not greeted. Greeted nodes are kept in `greeted.json` (`--greet-file`); delete it to start over. The bridge cannot tell whether the new node holds its own key, so a greeting can still go unanswered.
- `--status-router HOST`, `--status-host HOST`: what `/status` pings for its `Router` and `Internet` lines. Defaults `192.168.55.1` and `google.com`.
- `--reboot-delay SECS`: wait between `/reboot yes` and the reboot, which is your window to send `/reboot cancel`. Default 60. `/reboot now` ignores it and waits only 3 seconds, just long enough for the reply to be sent.
- `--session-idle-min MIN` (also `--zork-idle-min`): close a Zork, Adventure or Trek session after this many idle minutes. The game is saved. Default 30.
- `--game-max-chunks N` (also `--zork-max-chunks`): most messages sent for one Zork or Adventure reply. Default 6 for Zork and 10 for Adventure (its `help` text and its longest room description need 9 or 10).
- `--zork-save-dir DIR`: where Zork saves go, one file per node. Default `zork_saves/` next to the script (ignored by git).
- `--adventure-save-dir DIR`: where Adventure saves go, one file per node. Default `adventure_saves/` next to the script (ignored by git).
- `--wumpus-save-dir DIR`: where Wumpus saves go, one file per node. Default `wumpus_saves/` next to the script (ignored by git).
- `--wiki`: switch on `/wiki` and `/more`. Off by default. See [Offline Wikipedia](#offline-wikipedia).
- `--wiki-zim FILE ...`: the ZIM files `/wiki` reads, searched in this order. Relative names are next to the script.
- `--wiki-max-chunks N`: most messages for one `/wiki` or `/more` reply. Default 3.
- `--mail`: switch on `/mail`, `/reply` and `/inbox`. Off by default. See [Mail](#mail).
- `--mail-delivery push|notify`: `push` (default) sends mail as soon as the node is heard; `notify` only says it is waiting.
- `--mail-push-max N`: with `push`, if more than this many are waiting, send one line about them instead. Default 3.
- `--mail-expiry-days DAYS`: drop undelivered mail after this long. Default 7.
- `--mail-max-per-node N`: most messages waiting for one node. Default 5.
- `--mail-send-interval SECS`: minimum time between messages queued by one node. Default 30. Admin nodes get no exemption from this or the cap.
- `--mail-file FILE`: the mail database. Default `mail.db` next to the script (ignored by git).
- `--log-file PATH`: also append the log to a file.
- `-v`: verbose logging.

## Settings file

Every option below can live in a TOML file instead of the command line. Copy `meshtoys.example.toml` to `meshtoys.toml` next to `mesh_bridge.py` and edit it; it is read automatically, or give another path with `--config FILE`. `meshtoys.toml` is gitignored because it holds your location and node IDs.

- Precedence, lowest first: built-in defaults, the file, the command line. An existing start-up line keeps working, and a flag still overrides the file for a quick test.
- Keys are the option names without the dashes, using `-` or `_` (`greet-max-hops` or `greet_max_hops`). Booleans are `true`/`false`, lists are `["!a", "!b"]`.
- `--dm-only` and `-v` also have `--no-dm-only` and `--no-verbose`, to switch off what the file turned on.
- An unknown key or a value of the wrong type stops the bridge with a message naming it, so a typo cannot silently do nothing.
- Secrets such as `SUDO_PASSWORD` stay in `.env`.
- TOML needs Python 3.11+ (what the Pi runs), or `pip install tomli` on older Pythons.

## Offline Wikipedia

`/wiki topic` replies with the introduction of an article, and `/more` sends the next part. It reads [Kiwix](https://kiwix.org) ZIM files stored on the bridge machine and never goes online.

**1. Install libzim.** On Raspberry Pi OS (trixie): `sudo apt install python3-libzim`, then let the virtual environment see it (see the [Pi guide](raspberry-pi-zero-w.md#offline-wikipedia)). There is no `pip` wheel for 32-bit ARM. On a PC, `pip install libzim`.

**2. Download one or more files** from [download.kiwix.org/zim/wikipedia](https://download.kiwix.org/zim/wikipedia/) into a `zim/` folder next to the script (ignored by git). `mini` files hold article introductions, which is all `/wiki` sends, so there is no reason to take the bigger `nopic` ones. Sizes seen in December 2026:

| File | Contents | Size |
|---|---|---|
| `wikipedia_en_medicine_mini` | Medical articles | 166 MB |
| `wikipedia_en_top_mini` | A selection of the most popular articles | 283 MB |
| `wikipedia_en_all_mini` | All of English Wikipedia | 13 GB |

**3. Switch it on** in `meshtoys.toml`, using the names of the files you downloaded:

```toml
wiki = true
wiki-zim = ["zim/wikipedia_en_medicine_mini_2026-10.zim", "zim/wikipedia_en_all_mini_2026-09.zim"]
```

Files are searched in the order listed, so put a specialist one first. If `wiki` is on and none of them can be opened, the bridge stops at startup and says why. If only some are missing, it logs a warning and uses the rest.

**What to expect**

- A topic has to match an article title or one of Wikipedia's alternative names for it, ignoring capitals. Otherwise you get up to 3 similar titles, or `No article found`. There is no spelling correction and no search of the article text.
- A long introduction takes several `/more` replies. `/more` is forgotten after `--session-idle-min` minutes or a new `/wiki`.
- Like most commands, `/wiki` cannot be used while you are in a game.
- The text is Wikipedia's, under the [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/) licence. The first message of each article says it came from Wikipedia.

## Mail

Leave a message for a node that is out of range or switched off. The bridge holds it and sends it by direct message: straight away if it has heard that node in the last 10 minutes, otherwise when it next hears it. Switch it on with `mail = true` in `meshtoys.toml`, or `--mail`.

**Privacy.** Direct messages are encrypted over the air, but **mail is stored in plain text on the machine running the bridge, so whoever runs it can read it.** Tell your users. A message's text is cleared from the database once it is delivered, cancelled or expired, and is not written to the log. The exception is `-v`: verbose logging records every packet, mail included.

| Command | What it does |
|---|---|
| `/mail node message` | Queue a message. `node` is a short name, long name or `!id` from the bridge node's list, ignoring capitals. If several match you are shown up to 3 and asked for the `!id` |
| `/mail cancel` | List your waiting messages. `/mail cancel 3` cancels number 3 |
| `/mail off`, `/mail on` | Refuse mail, or accept it again. Mail already waiting is held while off |
| `/reply message` | Mail whoever last mailed you |
| `/inbox` | Send me my waiting mail now |

- These work only as direct messages, and also while you are in a game.
- Mail arrives as `From EDMA: text`. The name is the sender's short name, or `!id`, taken from the packet itself.
- A message may be up to 200 bytes less the `From name: ` prefix. Longer ones are refused with the maximum, never cut.
- **Delivery.** A message counts as delivered only when the recipient's own node acknowledges it. The sender is then told, and is also told if it expires undelivered.
- **Retries.** After 1 minute, then 10 minutes, then the next time the node is heard (at most every 10 minutes). One mail message is in the air at a time. If an acknowledgment is lost, the recipient can get the same message twice.
- **Keys.** The bridge's node needs the recipient's public key. Without it the mail is queued, the sender is told, and nothing is sent until the key arrives. A node that has been away a long time may have dropped out of the bridge node's list and has to be heard again. See [Troubleshooting](troubleshooting.md).

## Node setup for WiFi

In the Meshtastic app, open Radio Config, then Network, enable WiFi and enter your SSID and password. Give the node a fixed IP or DHCP reservation. On ESP32 nodes, enabling WiFi is expected to disable Bluetooth, so check the firmware docs for your device.

Only one program can hold the node's USB serial port at a time. The script reconnects automatically if the node reboots or the connection drops.

## Adding commands

Write a function that takes the config and a context dict (`ctx["sender"]` is the caller's node ID, `ctx["pos"]` is their `(lat, lon)` or `None`, and `ctx["packet"]`, `ctx["iface"]` and `ctx["my_id"]` give the raw packet, the Meshtastic interface and this node's ID) and returns a reply string, and register it. The optional `info` text is what `/help name` shows (if omitted, the function's docstring is used), `admin=True` restricts the command to `--admin` nodes, and `game=True` lists it under `/games`. Otherwise it appears under `/tools`:

```python
@command("uptime", info="How long the PC has been up")
def cmd_uptime(cfg, ctx):
    return "up 3 days"
```

Replies are truncated to 200 bytes to fit Meshtastic's text limit. A `\n` in a reply starts a new line on the receiving client. Keep `info` short enough that `/name` plus the description stays under that limit.

## Public messages

Text messages that are not addressed to this node (public/channel broadcasts) are never acted on with `--dm-only`, but they are written to the log as `PUBLIC chN from !id (name): text`, so you can see replies and general chatter. Use `--log-file` to keep a record. Direct messages to this node that don't start with a `/command` are logged as `DM from !id (name): text`, so private replies to an announcement aren't lost. Admin commands sent publicly are ignored.

To broadcast from the bridge, send `/announce` or `/say your text` as a direct message from a node listed in `--admin`. There is a 60 second cooldown between public sends and a 200 byte limit. Nothing is sent on a timer. Keep public messages infrequent and short, because the channel's airtime is shared by everyone.

Example:

```
python mesh_bridge.py --lat 51.50 --lon -0.12 --host 192.168.1.50 --dm-only --admin '!b3725444' --announce "Home node {name}: DM me /weather or /help" --log-file mesh.log
```

## Caller location

The caller's position comes from the node database on your Heltec, so it only exists if the caller's node has broadcast its position to the mesh (and the position may be old, or deliberately reduced in precision). If it isn't known the reply says so. The coordinates used for each caller are written to the log with their distance from the base, which helps when a reading looks wrong. Before the weather lookup, the caller's coordinates are rounded to 2 decimal places (about 1 km) and only those are sent to Open-Meteo.

## Security

Anyone who can reach the node over the mesh can trigger commands unless `--allow` is set. With `--dm-only`, they must send a direct message to this node; channel broadcasts are ignored. Use `--allow` before adding any command that changes something. `/announce` and `/say` are restricted to nodes in `--admin`, since a node ID is what identifies the sender.

## Reboot setup

`/reboot yes` (admin only, Linux only) replies `Rebooting at HH:MM:SS. Send /reboot cancel to stop it`, waits `--reboot-delay` seconds, writes the stats file, then runs the reboot. `/reboot now` does the same after only 3 seconds, and replaces a pending delayed reboot, so it is also the way to hurry one along. `/reboot cancel` stops either one while it is waiting. If the bridge is not running as root it needs sudo. Pick one:

- **Password in `.env`:** copy `.env.example` to `.env` next to `mesh_bridge.py`, set `SUDO_PASSWORD=...` and run `chmod 600 .env`. The file is git-ignored and the password is only ever passed to `sudo` on its standard input, never on a command line or in the log.
- **No password stored (safer):** run `sudo visudo -f /etc/sudoers.d/meshtoys-reboot` and add `youruser ALL=(root) NOPASSWD: /usr/sbin/reboot`, replacing `youruser` with the account the bridge runs as. Leave `SUDO_PASSWORD` unset.

If the reboot command fails (wrong password, no sudo rule) the admin gets a direct message `Reboot failed: ...`. Since the confirmation has already been sent by then, treat `Rebooting at ...` as "scheduled", and use `/status` afterwards to see the host uptime reset. If the bridge is under systemd with `Restart=always` or enabled at boot, it comes back by itself.
