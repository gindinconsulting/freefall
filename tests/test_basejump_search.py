"""Basejump: a search stays in the visible tab and all commands still pass the gate."""

import asyncio

import pytest

from freefall import instant
from freefall.brain.search import mail_hint, simple_search
from freefall.config import Config, ConfigError, load_config
from freefall.providers.fake import FakeProvider
from freefall.providers.openai_compatible import create
from test_elements import FIELD, RESULT, SEARCH, client, payload, table
from test_empty_plan import END, plan
from test_server import frame, send, until

BAR = dict(FIELD, n=12, title="Address and search bar", value="https://mail.google.com/mail/u/1/#inbox")
MAIL = dict(FIELD, role="AXComboBox", title="Search mail", n=8, x=40)
BUTTON = dict(SEARCH, title="Search mail", n=14, x=4)
TASK = "Search Gmail for a receipt in the last week"


@pytest.mark.parametrize("role", ["AXComboBox", "AXTextField", "AXSearchField"])
def test_search_from_visible_controls(role):
    t = table(BAR, dict(MAIL, role=role, value="inbox"), BUTTON)
    text = mail_hint(TASK, t, "Google Chrome", started=False)
    assert 'focus #8\npress cmd+a\ntype #8 "QUERY"\npress #14' in text
    assert "never repeat" in mail_hint(TASK, t, "Google Chrome", started=True).lower()
    assert "focus #" not in mail_hint(TASK, table(BAR, MAIL, BUTTON), "Google Chrome", started=False)


@pytest.mark.parametrize(
    "els",
    [
        (BAR, MAIL),
        (BAR, MAIL, dict(BUTTON, enabled=False)),
        (BAR, MAIL, dict(BUTTON, title="Send")),
        (BAR, MAIL, BUTTON, dict(BUTTON, n=77)),
        (BAR, MAIL, BUTTON, dict(RESULT, layer="dialog")),
        (dict(BAR, value="https://mail.google.com.example.org/mail/u/1"), MAIL, BUTTON),
        (dict(BAR, value="https://mail.google.com@elsewhere.invalid/mail/u/1"), MAIL, BUTTON),
        (dict(BAR, value="https://[invalid/mail/"), MAIL, BUTTON),
        (dict(BAR, value="http://mail.google.com/mail/u/1"), MAIL, BUTTON),
    ],
)
def test_no_hint_when_uncertain(els):
    assert not mail_hint(TASK, table(*els), "Google Chrome", started=False)


def test_no_hint_on_another_app_or_explicit_new_tab():
    t = table(BAR, MAIL, BUTTON)
    for request in [TASK + " in a new tab", "Search Gmail and delete all results", "Find photos"]:
        assert not mail_hint(request, t, "Google Chrome", started=False)
    assert not mail_hint(TASK, t, "Slack", started=False)
    t.app = "Other"
    assert not mail_hint(TASK, t, "Google Chrome", started=False)


def test_effort_is_local_explicit_and_bounded():
    cfg = Config(reasoning_effort="xhigh")
    cfg.base_urls["openai-compatible"] = "http://127.0.0.1:8000/v1"
    assert not create("test", cfg).adaptive_reasoning
    cfg.adaptive_reasoning = True
    p = create("test", cfg)
    assert p.adaptive_reasoning and simple_search(TASK, 1, [])
    assert p.payload([], [], 600, effort="low")["reasoning_effort"] == "low"
    assert p.payload([], [], 600)["reasoning_effort"] == "xhigh"
    assert not simple_search(TASK, 2, [])
    assert not simple_search(TASK, 1, ["retry"])
    assert not simple_search("Find and delete these messages", 1, [])
    cfg.base_urls["openai-compatible"] = "https://example.invalid/v1"
    assert not create("test", cfg).adaptive_reasoning
    cfg.base_urls["openai-compatible"] = "http://localhost:8000/v1"
    cfg.reasoning_effort = "none"
    assert not create("test", cfg).adaptive_reasoning
    with pytest.raises(ConfigError):
        load_config(overrides={"settle_quiet_s": 90})


def test_reasoning_hit_limit_does_not_replay_or_leak(monkeypatch):
    chunk = 'data: {"choices":[{"delta":{"reasoning_content":"private"},"finish_reason":"length"}]}\n\n'
    result = plan(monkeypatch, chunk + END)
    assert result.status == "error" and "token limit" in result.error and "private" not in result.error


