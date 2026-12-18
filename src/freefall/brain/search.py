"""Per-frame search guidance. Never synthesize or authorize an input event."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from urllib.parse import SplitResult, unquote_plus, urlsplit

from ..commands import Command, element_name
from ..decide.local import risky
from ..elements import ElementStore, ElementTable

_SEARCH = re.compile(r"\b(?:search|find|look up)\b", re.I)
_MAIL = re.compile(r"\bgmail\b", re.I)
_SEPARATE = re.compile(r"\b(?:new|another|separate|different)\s+(?:browser |gmail )?(?:tab|window|account)\b", re.I)


def mail_hint(task: str, table: ElementTable | None, front: str | None, *, started: bool) -> str:
    """Use only numeric ids from a unique pair of controls on the foreground Gmail page."""
    if not (_MAIL.search(task) and _SEARCH.search(task)) or _SEPARATE.search(task) or risky(task):
        return ""
    if not table or front != "Google Chrome" or table.app not in ("", front):
        return ""
    active = [dict(e, n=n) for n, e in table.elements.items() if e.get("enabled") is not False]
    if any(e.get("layer") in ("sheet", "dialog", "menu") for e in active):
        return ""
    if mail_location(table) is None:
        return ""
    controls = [e for e in active if element_name(e).casefold() == "search mail" and not e.get("layer")]
    fields = [e for e in controls if e["role"] in ("AXSearchField", "AXTextField", "AXComboBox")]
    buttons = [e for e in controls if e["role"] == "AXButton"]
    if len(fields) != 1 or len(buttons) != 1:
        return ""
    field, button = fields[0], buttons[0]
    if not (button["x"] < field["x"] and abs(field["y"] - button["y"]) <= max(field["h"], button["h"])):
        return ""
    common = (
        "Use the visible Gmail tab and account. Do not open a URL, new tab or message for this search. "
        "Verify results or an empty result before done. "
    )
    if started:
        return common + "Check what was already submitted. If loading, wait 800. Never repeat a submitted query."
    n = field["n"]
    replace = f"focus #{n}\npress cmd+a\n" if field.get("value") else ""
    return common + (
        "For a rolling time range use newer_than:Nd with the requested number of days (week = 7d). "
        "Use ordinary topic words, not has: or category: filters. Preserve quoted phrases. Use the element commands below in one turn. Replace QUERY with the search text. "
        "Submit with the Search mail button, never Return or a newline. Then end this turn.\n"
        f'{replace}type #{n} "QUERY"\npress #{button["n"]}'
    )


def simple_search(task: str, turn: int, feedback: list[str]) -> bool:
    """A short local first pass only. Keep the configured effort for retries and sensitive tasks."""
    return turn == 1 and not feedback and bool(_SEARCH.search(task)) and not risky(task)


def search_button(cmd: Command) -> str:
    """The element number may change between frames after a search."""
    if cmd.verb == "el_press":
        el = cmd.args.get("element", {})
        if el.get("role") == "AXButton" and (name := element_name(el).casefold()) in {"search", "search mail"}:
            return name
    return ""


def mail_location(table: ElementTable | None) -> SplitResult | None:
    """Read the browser location from a single Chrome address bar, never page text."""
    if not table or table.app not in ("", "Google Chrome"):
        return None
    bars = [
        e
        for e in table.elements.values()
        if e["role"] == "AXTextField" and element_name(e).casefold() == "address and search bar"
    ]
    if len(bars) != 1:
        return None
    url = bars[0].get("value", "")
    try:
        parsed = urlsplit(url if "://" in url else "https://" + url)
    except ValueError:
        return None
    if parsed.scheme != "https" or parsed.netloc != "mail.google.com" or not parsed.path.startswith("/mail/"):
        return None
    return parsed


def result_visible(before: SplitResult, current: ElementTable | None, expected: str = "") -> bool:
    """Wait for the same mailbox to show the query that is in the search field."""
    after = mail_location(current)
    if not after or after.path != before.path or not after.fragment.startswith("search/"):
        return False
    query = unquote_plus(after.fragment.removeprefix("search/")).strip()
    if not query or current is None or (expected and expected != query):
        return False
    fields = [
        e
        for e in current.elements.values()
        if e["role"] in ("AXSearchField", "AXTextField", "AXComboBox") and element_name(e).casefold() == "search mail"
    ]
    return len(fields) == 1 and fields[0].get("value", "").strip() == query


async def wait_for_results(
    before: SplitResult, store: ElementStore, stopped: Callable[[], bool], *, expected: str = "", timeout: float = 3.5
) -> bool:
    """Bound the wait even if the tab closes or Chrome stops reporting accessibility data."""
    try:
        async with asyncio.timeout(timeout):
            while not stopped():
                current = store.latest
                if result_visible(before, current, expected):
                    return True
                # Wake for a stop even while the app is idle.
                try:
                    async with asyncio.timeout(0.1):
                        await store.next_table(current)
                except TimeoutError:
                    continue
    except TimeoutError:
        pass
    return False


def pixel_hint(task: str, front: str | None, table: ElementTable | None = None) -> str:
    """Screenshot fallback. Do not invent a URL or assume the search field has focus."""
    if (
        front != "Google Chrome"
        or not (_MAIL.search(task) and _SEARCH.search(task))
        or _SEPARATE.search(task)
        or risky(task)
    ):
        return ""
    if table:
        if table.app not in ("", front) or any(e.get("layer") for e in table.elements.values()):
            return ""
        # A partial table is common while Chromium initializes. Never infer a
        # numbered button from its position alone or from a generic label.
        bars = [e for e in table.elements.values() if element_name(e).casefold() == "address and search bar"]
        if any(e.get("value") for e in bars) and not mail_location(table):
            return ""
    return (
        "If Gmail is visible, reuse that tab. First click inside Search mail, press cmd+a, wait 1600, then end the turn. "
        "After checking focus, type the query once. Use natural topic words and newer_than:Nd for rolling days. "
        "Click the magnifier on the left of Search mail. Do not use Return, newline or a URL. "
        "Wait for search results or an empty result before done. Do not open messages unless requested."
    )
