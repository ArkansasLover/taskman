"""
UI layer — Rich-powered terminal interface.
Calls TaskManager; never touches files or business logic directly.

Page model:
  Every command resolves to one of three pages: tasks, list, rules.
  Each page function clears the screen before rendering.
  Mid-command prompts never clear — the screen only wipes at the final page.
"""

import os
import sys
from typing import Optional
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box
from rich.prompt import Prompt

from core.manager import TaskManager, StackedTask, parse_deadline, parse_weekdays
from storage.models import Task

console = Console()

HELP_TEXT = """
[bold cyan]Commands[/bold cyan]  [dim](shorthand in brackets)[/dim]

  [yellow]tasks[/yellow]  [dim](t)[/dim]             Compact view: Today + Upcoming
  [yellow]list[/yellow]   [dim](l)[/dim]             Full task list
  [yellow]add[/yellow]    [dim](a)[/dim]   [dim]<name>[/dim]    Add a task  — name optional, will prompt if omitted
  [yellow]done[/yellow]   [dim](d)[/dim]   [dim]<n>[/dim]       Complete one instance of task #n
  [yellow]done all[/yellow] [dim](da)[/dim] [dim]<n>[/dim]      Complete ALL instances of task #n
  [yellow]edit[/yellow]   [dim](e)[/dim]   [dim]<n>[/dim]       Edit task #n

  [yellow]rules[/yellow]  [dim](r)[/dim]             List repeating rules
  [yellow]addrule[/yellow]  [dim](ar)[/dim] [dim]<name>[/dim]   Add a rule  — name optional
  [yellow]editrule[/yellow] [dim](er)[/dim] [dim]<n>[/dim]      Edit rule #n
  [yellow]removerule[/yellow] [dim](rr)[/dim] [dim]<n>[/dim]    Remove rule #n

  [yellow]help[/yellow]   [dim](h)[/dim]             Show this help
  [yellow]quit[/yellow]   [dim](q)[/dim]             Exit

[dim]Deadline: "+3" (3 days from now), "YYYY-MM-DD", or blank[/dim]
"""

# ---------------------------------------------------------------------------
# Aliases — maps every recognised token to a canonical command name
# ---------------------------------------------------------------------------

ALIASES = {
    "t":           "tasks",
    "tasks":       "tasks",
    "l":           "list",
    "list":        "list",
    "a":           "add",
    "add":         "add",
    "d":           "done",
    "done":        "done",
    "da":          "done all",
    "e":           "edit",
    "edit":        "edit",
    "edittask":    "edit",
    "p":           "prioritize",
    "prioritize":  "prioritize",
    "r":           "rules",
    "rules":       "rules",
    "ar":          "addrule",
    "addrule":     "addrule",
    "er":          "editrule",
    "editrule":    "editrule",
    "rr":          "removerule",
    "removerule":  "removerule",
    "reload":      "reload",
    "h":           "help",
    "help":        "help",
    "q":           "quit",
    "quit":        "quit",
    "exit":        "quit",
}


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

def _clear():
    os.system("cls" if os.name == "nt" else "clear")


def _header():
    console.print(Panel(
        "[bold cyan]Task Manager[/bold cyan]  [dim]type help for commands[/dim]",
        border_style="cyan",
        padding=(0, 2),
    ))


def _deadline_display(stacked: StackedTask) -> Text:
    if not stacked.deadline:
        return Text("", style="dim")
    days = stacked.days_until_due()
    if days is None:
        return Text("", style="dim")
    if days < 0:
        return Text(f"overdue ({stacked.deadline})", style="bold red")
    if days == 0:
        return Text("today", style="bold yellow")
    if days == 1:
        return Text("tomorrow", style="yellow")
    if days <= 7:
        return Text(f"in {days}d  ({stacked.deadline})", style="yellow")
    return Text(stacked.deadline, style="green")


