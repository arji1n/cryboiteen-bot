"""Runs every command, as the owner and as a member, and uses whatever comes back. Nothing may crash."""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import AsyncMock

import pytest
from discord import app_commands
from sim import Sent, Sim
from sqlalchemy import update

from cryboiteen.db import models as m
from cryboiteen.timeutil import utcnow

TEXT = {
    "question": "Ne yapalım?", "options": "bir | iki", "duration": "2sa", "when": "3sa", "start": "2099-03-14 20:30",
    "timezone": "Europe/Berlin", "category": "support", "page": "kurallar", "delete_after": "1sa",
}  # fmt: skip
DEFAULTS = {"maximum": 10, "channel": 701, "role": 613, "second_role": 611, "place": 721}
UPLOAD = {"id": "5", "filename": "a.mp3", "size": 10, "url": "https://cdn/a.mp3", "proxy_url": "https://cdn/a.mp3"}


def value_for(parameter: Any, serial: int) -> Any:
    if parameter.choices:
        return parameter.choices[serial % len(parameter.choices)].value
    if parameter.name in DEFAULTS:
        return DEFAULTS[parameter.name]
    kind = parameter.type.value
    if kind == 3:
        return TEXT.get(parameter.name, "deneme metni")
    return {4: 1, 5: True, 6: 12, 7: 701, 8: 613, 11: UPLOAD}[kind]


def answer_for(field: dict[str, Any]) -> Any:
    if field["type"] == 3:
        return field["options"][-1]["value"]
    if field["type"] == 19:
        return UPLOAD
    low = field.get("min_length") or 1
    link = "https://example.com/a" if "https" in (field.get("placeholder") or "") else ""
    return (field.get("value") or link or "deneme " * (low // 7 + 1)).strip()[: field["max_length"]]


async def follow(sim: Sim, user: int, replies: list[Sent], depth: int = 2) -> None:
    """Fill in forms and press everything, a few levels deep."""
    if sim.modal:
        fields = [row["components"][0] for row in sim.modal["components"]]
        sim.bot.counters._hits.clear()
        replies = await sim.submit(user, *map(answer_for, fields))
    if depth == 0:
        return
    for message in {r.id: r for r in replies}.values():
        for index in range(len(message.components)):
            if index >= len(message.components) or message.id not in sim.messages:
                break
            item = message.components[index]
            if item.get("disabled") or not item.get("custom_id"):
                continue
            data: dict[str, Any] = {"custom_id": item["custom_id"], "component_type": item["type"]}
            if item["type"] == 3:
                data["values"] = [item["options"][0]["value"]]
            elif item["type"] != 2:
                continue
            sim.bot.counters._hits.clear()
            more = await sim._interact(user, 3, data, message.channel_id, message)
            await follow(sim, user, [r for r in more if r.id != message.id], depth - 1)


@pytest.mark.parametrize("user", [1, 10])
@pytest.mark.parametrize("full", [False, True])
async def test_every_command(sim: Sim, caplog: pytest.LogCaptureFixture, user: int, full: bool) -> None:
    for section, fields in {
        "music": {"review_channel_id": 710, "showcase_channel_id": 701, "feedback_channel_id": 700},
        "moderation": {"review_channel_id": 711}, "logging": {"moderation_channel_id": 712, "audit_channel_id": 712},
        "events": {"channel_id": 701, "members_can_create": True}, "collaborations": {"channel_id": 701},
        "introductions": {"channel_id": 701}, "utility": {"suggestion_channel_id": 701},
        "tickets": {"category_id": 720, "log_channel_id": 713}, "prompts": {"channel_id": 701},
    }.items():  # fmt: skip
        await sim.configure(section, **fields)
    sim.bot.http.get_from_cdn = AsyncMock(return_value=b"audio")
    commands = [c for c in sim.bot.tree.walk_commands() if isinstance(c, app_commands.Command)]
    # Things are created first, so that the other commands have something to work on.
    first = ("create", "submit", "introduce", "suggest", "open", "add", "request")
    last = ("config", "setup")  # pressing everything there switches modules off
    commands.sort(
        key=lambda c: (c.qualified_name.split()[0] in last, c.name not in first, "delete" in c.name, c.qualified_name)
    )
    assert len(commands) > 100
    for serial, command in enumerate(commands):
        options = {p.name: value_for(p, serial) for p in command.parameters if full or p.required}
        sim.bot.counters._hits.clear()
        replies = await sim.command(user, command.qualified_name, **options)
        assert replies or sim.modal, command.qualified_name
        await follow(sim, user, replies)
        crashes = [r for r in caplog.records if r.levelno >= logging.ERROR]
        assert not crashes, (command.qualified_name, options, crashes[0].getMessage(), crashes[0].exc_text)
    async with sim.bot.db.session() as session:  # everything that was scheduled falls due at once
        await session.execute(update(m.ScheduledTask).values(run_at=utcnow()))
    while await sim.bot.scheduler.run_due():
        pass
    await sim.deliver()
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
