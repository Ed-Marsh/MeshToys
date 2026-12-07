# Shorter help menus

**Why:** `/help` listed every command and had become long to read over the mesh.

**Goals:** `/help` is a short menu of menus; `/tools` and `/admin` list their
commands; `/mail` and `/wiki` sent alone explain themselves. Each fits one message.

**Non-goals:** no command changes behaviour; `/games` and `/help name` stay.

**Approaches:** submenus (chosen) cost one extra message to reach a tool; packing
the full list more tightly saves airtime but stays a wall of names.

**Decided:** `/help` shows `/tools`, `/games`, `/mail` and `/wiki` (when on),
`/admin` (admins only) and `/help name for details`. `/admin` from anyone else
gets no reply.

**My call:** `/tools` is every command that is not a game, an admin command or part
of another menu, so a newly added command appears there by itself.

**Plan:** tests in `tests/test_help.py`; menus in `mesh_bridge.py`, the `/mail`
text in `mail/session.py`, the `/wiki` text in `wiki/session.py`; docs.