def _render_task_table(tasks: list, index_offset: int = 0) -> None:
    if not tasks:
        console.print("[dim]  None[/dim]")
        return

    table = Table(
        show_header=True,
        header_style="bold cyan",
        box=box.SIMPLE_HEAVY,
        pad_edge=False,
        show_edge=False,
    )
    table.add_column("#",    style="dim", width=4, justify="right")
    table.add_column("Task", style="bold white", min_width=28)
    table.add_column("Due",  min_width=24)

    for i, task in enumerate(tasks, start=1 + index_offset):
        name_text = Text()
        if task.count > 1:
            name_text.append(f"{task.count}x  ", style="bold magenta")
        name_text.append(task.name)
        table.add_row(str(i), name_text, _deadline_display(task))

    console.print(table)


def _render_task_table_indexed(tasks: list, global_index: dict) -> None:
    """Render tasks using a pre-computed global index map."""
    if not tasks:
        console.print("[dim]  None[/dim]")
        return

    table = Table(
        show_header=True,
        header_style="bold cyan",
        box=box.SIMPLE_HEAVY,
        pad_edge=False,
        show_edge=False,
    )
    table.add_column("#",    style="dim", width=4, justify="right")
    table.add_column("Task", style="bold white", min_width=28)
    table.add_column("Due",  min_width=24)

    for task in tasks:
        key = Task(name=task.name, deadline=task.deadline).identity_key()
        i = global_index.get(key, "?")
        name_text = Text()
        if task.count > 1:
            name_text.append(f"{task.count}x  ", style="bold magenta")
        name_text.append(task.name)
        table.add_row(str(i), name_text, _deadline_display(task))

    console.print(table)


def _render_rules_table(rules: list) -> None:
    if not rules:
        console.print(Panel("[dim]No repeating rules set up yet.[/dim]", border_style="dim"))
        return

    table = Table(
        show_header=True,
        header_style="bold cyan",
        box=box.SIMPLE_HEAVY,
        pad_edge=False,
        show_edge=False,
    )
    table.add_column("#",         style="dim",        width=4,  justify="right")
    table.add_column("Task Name", style="bold white", min_width=22)
    table.add_column("Frequency", width=10)
    table.add_column("Day(s)",    min_width=16)
    table.add_column("Stack",     width=6,  justify="center")
    table.add_column("Due in",    width=8)

    for i, rule in enumerate(rules, start=1):
        days_display     = ", ".join(d.capitalize() for d in rule.days) if rule.days else "—"
        stack_display    = Text("y", style="dim") if rule.allow_stack else Text("n", style="yellow")
        deadline_display = Text(f"+{rule.deadline_days}d", style="cyan") if rule.deadline_days is not None else Text("—", style="dim")
        table.add_row(str(i), rule.name, rule.freq.capitalize(), days_display, stack_display, deadline_display)

    console.print(table)


# ---------------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------------

def _prompt_deadline(prompt_text="Deadline", default: str = "") -> Optional[str]:
    """Prompt for a deadline with retry. Shows current value as default if editing."""
    hint = "(+days, YYYY-MM-DD, or blank)"
    default_display = default or ""
    while True:
        raw = Prompt.ask(
            f"[cyan]{prompt_text}[/cyan] [dim]{hint}[/dim]",
            default=default_display
        ).strip()
        if not raw:
            return None
        try:
            return parse_deadline(raw)
        except (ValueError, OverflowError) as e:
            console.print(f"[red]Invalid date: {e}. Try again or leave blank.[/red]")


def _prompt_weekdays(default_days: list = None) -> list:
    """Prompt for weekday(s) with retry. Shows current value as default if editing."""
    from datetime import date as _date
    tomorrow_name = ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"][
        _date.fromordinal(_date.today().toordinal() + 1).weekday()
    ]
    default_str = ",".join(default_days) if default_days else tomorrow_name
    while True:
        raw = Prompt.ask(
            f"[cyan]Day(s) of week[/cyan] [dim](e.g. mon,wed  or  1,3)[/dim]",
            default=default_str
        ).strip()
        try:
            return parse_weekdays(raw)
        except ValueError as e:
            console.print(f"[red]{e}. Try again.[/red]")