def test_duplicate_button_with_a_new_number_is_skipped(monkeypatch):
    # Same search button, different number in the next frame.
    planner = FakeProvider(script=['type #1 "sample"\npress #2\n', 'press #6\ndone "searched"\n'])
    monkeypatch.setattr("freefall.server.session.get_provider", lambda *_: planner)

    async def run():
        async with client(decider="fake") as (ws, s):
            await send(ws, "ax.elements", **payload(FIELD, SEARCH, RESULT))
            await asyncio.sleep(0.05)
            await send(ws, "input.text.append", text="search for sample")
            for line in ['type #1 "sample"', "press #2", 'done "searched"']:
                c = (await until(ws, "computer.commands"))["cmds"][0]
                assert c["line"] == line
                if line == "press #2":
                    await ws.send(frame(18, "red"))
                    await send(ws, "media.frame.meta", seq=18, display=7)
                    await send(ws, "ax.elements", **payload(FIELD, dict(SEARCH, n=6), RESULT, seq=18, table="t2"))
                await send(ws, "computer.command.results", results=[dict(cmd_id=c["cmd_id"], at=1, ok=True)])
            await until(ws, "task.updated", state="done")
            assert '#6 button "Search"' in planner.calls[1]["messages"][1].content

    asyncio.run(run())


@pytest.mark.parametrize("utterance", ["Open up Chrome.", "Please open Chrome", "Go ahead and open Google Chrome."])
def test_chrome_exact_app(utterance):
    assert instant.match(utterance, platform="macos").text == "Google Chrome"


def test_navigation_avoids_loops_and_preserves_multi_step_work():
    assert instant.match("Go ahead and scroll this window.").dy == 360
    assert instant.match("Scroll this page up").dy == -360
    assert instant.match("Scroll this window and read it") is None
    assert instant.match("Open up Chrome and go to Gmail") is None
    assert instant.match('type "Open up Chrome"').text == "Open up Chrome"


def test_mail_result_is_from_the_active_account_and_expected_query():
    from freefall.brain.search import mail_location, result_visible, wait_for_results
    from freefall.elements import ElementStore

    before = mail_location(table(BAR, MAIL, BUTTON))
    assert before is not None
    query = "invoice newer_than:3d"
    after = dict(BAR, value="mail.google.com/mail/u/1/#search/invoice+newer_than%3A3d")
    field = dict(MAIL, value=query)
    matches = table(after, field, BUTTON)
    assert result_visible(before, matches, query)
    assert not result_visible(before, matches, "another query")
    assert not result_visible(before, table(BAR, field), query)
    assert not result_visible(before, table(after, MAIL), query)
    assert not result_visible(before, table(dict(after, value=after["value"].replace("u/1", "u/2")), field), query)

    async def run():
        store = ElementStore()
        store.put(table(BAR, field))
        assert not await wait_for_results(before, store, lambda: False, timeout=0.01)
        asyncio.get_running_loop().call_later(0.01, store.put, matches)
        assert await wait_for_results(before, store, lambda: False, expected=query, timeout=0.5)
        assert not await wait_for_results(before, store, lambda: True)

    asyncio.run(run())


def test_pixel_hint_is_conditional():
    from freefall.brain.search import pixel_hint

    assert "reuse that tab" in pixel_hint(TASK, "Google Chrome")
    assert not pixel_hint(TASK, "Safari")
    assert not pixel_hint(TASK + " in another window", "Google Chrome")


def test_incomplete_table_uses_visual_guidance_without_guessing_ids():
    from freefall.brain.search import pixel_hint

    partial = table(BAR, MAIL, dict(BUTTON, title="Search"))
    assert not mail_hint(TASK, partial, "Google Chrome", started=False)
    hint = pixel_hint(TASK, "Google Chrome", partial)
    assert "magnifier" in hint and "#" not in hint
    assert not pixel_hint(TASK, "Google Chrome", table(dict(BAR, value="https://example.org/"), MAIL))
    assert not pixel_hint(TASK, "Google Chrome", table(BAR, MAIL, dict(BUTTON, layer="dialog")))
