# Long Names in the Welcome DM Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `{longname}` and `{myname}` to the `--greet` text without ever losing its ending to truncation.

**Architecture:** The text filling moves out of `Bridge.on_user` into a pure function in `greeter.py`, so it can be tested without a radio.

**Tech Stack:** Python, `unittest`.

**Spec:** `docs/superpowers/specs/2026-12-07-greet-names-design.md`

## Global Constraints

- `{name}`, `{short}` and `{id}` keep their meanings.
- The limit is 200 UTF-8 bytes (`MAX_REPLY_BYTES`); over it, `{longname}` and `{myname}` take the short names.
- A missing long name falls back to the short name; a new node with neither is "there".
- Who gets greeted, and when, does not change. `/announce` does not change.
- Greeting stays off by default.

## Review Focus

- Emoji or accented names: the limit counts bytes, not characters.
- A node name containing a placeholder such as `{myname}`: shown literally, not expanded.
- A node that has no long name.

---

### Task 1: Long-name placeholders

**Files:**
- Modify: `greeter.py`, `mesh_bridge.py` (`Bridge.on_user`, `--greet` help)
- Modify: `meshtoys.example.toml`, `docs/bridge-reference.md` (the `--greet` bullet)
- Test: `tests/test_greeter.py`

**Interfaces:**
- Produces: `greeter.render(template, entry, my_id, my_short, my_long, limit) -> str`

- [ ] **Step 1: Write the failing tests**

Import `render` beside `Greeter`.

```python
class RenderTests(unittest.TestCase):
    def render(self, template, user, my_long="Mesh Base", limit=200):
        return render(template, {"user": user}, "!me", "MTOY", my_long, limit)

    def test_long_and_short_placeholders(self):
        self.assertEqual(
            self.render("{longname}|{name}|{myname}|{short}|{id}",
                        {"longName": "Dave T-Beam", "shortName": "DAVE"}),
            "Dave T-Beam|DAVE|Mesh Base|MTOY|!me")

    def test_missing_names_fall_back(self):
        self.assertEqual(self.render("{longname}", {"shortName": "DAVE"}), "DAVE")
        self.assertEqual(self.render("{longname} {name}", {}), "there there")
        self.assertEqual(self.render("{myname}", {}, my_long=None), "MTOY")

    def test_over_limit_uses_short_names_counting_bytes(self):
        user = {"longName": "é" * 10, "shortName": "DAVE"}    # 20 bytes, 10 chars
        template = "{longname} {myname} /help"                # 36 bytes filled
        self.assertEqual(self.render(template, user, limit=36), "é" * 10 + " Mesh Base /help")
        self.assertEqual(self.render(template, user, limit=35), "DAVE MTOY /help")

    def test_placeholder_inside_a_name_is_not_expanded(self):
        self.assertEqual(self.render("{longname}", {"longName": "{myname}"}), "{myname}")
```

- [ ] **Step 2: Run to verify they fail**

Run: `python -m unittest tests.test_greeter -v`
Expected: ImportError, cannot import name `render`

- [ ] **Step 3: Implement `render` in `greeter.py` and call it from `on_user`**

Fill in a single `re.sub` pass over the five placeholders. `on_user` passes `self.cfg.greet`, `entry`, `self.my_id`, `self.my_short`, `self.my_long`, `MAX_REPLY_BYTES`.

- [ ] **Step 4: Run all tests**

Run: `python -m unittest tests.test_greeter -v`, then `python -m unittest discover -s tests`
Expected: OK, including the unchanged `test_greets_new_node_by_dm_once`

- [ ] **Step 5: Update the help text and docs**

`--greet` help and the `docs/bridge-reference.md` bullet name both new placeholders; the bullet also states the short-name fallback over 200 bytes. In `meshtoys.example.toml`, replace the commented `greet` line (and fix the placeholder comments above it) with, still commented out:

```toml
# greet = "Hi {longname} this is the {myname} system sending you a one off welcome message. If you want to see what I can do, simply send a direct message of /help"
```

- [ ] **Step 6: Commit**

```bash
git add greeter.py mesh_bridge.py meshtoys.example.toml docs tests/test_greeter.py
git commit -m "Greet: add {longname} and {myname}, short names if too long"
```
