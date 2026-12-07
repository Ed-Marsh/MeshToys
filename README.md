# MeshToys

**Turn a [Meshtastic](https://meshtastic.org) node into something worth messaging: tools, mail, offline Wikipedia and text adventures over LoRa radio.**

Send a direct message from your handheld node, and the bridge on a PC or Raspberry Pi at home runs it and replies over the mesh, with no phone signal or internet needed on your side.

- **Tools:** weather, signal reports, a calculator and more.
- **Mail:** leave a message for a node that is out of range or switched off. It is delivered when that node is next heard.
- **Wikipedia:** look things up from files on the bridge machine, even with the internet down.
- **Games:** Zork, Colossal Cave, Hunt the Wumpus and Super Star Trek, in messages of up to 200 bytes.

<p align="center">
  <img src="docs/images/help.jpg" alt="/help showing the menus" width="200">
  <img src="docs/images/mail.jpg" alt="/mail showing the mail commands" width="200">
  <img src="docs/images/wiki.jpg" alt="/wiki hypothermia answered from offline Wikipedia" width="200">
</p>

<p align="center">
  <img src="docs/images/games.jpg" alt="/games listing the four games" width="200">
  <img src="docs/images/forecast.jpg" alt="/forecast reply" width="200">
  <img src="docs/images/trek.jpg" alt="Super Star Trek map in the Meshtastic app" width="200">
</p>

*Screenshots from the Meshtastic Android app, talking to a Heltec V4 bridge node (MTOY) over LoRa.*

## What you need

- A Meshtastic node connected to the machine running the bridge: tested target is a Heltec V4, connected over USB or WiFi.
- Python 3.10 or newer: the tests pass on 3.10 (Linux) and 3.14 (Windows), and the bridge runs on 3.13 on a Raspberry Pi Zero W. Older versions have not been tried.
- Internet access on the bridge machine for `/temperature`, `/weather` and `/forecast` only (they use [Open-Meteo](https://open-meteo.com), no API key). Everything else works offline.

## Quick start

```
git clone https://github.com/Ed-Marsh/MeshToys.git
cd MeshToys
pip install meshtastic pypubsub requests

# USB, auto-detect the port; use your own latitude and longitude for the weather
python mesh_bridge.py --lat 51.50 --lon -0.12 --dm-only
```

Then send `/help` as a direct message to your bridge node from another node. For WiFi connections (`--host`), restricting who can send commands (`--allow`), admin commands and every other option, see the [bridge reference](docs/bridge-reference.md).

To run it unattended, on a Raspberry Pi Zero W with the node plugged in by USB and starting at boot, see [Running on a Raspberry Pi Zero W](docs/raspberry-pi-zero-w.md).

## What you can send

Send `/help` for the menus, or `/help name` (for example `/help calc`) for one command. What each one replies is in the [bridge reference](docs/bridge-reference.md#command-details).

### Tools: `/tools`

| Command | What you get |
|---|---|
| `/weather` | Temperature and forecast together |
| `/temperature` | Temperature at the base, and at your position if your node shares it |
| `/forecast` | Today and tomorrow at the base |
| `/signal` | How well the bridge's node heard you |
| `/nodes` | How many nodes it has heard and knows |
| `/status` | Uptime, and whether the router and internet answer |
| `/ping` | Check the bridge is alive |
| `/calc 23*5/4` | Calculator |

### Mail: `/mail`

Off until you set `mail = true`. See [Mail](docs/bridge-reference.md#mail).

| Command | What it does |
|---|---|
| `/mail BOB see you at 8` | Leave a message, by short name, long name or `!id` |
| `/reply on my way` | Answer whoever last mailed you |
| `/inbox` | Read what is waiting for you |
| `/mail cancel` | List or cancel what you have sent |
| `/mail off`, `/mail on` | Refuse mail, or accept it again |

Mail is stored in plain text on the bridge machine, so **the person running it can read it**.

### Wikipedia: `/wiki`

Off until you set `wiki = true` and download the files. See [Offline Wikipedia](docs/bridge-reference.md#offline-wikipedia).

| Command | What you get |
|---|---|
| `/wiki hypothermia` | The introduction of the article |
| `/more` | The next part |

The text comes from [Wikipedia](https://www.wikipedia.org), via [Kiwix](https://kiwix.org) files, under the [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/) licence.

### Games: `/games`

| Command | Game |
|---|---|
| `/trek` | [Super Star Trek](docs/games/trek.md) |
| `/zork` | [Zork](docs/games/zork.md), the original mainframe version |
| `/adventure` | [Colossal Cave Adventure](docs/games/adventure.md) |
| `/wumpus` | [Hunt the Wumpus](docs/games/wumpus.md) (Gregory Yob, 1973) |

Once you are in a game, everything you send is game input until you send `/quit`, apart from the mail commands. Your game is saved after every move, per node, so several people can play at once and carry on after a restart.

### Admin: `/admin`

Only for nodes listed with `--admin`, by direct message. Nobody else is shown them or answered.

| Command | What it does |
|---|---|
| `/announce`, `/say text` | Broadcast on the public channel |
| `/stats` | Lifetime usage |
| `/reboot yes`, `/reboot now`, `/reboot cancel` | Restart the Linux host ([setup](docs/bridge-reference.md#reboot-setup)) |

## More documentation

- [Bridge reference](docs/bridge-reference.md): all options, WiFi setup, adding your own commands, public messages, caller location, security.
- [Raspberry Pi Zero W](docs/raspberry-pi-zero-w.md): wiring, install and start-at-boot.
- [Troubleshooting](docs/troubleshooting.md): a direct message gets no reply.
- Games: [Trek](docs/games/trek.md), [Zork](docs/games/zork.md), [Colossal Cave](docs/games/adventure.md), [Hunt the Wumpus](docs/games/wumpus.md).

## Safety

Anyone who can reach your node over the mesh can trigger commands unless you restrict it. Use `--dm-only`, and `--allow` before adding any command that changes something. See [Security](docs/bridge-reference.md#security).

## Contributing

Pull requests are welcome, whether it's a new command, a new game, a fix or a docs correction. Please run the tests first (`python -m unittest discover -s tests -t .`). There is no code of conduct, just don't be a weapon.

## Licence

MeshToys' own code is released under the [MIT licence](LICENSE), with one important exception: **the Zork (Dungeon) game files are non-commercial, hobby use only**, and the Colossal Cave and Wumpus games are ports or rewrites of other people's work with their own notes. Read [`NOTICE`](NOTICE) before you use or share any of the games.

MeshToys is not affiliated with or endorsed by Meshtastic, Infocom, Activision, Microsoft, MIT or any of the people credited in `NOTICE`.

## Status

Early version. Running on a Heltec V4 node; expect rough edges.
