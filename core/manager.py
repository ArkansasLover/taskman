"""
Core layer — business logic for the task manager.

No knowledge of files or UI. Storage functions are injected via constructor.
"""

from datetime import date, timedelta
from typing import Callable, Optional
from storage.models import Task, Rule

LoadTasksFn   = Callable[[], list]
SaveTasksFn   = Callable[[list], None]
AppendTaskFn  = Callable[[Task], None]
LoadRulesFn   = Callable[[], list]
SaveRulesFn   = Callable[[list], None]
AppendRuleFn  = Callable[[Rule], None]
LoadStateFn   = Callable[[], dict]
SaveStateFn   = Callable[[dict], None]

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
WEEKDAY_ABBREVS = {
    "mon": "monday", "tue": "tuesday", "wed": "wednesday",
    "thu": "thursday", "fri": "friday", "sat": "saturday", "sun": "sunday",
    "1": "monday", "2": "tuesday", "3": "wednesday",
    "4": "thursday", "5": "friday", "6": "saturday", "7": "sunday",
}


# ---------------------------------------------------------------------------
# Date / weekday parsing
# ---------------------------------------------------------------------------

def parse_deadline(raw):
    """
    Parse a flexible deadline string into a YYYY-MM-DD string, or raise ValueError.
    Supported: +N or plain N (days from now), YYYY-MM-DD
    """
    raw = raw.strip().lower()
    today = date.today()

    if raw.lstrip("+").isdigit():
        n = int(raw.lstrip("+"))
        if n < 0:
            raise ValueError("Number of days cannot be negative")
        return (today + timedelta(days=n)).isoformat()

    d = date.fromisoformat(raw)
    return d.isoformat()


def parse_weekdays(raw):
    """
    Parse a flexible weekday input into a list of canonical weekday names.
    Accepts: "monday", "mon", "1", "monday, wednesday", "mon,wed", "1,3"
    """
    parts = [p.strip().lower() for p in raw.replace(" ", ",").split(",") if p.strip()]
    result = []
    for p in parts:
        if p in WEEKDAYS:
            result.append(p)
        elif p in WEEKDAY_ABBREVS:
            result.append(WEEKDAY_ABBREVS[p])
        else:
            raise ValueError(f"Unrecognised day: '{p}'")
    return list(dict.fromkeys(result))  # deduplicate, preserve order


# ---------------------------------------------------------------------------
# Stacked task view model
# ---------------------------------------------------------------------------

class StackedTask:
    def __init__(self, task, count=1):
        self.name     = task.name
        self.deadline = task.deadline
        self.extras   = task.extras
        self.count    = count

    def is_overdue(self):
        if not self.deadline:
            return False
        return date.fromisoformat(self.deadline) < date.today()

    def days_until_due(self):
        if not self.deadline:
            return None
        return (date.fromisoformat(self.deadline) - date.today()).days

    def is_today(self):
        if not self.deadline:
            return False
        return self.days_until_due() <= 0


# ---------------------------------------------------------------------------
# TaskManager
# ---------------------------------------------------------------------------

