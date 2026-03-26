"""
Storage layer — handles all file I/O for tasks, rules, and run state.
Core and UI layers never touch files directly; they call these functions.

File format (pipe-delimited key=value):
    name=Buy groceries | deadline=2026-03-25
    name=1hr Piano Practice

Rules file:
    name=1hr Piano Practice | freq=weekly | days=monday,wednesday | allow_stack=true | deadline_days=3
    name=Take vitamins | freq=daily | allow_stack=false

State file (last time each rule fired):
    <rule_identity_key>=2026-03-17
"""

import os
from .models import Task, Rule

TASK_RESERVED = {"name", "deadline"}
RULE_RESERVED = {"name", "freq", "days", "allow_stack", "deadline_days"}


def _parse_line(line):
    result = {}
    for part in line.split("|"):
        part = part.strip()
        if "=" in part:
            key, _, value = part.partition("=")
            result[key.strip()] = value.strip()
    return result


def _serialize_dict(data):
    return " | ".join(f"{k}={v}" for k, v in data.items() if v is not None and v != "")


def _task_to_dict(task):
    d = {"name": task.name}
    if task.deadline:
        d["deadline"] = task.deadline
    d.update(task.extras)
    return d


def _dict_to_task(d):
    name = d.get("name", "").strip()
    deadline = d.get("deadline")
    extras = {k: v for k, v in d.items() if k not in TASK_RESERVED}
    return Task(name=name, deadline=deadline, extras=extras)


def _rule_to_dict(rule):
    d = {"name": rule.name, "freq": rule.freq}
    if rule.days:
        d["days"] = ",".join(rule.days)
    # Only write allow_stack if it's False (default True is implicit)
    if not rule.allow_stack:
        d["allow_stack"] = "false"
    if rule.deadline_days is not None:
        d["deadline_days"] = str(rule.deadline_days)
    d.update(rule.extras)
    return d


def _dict_to_rule(d):
    name          = d.get("name", "").strip()
    freq          = d.get("freq", "").strip()
    days_str      = d.get("days", "")
    days          = [x.strip() for x in days_str.split(",") if x.strip()] if days_str else []
    allow_stack   = d.get("allow_stack", "true").lower() != "false"
    deadline_days_str = d.get("deadline_days")
    deadline_days = int(deadline_days_str) if deadline_days_str is not None else None
    extras        = {k: v for k, v in d.items() if k not in RULE_RESERVED}
    return Rule(
        name=name, freq=freq, days=days,
        allow_stack=allow_stack, deadline_days=deadline_days,
        extras=extras,
    )


def _ensure_file(path):
    if not os.path.exists(path):
        open(path, "w").close()


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

def load_tasks(tasks_path):
    _ensure_file(tasks_path)
    tasks = []
    with open(tasks_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                d = _parse_line(line)
                if d.get("name"):
                    tasks.append(_dict_to_task(d))
    return tasks


def save_tasks(tasks_path, tasks):
    with open(tasks_path, "w", encoding="utf-8") as f:
        for task in tasks:
            f.write(_serialize_dict(_task_to_dict(task)) + "\n")


def append_task(tasks_path, task):
    _ensure_file(tasks_path)
    with open(tasks_path, "a", encoding="utf-8") as f:
        f.write(_serialize_dict(_task_to_dict(task)) + "\n")


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------

def load_rules(rules_path):
    _ensure_file(rules_path)
    rules = []
    with open(rules_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                d = _parse_line(line)
                if d.get("name") and d.get("freq"):
                    rules.append(_dict_to_rule(d))
    return rules


def save_rules(rules_path, rules):
    with open(rules_path, "w", encoding="utf-8") as f:
        for rule in rules:
            f.write(_serialize_dict(_rule_to_dict(rule)) + "\n")


def append_rule(rules_path, rule):
    _ensure_file(rules_path)
    with open(rules_path, "a", encoding="utf-8") as f:
        f.write(_serialize_dict(_rule_to_dict(rule)) + "\n")


# ---------------------------------------------------------------------------
# Run state
# ---------------------------------------------------------------------------

def load_state(state_path):
    _ensure_file(state_path)
    state = {}
    with open(state_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if "=" in line:
                key, _, value = line.partition("=")
                state[key.strip()] = value.strip()
    return state


def save_state(state_path, state):
    with open(state_path, "w", encoding="utf-8") as f:
        for key, value in state.items():
            f.write(f"{key}={value}\n")
