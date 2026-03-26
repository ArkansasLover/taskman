# Task Manager

A local, file-backed terminal task manager with repeating rules, stacking, and a Rich UI.

---

## Setup

**Requirements:** Python 3.10+

```bat
pip install -r requirements.txt
```

**Run:**
```bat
cd taskman
python main.py
```

---

## Commands

| Command | Shorthand | Description |
|---|---|---|
| `tasks` | `t` | Compact view: Today + Upcoming (default on startup) |
| `list` | `l` | Full task list |
| `reload` | | Re-run startup rules and refresh the tasks page |
| `add [name]` | `a` | Add a task — name can be given inline or prompted |
| `done <n>` | `d` | Complete one instance of task #n |
| `done all <n>` | `da` | Complete ALL instances of task #n |
| `edit <n>` | `e` | Edit task #n — prompts pre-filled with current values |
| `prioritize <n> [pos]` | `p` | Move task #n to top, or to position pos |
| `rules` | `r` | List all repeating rules |
| `addrule [name]` | `ar` | Add a repeating rule |
| `editrule <n>` | `er` | Edit rule #n — prompts pre-filled |
| `removerule <n>` | `rr` | Remove rule #n and clean up its state |
| `help` | `h` | Show command reference |
| `quit` | `q` | Exit |

**Deadline shortcuts:**
- `+3` — 3 days from now
- `YYYY-MM-DD` — exact date
- blank — no deadline

---

## Repeating Rules

Rules automatically inject tasks on startup (and on `reload`).

| Field | Description |
|---|---|
| Name | Task name to inject |
| Frequency | `daily`, `weekly`, or `monthly` |
| Day(s) | For weekly: `mon`, `wed`, `1,3` etc. For monthly: day number(s) e.g. `1,15` |
| Allow stacking | `y` — always add. `n` — skip if a same-name task already exists |
| Deadline period | Number of days after the rule's **fire date** to set as deadline. Blank = no deadline |

**Missed occurrences:** if the app hasn't been opened for several days, rules catch up. A daily rule missed 3 days adds 3 tasks. A weekly rule missed 3 weeks adds 3 tasks (if stacking is on).

**State tracking:** each rule's last-fire date is stored in `data/state.txt`. Weekly rules with multiple days track each day independently. When a rule is created, today is stamped as its last-fire date so it won't backfill past occurrences — it only triggers on the *next* genuine occurrence.

---

## Architecture

```
main.py              ← Wires the three layers together
│
├── storage/         ← FILE LAYER: reads/writes .txt files only
│   ├── models.py    ← Task and Rule dataclasses (extensible via extras dict)
│   └── file_store.py
│
├── core/            ← LOGIC LAYER: business rules, no file/UI knowledge
│   └── manager.py   ← TaskManager — storage injected via constructor
│
└── ui/              ← UI LAYER: Rich terminal rendering, calls core only
    └── console.py
```

Swap any layer independently by implementing the same interface and updating `main.py`.

---

## Data Files

All data lives in `data/` next to the script (or `.exe`):

**`tasks.txt`** — one task per line:
```
name=Buy groceries | deadline=2026-03-25
name=Piano Practice
name=Piano Practice
```

**`rules.txt`** — one rule per line:
```
name=Piano Practice | freq=weekly | days=monday,wednesday | allow_stack=true | deadline_days=1
name=Take vitamins | freq=daily | allow_stack=false
```

**`state.txt`** — last fire date per rule slot (auto-managed):
```
piano practice|weekly|monday,wednesday:monday=2026-03-24
piano practice|weekly|monday,wednesday:wednesday=2026-03-26
take vitamins|daily|=2026-03-26
```

### Extending tasks/rules

Any unknown `key=value` in a line is loaded into the `extras` dict and written back on save — no code changes needed:
```
name=Doctor appointment | deadline=2026-04-01 | priority=high | notes=bring referral
```

---

## Building a Windows .exe

```bat
build.bat
```

Output: `dist\taskman\taskman.exe`

### Pinning to Windows startup

1. Press `Win + R` → type `shell:startup` → Enter
2. Create a shortcut with location:
   ```
   cmd.exe /k "cd /d C:\path\to\taskman && python main.py"
   ```
   Or point directly to the `.exe` if you've built it.