def _prompt_month_days(default_days: list = None) -> list:
    """Prompt for month day(s) with retry."""
    default_str = ",".join(default_days) if default_days else ""
    while True:
        raw = Prompt.ask(
            "[cyan]Day(s) of month[/cyan] [dim](e.g. 1 or 1,15)[/dim]",
            default=default_str
        ).strip()
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        try:
            days = [str(int(p)) for p in parts if 1 <= int(p) <= 28]
            if days:
                return days
            console.print("[red]Enter day numbers between 1 and 28.[/red]")
        except ValueError:
            console.print("[red]Enter numbers only, e.g. 1 or 1,15.[/red]")


def _prompt_rule_fields(
    default_name: str = "",
    default_freq: str = "",
    default_days: list = None,
    default_allow_stack: bool = True,
    default_deadline_days: Optional[int] = None,
):
    """
    Shared prompts for add/edit rule.
    Returns (name, freq, days, allow_stack, deadline_days).
    Existing values shown as defaults when editing.
    """
    name = Prompt.ask("[cyan]Task name[/cyan]", default=default_name).strip()
    if not name:
        return None, None, None, None, None

    freq = Prompt.ask(
        "[cyan]Frequency[/cyan]",
        choices=["daily", "weekly", "monthly"],
        default=default_freq or "daily",
    ).strip()

    days = []
    if freq == "weekly":
        days = _prompt_weekdays(default_days=default_days)
    elif freq == "monthly":
        days = _prompt_month_days(default_days=default_days)

    # Stacking
    stack_default = "y" if default_allow_stack else "n"
    stack_raw = Prompt.ask(
        "[cyan]Allow stacking?[/cyan] [dim](y = add even if task already exists)[/dim]",
        default=stack_default,
    ).strip().lower()
    allow_stack = stack_raw != "n"

    # Deadline days
    deadline_days = None
    dd_default = str(default_deadline_days) if default_deadline_days is not None else ""
    while True:
        dd_raw = Prompt.ask(
            "[cyan]Deadline period[/cyan] [dim](days after fire date, or blank for none)[/dim]",
            default=dd_default,
        ).strip()
        if not dd_raw:
            deadline_days = None
            break
        try:
            deadline_days = int(dd_raw)
            if deadline_days < 0:
                console.print("[red]Must be 0 or greater.[/red]")
                continue
            break
        except ValueError:
            console.print("[red]Enter a number or leave blank.[/red]")

    return name, freq, days, allow_stack, deadline_days


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def page_tasks(manager: TaskManager, notice: str = "") -> None:
    _clear()
    _header()
    if notice:
        console.print(f"[green]{notice}[/green]")

    # Use the full stacked list as the index source of truth
    all_tasks = manager.get_stacked_tasks()
    today_tasks, upcoming_tasks = manager.get_summary()

    # Build a lookup from identity_key -> global index (1-based)
    global_index = {
        Task(name=t.name, deadline=t.deadline).identity_key(): i
        for i, t in enumerate(all_tasks, start=1)
    }

    console.print()
    console.rule("[bold cyan]Today[/bold cyan]")
    if today_tasks:
        _render_task_table_indexed(today_tasks, global_index)
    else:
        console.print("[dim]  Nothing due today.[/dim]")

    if upcoming_tasks:
        console.print()
        console.rule("[bold cyan]Upcoming[/bold cyan]")
        _render_task_table_indexed(upcoming_tasks, global_index)


def page_list(manager: TaskManager, notice: str = "") -> None:
    _clear()
    _header()
    if notice:
        console.print(f"[green]{notice}[/green]")

    tasks = manager.get_stacked_tasks()
    console.print()
    console.rule("[bold cyan]All Tasks[/bold cyan]")
    _render_task_table(tasks)


def page_rules(manager: TaskManager, notice: str = "") -> None:
    _clear()
    _header()
    if notice:
        console.print(f"[green]{notice}[/green]")

    rules = manager.get_rules()
    console.print()
    console.rule("[bold cyan]Repeating Rules[/bold cyan]")
    _render_rules_table(rules)