class TaskManager:

    def __init__(
        self,
        load_tasks,
        save_tasks,
        append_task,
        load_rules,
        save_rules,
        append_rule,
        load_state,
        save_state,
    ):
        self._load_tasks  = load_tasks
        self._save_tasks  = save_tasks
        self._append_task = append_task
        self._load_rules  = load_rules
        self._save_rules  = save_rules
        self._append_rule = append_rule
        self._load_state  = load_state
        self._save_state  = save_state

    # -----------------------------------------------------------------------
    # Startup
    # -----------------------------------------------------------------------

    def startup(self):
        """
        Apply any due repeating rules, adding one task per missed occurrence.
        Returns list of human-readable messages about what was injected.
        """
        messages = []
        rules    = self._load_rules()
        state    = self._load_state()
        today    = date.today()

        for rule in rules:
            fire_entries = self._get_missed_fire_dates(rule, state, today)
            if not fire_entries:
                continue

            added = 0
            for fire_date, state_key in fire_entries:
                if not rule.allow_stack:
                    existing = self._load_tasks()
                    if any(t.name.strip().lower() == rule.name.strip().lower() for t in existing):
                        state[state_key] = today.isoformat()
                        continue

                deadline = None
                if rule.deadline_days is not None:
                    deadline = (fire_date + timedelta(days=rule.deadline_days)).isoformat()

                task = Task(name=rule.name, deadline=deadline, extras=dict(rule.extras))
                self._append_task(task)
                state[state_key] = today.isoformat()
                added += 1

            if added > 0:
                label = f"x{added} " if added > 1 else ""
                messages.append(f"Auto-added {label}{rule.name}")

        self._save_state(state)
        return messages

    # -----------------------------------------------------------------------
    # Task operations
    # -----------------------------------------------------------------------

    def get_stacked_tasks(self):
        tasks  = self._load_tasks()
        counts = {}
        first  = {}

        for task in tasks:
            key = task.identity_key()
            counts[key] = counts.get(key, 0) + 1
            if key not in first:
                first[key] = task

        stacked = [StackedTask(first[k], count=counts[k]) for k in first]

        def sort_key(s):
            if s.deadline:
                return (0, date.fromisoformat(s.deadline))
            return (1, date.max)

        stacked.sort(key=sort_key)
        return stacked

    def get_summary(self):
        all_tasks      = self.get_stacked_tasks()
        today_tasks    = [t for t in all_tasks if not t.deadline or t.is_today()]
        upcoming_tasks = [t for t in all_tasks if t.deadline and not t.is_today()][:3]
        return today_tasks, upcoming_tasks

    def add_task(self, name, deadline=None, **extras):
        task = Task(name=name.strip(), deadline=deadline, extras=extras)
        self._append_task(task)
        return task

    def complete_task(self, stacked_index):
        stacked = self.get_stacked_tasks()
        if stacked_index < 1 or stacked_index > len(stacked):
            return None

        target     = stacked[stacked_index - 1]
        target_key = Task(name=target.name, deadline=target.deadline).identity_key()
        tasks      = self._load_tasks()

        for i, task in enumerate(tasks):
            if task.identity_key() == target_key:
                tasks.pop(i)
                self._save_tasks(tasks)
                return task

        return None

    def complete_all(self, stacked_index):
        stacked = self.get_stacked_tasks()
        if stacked_index < 1 or stacked_index > len(stacked):
            return 0

        target     = stacked[stacked_index - 1]
        target_key = Task(name=target.name, deadline=target.deadline).identity_key()
        tasks      = self._load_tasks()
        before     = len(tasks)
        tasks      = [t for t in tasks if t.identity_key() != target_key]
        self._save_tasks(tasks)
        return before - len(tasks)

    def prioritize_task(self, stacked_index, target_position=1):
        stacked = self.get_stacked_tasks()
        if stacked_index < 1 or stacked_index > len(stacked):
            return None

        target     = stacked[stacked_index - 1]
        target_key = Task(name=target.name, deadline=target.deadline).identity_key()
        tasks      = self._load_tasks()

        moving = [t for t in tasks if t.identity_key() == target_key]
        rest   = [t for t in tasks if t.identity_key() != target_key]

        clamped = max(1, min(target_position, len(stacked)))

        if clamped == 1:
            insert_at = 0
        else:
            seen_keys    = []
            insert_at    = 0
            stacked_count = 0
            for i, t in enumerate(rest):
                k = t.identity_key()
                if k not in seen_keys:
                    seen_keys.append(k)
                    stacked_count += 1
                if stacked_count >= clamped - 1:
                    insert_at = i + 1
                    break
            else:
                insert_at = len(rest)

        new_tasks = rest[:insert_at] + moving + rest[insert_at:]
        self._save_tasks(new_tasks)
        return target.name

    # -----------------------------------------------------------------------
    # Rule operations
    # -----------------------------------------------------------------------

    def get_rules(self):
        return self._load_rules()

    def add_rule(self, name, freq, days=None, allow_stack=True, deadline_days=None, **extras):
        """
        Create a rule and immediately record today as its last-fired date for
        all its days. This prevents past occurrences in the current period from
        being treated as missed when startup() runs.
        """
        rule = Rule(
            name=name.strip(), freq=freq.strip(), days=days or [],
            allow_stack=allow_stack, deadline_days=deadline_days,
            extras=extras,
        )
        self._append_rule(rule)

        # Mark all day-slots as fired today so the rule only triggers
        # on its NEXT genuine occurrence, not immediately
        state = self._load_state()
        today = date.today().isoformat()
        if freq == "weekly":
            for day in (days or []):
                state[self._state_key_for_day(rule, day)] = today
        elif freq == "monthly":
            for day in (days or []):
                state[self._state_key_for_day(rule, day)] = today
        else:
            state[rule.identity_key()] = today
        self._save_state(state)

        return rule

    def remove_rule(self, rule_index):
        rules = self._load_rules()
        if rule_index < 1 or rule_index > len(rules):
            return None
        removed = rules.pop(rule_index - 1)
        self._save_rules(rules)

        # Clean up all state keys for this rule (including per-day keys)
        state = self._load_state()
        prefix = removed.identity_key()
        keys_to_remove = [k for k in state if k == prefix or k.startswith(prefix + ":")]
        for k in keys_to_remove:
            del state[k]
        if keys_to_remove:
            self._save_state(state)

        return removed

    # -----------------------------------------------------------------------
    # Edit operations
    # -----------------------------------------------------------------------

    def edit_task(self, stacked_index, new_name, new_deadline):
        stacked = self.get_stacked_tasks()
        if stacked_index < 1 or stacked_index > len(stacked):
            return None, 0

        target  = stacked[stacked_index - 1]
        old_key = Task(name=target.name, deadline=target.deadline).identity_key()
        tasks   = self._load_tasks()
        count   = 0

        for task in tasks:
            if task.identity_key() == old_key:
                task.name     = new_name.strip()
                task.deadline = new_deadline
                count += 1

        self._save_tasks(tasks)
        return target, count

    def edit_rule(self, rule_index, new_name, new_freq, new_days,
                  new_allow_stack=True, new_deadline_days=None):
        rules = self._load_rules()
        if rule_index < 1 or rule_index > len(rules):
            return None

        old_rule = rules[rule_index - 1]
        old_key  = old_rule.identity_key()

        new_rule = Rule(
            name=new_name.strip(),
            freq=new_freq.strip(),
            days=new_days,
            allow_stack=new_allow_stack,
            deadline_days=new_deadline_days,
            extras=dict(old_rule.extras),
        )
        rules[rule_index - 1] = new_rule
        self._save_rules(rules)

        # Migrate all state keys (including per-day) to the new identity
        state    = self._load_state()
        old_base = old_key
        new_base = new_rule.identity_key()
        migrated = {}
        for k, v in state.items():
            if k == old_base:
                migrated[new_base] = v
            elif k.startswith(old_base + ":"):
                suffix = k[len(old_base):]
                migrated[new_base + suffix] = v
            else:
                migrated[k] = v
        self._save_state(migrated)

        return old_rule

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _state_key_for_day(self, rule, day_name=None):
        base = rule.identity_key()
        return f"{base}:{day_name}" if day_name else base

    def _get_missed_fire_dates(self, rule, state, today):
        """
        Returns a list of (fire_date, state_key) tuples for every occurrence
        that should have fired but hasn't been recorded yet.

        For weekly rules, walks back through ALL missed weeks (not just the
        most recent) so stacking works correctly after long absences.
        """
        if rule.freq == "daily":
            key      = rule.identity_key()
            last_str = state.get(key)
            last     = date.fromisoformat(last_str) if last_str else None
            if last is None:
                return [(today, key)]
            return [(last + timedelta(days=i), key)
                    for i in range(1, (today - last).days + 1)]

        if rule.freq == "weekly":
            if not rule.days:
                return []
            results = []
            for day_name in rule.days:
                key       = self._state_key_for_day(rule, day_name)
                last_str  = state.get(key)
                last      = date.fromisoformat(last_str) if last_str else None
                target_wd = WEEKDAYS.index(day_name.lower())

                # Find the most recent occurrence of this weekday (including today)
                most_recent = today - timedelta(days=(today.weekday() - target_wd) % 7)

                if last is None:
                    # Only fire once on first ever load — don't backfill before the rule existed
                    results.append((most_recent, key))
                    continue

                # Walk back from most_recent, collecting every missed weekly occurrence
                check = most_recent
                while check > last:
                    results.append((check, key))
                    check -= timedelta(weeks=1)

            return results

        if rule.freq == "monthly":
            if not rule.days:
                return []
            results = []
            for day_str in rule.days:
                key        = self._state_key_for_day(rule, day_str)
                last_str   = state.get(key)
                last       = date.fromisoformat(last_str) if last_str else None
                target_day = int(day_str)
                if today.day == target_day:
                    month_start = today.replace(day=1)
                    if last is None or last < month_start:
                        results.append((today, key))
            return results

        return []
