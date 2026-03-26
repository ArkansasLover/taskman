"""
Entry point — wires the three layers together.

This is the only place that knows about all three layers.
Swap out any layer here without touching the others:
  - Change `storage.file_store` to a DB-backed module
  - Change `ui.console` to a GUI module
  - Both work against the same `core.TaskManager` interface
"""

import os
import sys

# Allow running from project root
sys.path.insert(0, os.path.dirname(__file__))

from storage import (
    load_tasks, save_tasks, append_task,
    load_rules, save_rules, append_rule,
    load_state, save_state,
)
from core import TaskManager
import ui


# ---------------------------------------------------------------------------
# Data directory — sits next to the .exe (or script) so data is portable
# ---------------------------------------------------------------------------

def _data_dir() -> str:
    if getattr(sys, "frozen", False):
        # Running as a PyInstaller bundle
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    data = os.path.join(base, "data")
    os.makedirs(data, exist_ok=True)
    return data


def main() -> None:
    data = _data_dir()
    tasks_path = os.path.join(data, "tasks.txt")
    rules_path = os.path.join(data, "rules.txt")
    state_path = os.path.join(data, "state.txt")

    # Bind storage functions to their file paths
    manager = TaskManager(
        load_tasks  = lambda:        load_tasks(tasks_path),
        save_tasks  = lambda tasks:  save_tasks(tasks_path, tasks),
        append_task = lambda task:   append_task(tasks_path, task),
        load_rules  = lambda:        load_rules(rules_path),
        save_rules  = lambda rules:  save_rules(rules_path, rules),
        append_rule = lambda rule:   append_rule(rules_path, rule),
        load_state  = lambda:        load_state(state_path),
        save_state  = lambda state:  save_state(state_path, state),
    )

    ui.run(manager)


if __name__ == "__main__":
    main()