# ---------------------------------------------------------------------------
# Command handlers
# ---------------------------------------------------------------------------

def cmd_add(manager: TaskManager, inline_name: str = "") -> str:
    console.print()
    name = inline_name or Prompt.ask("[cyan]Task name[/cyan]").strip()
    if not name:
        return ""
    deadline = _prompt_deadline()
    task = manager.add_task(name, deadline=deadline)
    due_str = f" (due {task.deadline})" if task.deadline else ""
    return f"Added: {task.name}{due_str}"


def cmd_edit(manager: TaskManager, args: list) -> str:
    """Edit task — prompts pre-filled with current values."""
    if not args:
        console.print("[red]Usage: edit <n>[/red]")
        return ""
    try:
        n = int(args[0])
    except ValueError:
        console.print("[red]Please provide a task number, e.g. edit 2[/red]")
        return ""

    stacked = manager.get_stacked_tasks()
    if n < 1 or n > len(stacked):
        console.print(f"[red]No task at index {n}.[/red]")
        return ""

    current = stacked[n - 1]
    console.print(f"\n[dim]Editing task #{n} — press Enter to keep current value[/dim]")

    new_name = Prompt.ask("[cyan]Task name[/cyan]", default=current.name).strip()
    if not new_name:
        new_name = current.name

    new_deadline = _prompt_deadline(default=current.deadline or "")

    old, count = manager.edit_task(n, new_name, new_deadline)
    if old is None:
        return ""
    due_str = f" (due {new_deadline})" if new_deadline else ""
    return f"Updated: {new_name}{due_str}"


def cmd_done(manager: TaskManager, args: list) -> str:
    complete_all = False
    index_arg = None

    if len(args) >= 2 and args[0].lower() == "all":
        complete_all = True
        index_arg = args[1]
    elif len(args) == 1:
        index_arg = args[0]
    else:
        console.print("[red]Usage: done <n>  or  done all <n>[/red]")
        return ""

    try:
        n = int(index_arg)
    except ValueError:
        console.print("[red]Please provide a task number, e.g. done 2[/red]")
        return ""

    if complete_all:
        removed = manager.complete_all(n)
        if removed == 0:
            console.print(f"[red]No task at index {n}.[/red]")
            return ""
        return f"Completed all {removed} instance(s)."
    else:
        task = manager.complete_task(n)
        if task is None:
            console.print(f"[red]No task at index {n}.[/red]")
            return ""
        return f"Completed: {task.name}"


def cmd_addrule(manager: TaskManager, inline_name: str = "") -> str:
    console.print()
    name, freq, days, allow_stack, deadline_days = _prompt_rule_fields(default_name=inline_name)
    if not name:
        return ""
    rule = manager.add_rule(name, freq=freq, days=days, allow_stack=allow_stack, deadline_days=deadline_days)
    days_str = ", ".join(d.capitalize() for d in rule.days) if rule.days else "every day"
    return f"Rule added: {rule.name} — {rule.freq} on {days_str}"


def cmd_editrule(manager: TaskManager, args: list) -> str:
    """Edit rule — prompts pre-filled with current values."""
    if not args:
        console.print("[red]Usage: editrule <n>[/red]")
        return ""
    try:
        n = int(args[0])
    except ValueError:
        console.print("[red]Please provide a rule number, e.g. editrule 2[/red]")
        return ""

    rules = manager.get_rules()
    if n < 1 or n > len(rules):
        console.print(f"[red]No rule at index {n}.[/red]")
        return ""

    current = rules[n - 1]
    console.print(f"\n[dim]Editing rule #{n} — press Enter to keep current value[/dim]")

    name, freq, days, allow_stack, deadline_days = _prompt_rule_fields(
        default_name=current.name,
        default_freq=current.freq,
        default_days=current.days,
        default_allow_stack=current.allow_stack,
        default_deadline_days=current.deadline_days,
    )
    if not name:
        return ""

    manager.edit_rule(n, name, freq, days, new_allow_stack=allow_stack, new_deadline_days=deadline_days)
    days_str = ", ".join(d.capitalize() for d in days) if days else "every day"
    return f"Rule updated: {name} — {freq} on {days_str}"


