"""
Data models for tasks and rules.
Designed to be simple and flat for text storage, but extensible via `extras`.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Task:
    name: str
    deadline: Optional[str] = None          # ISO date string: "YYYY-MM-DD"
    extras: dict = field(default_factory=dict)

    def identity_key(self) -> str:
        """
        Two tasks are stackable if they share a name and deadline.
        Different deadline = different task.
        """
        return f"{self.name.strip().lower()}|{self.deadline or ''}"


@dataclass
class Rule:
    name: str
    freq: str                                   # "daily", "weekly", "monthly"
    days: list = field(default_factory=list)    # weekday names or month day numbers
    allow_stack: bool = True                    # if False, skip if a same-name task already exists
    deadline_days: Optional[int] = None         # if set, generated tasks get a deadline this many
                                                # days after the date the task was *supposed* to fire
    extras: dict = field(default_factory=dict)

    def identity_key(self) -> str:
        days_part = ",".join(sorted(self.days))
        return f"{self.name.strip().lower()}|{self.freq}|{days_part}"
