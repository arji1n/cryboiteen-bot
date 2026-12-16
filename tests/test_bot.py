"""Behaviour shared by every command and button."""

from __future__ import annotations

import re
from pathlib import Path

import discord
from discord import app_commands
from sim import Sim

from cryboiteen import i18n
from cryboiteen.ui.components import PersistentButton, TemporaryView, persistent_view

SOURCE = Path(__file__).parent.parent / "src/cryboiteen"


async def test_commands_fit_discords_limits_and_are_translated(sim: Sim) -> None:
    await sim.bot.tree.set_translator(i18n.CommandTranslator())
    roots = sim.bot.tree.get_commands()
    assert len(roots) <= 100
    problems = []
    for command in sim.bot.tree.walk_commands(type=discord.AppCommandType.chat_input):
        key = command.qualified_name.replace(" ", "_")
        for language in ("tr", "en"):
            text = i18n.catalog(language).get(f"cmd.{key}")
            if not text or len(text) > 100:
                problems.append(f"{language} cmd.{key}")
        if isinstance(command, app_commands.Group):
            assert len(command.commands) <= 25
            continue
        for parameter in command.parameters:
            for language in ("tr", "en"):
                text = i18n.catalog(language).get(f"param.{parameter.name}")
                if not text or len(text) > 100:
                    problems.append(f"{language} param.{parameter.name}")
    assert problems == []
    for root in roots:
        payload = await root.get_translated_payload(sim.bot.tree, sim.bot.tree.translator)
        size = len(str(payload))
        assert size < 40000, root.name
        if not isinstance(root, app_commands.ContextMenu):
            assert payload["description_localizations"]["tr"] == i18n.t(f"cmd.{root.name}", "tr")


def test_no_unused_command_texts(sim_commands: set[str]) -> None:
    texts = {k.removeprefix("cmd.") for k in i18n.catalog("en") if k.startswith("cmd.")}
    assert texts - sim_commands == set()


def test_every_key_used_in_code_exists() -> None:
    missing = []
    known = i18n.catalog("tr")
    for path in SOURCE.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        used = re.findall(r"""(?:\bctx\.(?:t|gt|ok|info)|i18n\.t|\bt)\(\s*"([a-z_.]+)\"""", text)
        used += [
            k if "." in k else f"error.{k}"
            for k in re.findall(r"""(?:UserError|NotAllowed|NotFound)\(\s*"([a-z_.]+)\"""", text)
        ]
        used += [f"error.{k}" for k in re.findall(r"""empty="([a-z_]+)\"""", text)]
        missing += [f"{path.name}: {key}" for key in used if key not in known]
    assert missing == []


async def test_every_button_has_a_handler(sim: Sim) -> None:
    used = set()
    for path in SOURCE.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        used |= set(re.findall(r"""(?:PersistentButton|PersistentSelect|ActionButton)\(\s*"([a-z_.]+)\"""", text))
        used |= set(re.findall(r"""button=\(?\[?"([a-z_.]+)\"""", text))
    assert used - sim.bot.components.keys() == set()


async def test_disabled_module(sim: Sim) -> None:
    await sim.configure("modules", community=False)
    [reply] = await sim.command(10, "profile view")
    assert "kapalı" in reply.text and reply.ephemeral


async def test_help_lists_every_command(sim: Sim) -> None:
    from cryboiteen.cogs.account import HELP

    roots = {c.name for c in sim.bot.tree.get_commands(type=discord.AppCommandType.chat_input)}
    assert {name for names in HELP.values() for name in names if " " not in name} == roots
    [home] = await sim.command(1, "help")
    for topic in HELP:
        await sim.choose(1, home, topic)
        assert "`/" in home.text and "cmd." not in home.text
    await sim.choose(1, home, "home")
    assert "Ne yapabilirim" in home.text


async def test_help_shows_members_only_what_they_can_use(sim: Sim) -> None:
    [home] = await sim.command(10, "help")
    topics = {o["value"] for o in home.select["options"]}
    assert "community" in topics and not {"staff", "admin"} & topics
    await sim.choose(10, home, "engagement")
    assert "`/badge view`" in home.text and "`/badge create`" not in home.text
    await sim.choose(10, home, "tickets")
    assert "`/mod report`" in home.text and "`/mod ban`" not in home.text
    await sim.configure("modules", moderation=False)
    await sim.choose(10, home, "tickets")
    assert "/mod report" not in home.text
    [home] = await sim.command(3, "help")  # a moderator is staff, but not an administrator
    topics = {o["value"] for o in home.select["options"]}
    assert "staff" in topics and "admin" not in topics


async def test_rate_limit(sim: Sim) -> None:
    for _ in range(12):
        await sim.command(10, "help")
    assert "Yavaş" in (await sim.command(10, "help"))[0].text
    assert "Yavaş" not in (await sim.command(11, "help"))[0].text


async def test_bugs_are_reported_with_a_reference_and_no_details(sim: Sim, monkeypatch, caplog) -> None:
    async def broken(*args):
        raise RuntimeError("secret internals")

    monkeypatch.setattr(sim.bot.get_cog("Profiles").service, "visible", broken)
    [reply] = await sim.command(10, "profile view")
    reference = re.search(r"`([0-9a-f]{8})`", reply.text)
    assert reference and "secret" not in reply.text
    assert any(getattr(r, "reference", None) == reference[1] for r in caplog.records)


async def test_unknown_button(sim: Sim) -> None:
    message = sim._store({"content": "x", "components": [{"type": 1, "components": [
        {"type": 2, "custom_id": "cb:b:gone.action:1", "label": "eski", "style": 1}]}]}, 700)  # fmt: skip
    assert "artık çalışmıyor" in (await sim.click(10, message, "eski"))[0].text


async def test_buttons_survive_a_restart(sim: Sim, db) -> None:
    """A message sent by one process is answered by a new one that never saw it."""
    from test_community import make_panel

    post = await make_panel(sim, 610)
    await sim.stop()
    fresh = Sim(db, sim.guild_id)
    await fresh.start()
    try:
        fresh.messages[post.id] = post
        [menu] = await fresh.click(10, post, "Rollerini seç")
        await fresh.click(10, menu, menu.components[0]["label"])
        assert fresh.member(10).get_role(610)
    finally:
        await fresh.stop()


async def test_temporary_views_do_not_unregister_persistent_buttons(sim: Sim) -> None:
    """Guards the discord.py behaviour described in ui/components.py."""
    store = sim.bot._connection._view_store
    patterns = set(store._dynamic_items)
    assert len(patterns) == 2
    await sim.command(10, "profile reset")  # opens and later drops a temporary view
    view = persistent_view(PersistentButton("intro.open", label="x"))
    assert view.timeout is None and not isinstance(view, TemporaryView)
    assert set(store._dynamic_items) == patterns


async def test_configured_channel_was_deleted(sim: Sim) -> None:
    await sim.configure("introductions", channel_id=12345)
    await sim.command(10, "introduce")
    replies = await sim.submit(10, "Ece")
    assert "kanala yazamıyorum" in replies[-1].text


async def test_closed_dms(sim: Sim, db) -> None:
    from sqlalchemy import select

    from cryboiteen.db import models as m

    await sim.command(10, "connect request", member=11)
    sim.fail["POST /users/@me/channels"] = (403, 50007)
    await sim.deliver()
    async with db.session() as session:
        assert (await session.execute(select(m.Notification.status))).scalar_one() == "failed"


async def test_bot_joins_a_server(sim: Sim) -> None:
    await sim.bot.on_guild_join(sim.guild)
    [hello] = sim.in_channel(700)
    assert hello.button("Kurulumu başlat")