def cmd_removerule(manager: TaskManager, args: list) -> str:
    if not args:
        console.print("[red]Usage: removerule <n>[/red]")
        return ""
    try:
        n = int(args[0])
    except ValueError:
        console.print("[red]Please provide a rule number, e.g. removerule 2[/red]")
        return ""

    rule = manager.remove_rule(n)
    if rule is None:
        console.print(f"[red]No rule at index {n}.[/red]")
        return ""
    return f"Removed rule: {rule.name}"


def cmd_prioritize(manager: TaskManager, args: list) -> str:
    if not args:
        console.print("[red]Usage: p <n>  or  p <n> <position>[/red]")
        return ""
    try:
        n = int(args[0])
    except ValueError:
        console.print("[red]Please provide a task number, e.g. p 3[/red]")
        return ""

    target_pos = 1
    if len(args) >= 2:
        try:
            target_pos = max(1, int(args[1]))
        except ValueError:
            console.print("[red]Position must be a number.[/red]")
            return ""

    name = manager.prioritize_task(n, target_pos)
    if name is None:
        console.print(f"[red]No task at index {n}.[/red]")
        return ""
    pos_str = f"to position {target_pos}" if target_pos > 1 else "to top"
    return f"Moved '{name}' {pos_str}"


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def run(manager: TaskManager) -> None:
    injected = manager.startup()
    notice = "  ".join(injected) if injected else ""
    page_tasks(manager, notice=notice)

    while True:
        try:
            console.print()
            raw = Prompt.ask("[bold cyan]>[/bold cyan]").strip()
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Goodbye.[/dim]")
            sys.exit(0)

        if not raw:
            continue

        parts = raw.split()
        token = parts[0].lower()
        args  = parts[1:]

        # Resolve alias — "da" becomes "done all", so we re-split
        command = ALIASES.get(token)
        if command is None:
            console.print(f"[red]Unknown command:[/red] {token}. Type [yellow]help[/yellow] for options.")
            continue

        # "done all" alias injects "all" before the args
        if command == "done all":
            command = "done"
            args = ["all"] + args

        # Inline name: "add Buy milk" or "ar Piano Practice"
        inline_name = " ".join(args) if command in ("add", "addrule") else ""
        if inline_name:
            args = []

        # ------------------------------------------------------------------
        # Route to page
        # ------------------------------------------------------------------

        if command == "quit":
            _clear()
            console.print("[dim]Goodbye.[/dim]")
            sys.exit(0)

        elif command == "help":
            console.print(HELP_TEXT)

        elif command == "tasks":
            page_tasks(manager)

        elif command == "list":
            page_list(manager)

        elif command == "add":
            notice = cmd_add(manager, inline_name=inline_name)
            page_tasks(manager, notice=notice)

        elif command == "edit":
            notice = cmd_edit(manager, args)
            page_tasks(manager, notice=notice)

        elif command == "done":
            notice = cmd_done(manager, args)
            page_tasks(manager, notice=notice)

        elif command == "reload":
            try:
                injected = manager.startup()
                notice = "  ".join(injected) if injected else "Reloaded."
                page_tasks(manager, notice=notice)
            except Exception as e:
                console.print(f"[red]Reload error: {e}[/red]")

        elif command == "prioritize":
            notice = cmd_prioritize(manager, args)
            page_tasks(manager, notice=notice)

        elif command == "rules":
            page_rules(manager)

        elif command == "addrule":
            notice = cmd_addrule(manager, inline_name=inline_name)
            page_rules(manager, notice=notice)

        elif command == "editrule":
            notice = cmd_editrule(manager, args)
            page_rules(manager, notice=notice)

        elif command == "removerule":
            notice = cmd_removerule(manager, args)
            page_rules(manager, notice=notice)
