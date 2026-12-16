"""Checks on the whole product: the specification's commands and tables, start-up, shutdown and documentation."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import discord
from conftest import GUILD
from sim import Sim
from sqlalchemy import select
from test_moderation import message

from cryboiteen.db import models as m

ROOT = Path(__file__).parent.parent
TABLES = [
    "users",
    "guilds",
    "guild_config",
    "user_profiles",
    "user_preferences",
    "user_roles",
    "introductions",
    "collaborations",
    "collaboration_applications",
    "events",
    "event_attendees",
    "demo_submissions",
    "feedback",
    "warnings",
    "moderation_actions",
    "reports",
    "tickets",
    "ticket_messages_metadata",
    "polls",
    "poll_votes",
    "giveaways",
    "suggestions",
    "achievements",
    "user_achievements",
    "xp_records",
    "notifications",
    "scheduled_tasks",
    "audit_logs",
]
COMMANDS = {
    "profile": "edit view reset", "collab": "create browse view apply manage close",
    "event": "create edit cancel list view", "mod": "warn timeout kick ban unban purge history softban report",
    "demo": "submit browse status withdraw", "stats": "overview members activity events moderation",
    "config": "overview welcome language roles moderation logging notifications modules permissions",
}  # fmt: skip


def test_tables_from_the_specification() -> None:
    assert set(TABLES) - set(m.Base.metadata.tables) == set()


def test_commands_from_the_specification(sim_commands: set[str]) -> None:
    wanted = {f"{root}_{name}" for root, names in COMMANDS.items() for name in names.split()} | {"introduce", "setup"}
    assert wanted - sim_commands == set()


def _length(option: dict) -> int:
    """Discord counts the longest translation of each text, and names and values of choices."""
    texts = [option["name"], option.get("description", "")]
    size = len(texts[0]) + max(
        len(texts[1]), *map(len, (option.get("description_localizations") or {"": ""}).values())
    )
    for choice in option.get("choices") or []:
        size += max(len(choice["name"]), *map(len, (choice.get("name_localizations") or {"": ""}).values()))
        size += len(str(choice["value"]))
    return size + sum(_length(o) for o in option.get("options") or [])


async def test_real_start_and_shutdown(db, tmp_path) -> None:
    """Runs the real start-up hook, including command registration, then the real shutdown."""
    sim = Sim(db, GUILD)
    sim.bot.app_config.sync_commands = True
    sim.bot.app_config.heartbeat_file = tmp_path / "beat"
    with patch.object(sim.bot, "load_modules", AsyncMock()):
        await sim.start()
    sent: list[dict] = []
    sim.bot.http.bulk_upsert_global_commands = AsyncMock(side_effect=lambda _, payload: sent.extend(payload) or [])
    sim.bot._connection.is_ready = lambda: True
    try:
        with patch.object(type(sim.bot), "latency", 0.1), patch.object(sim.bot, "is_ready", lambda: True):
            await sim.bot.setup_hook()
            await sim.bot.on_ready()
            await sim.bot.on_ready()  # Discord may send it again after a reconnect
            await asyncio.sleep(0.2)
        assert (tmp_path / "beat").exists()
        chat = [c for c in sent if c.get("type", 1) == 1]
        assert len(chat) == len(sim.bot.tree.get_commands(type=discord.AppCommandType.chat_input))
        assert max(_length(c) for c in chat) <= 8000
        await sim.fire("message", message(sim, 10, "kapanmadan hemen önce"))
    finally:
        await sim.bot.close()
        await sim.bot.close()  # a second signal is harmless
        for p in sim._patches:
            p.stop()
    from cryboiteen.db import Database

    check = Database(os.environ.get("TEST_DATABASE_URL") or str(db.engine.url.render_as_string(hide_password=False)))
    async with check.session() as session:
        assert (await session.execute(select(m.GuildDailyStat.messages))).scalar_one() == 1  # flushed on the way out
    await check.close()


def run_bot(**env: str) -> subprocess.CompletedProcess[str]:
    clean = {k: v for k, v in os.environ.items() if k not in ("DISCORD_TOKEN", "DATABASE_URL")}
    return subprocess.run(
        [sys.executable, "-m", "cryboiteen"], env=clean | env, cwd=ROOT / "tests", capture_output=True, text=True,
        timeout=60, check=False,
    )  # fmt: skip


def test_missing_configuration_is_explained() -> None:
    result = run_bot(DATABASE_URL="mysql://user:hunter2@host/db")
    assert result.returncode == 2
    assert "DISCORD_TOKEN" in result.stderr and "PostgreSQL" in result.stderr
    assert "hunter2" not in result.stderr + result.stdout


def test_command_reference_is_up_to_date() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    from commands_doc import render

    assert (ROOT / "docs/COMMANDS.md").read_text(encoding="utf-8") == render()


def test_every_environment_variable_is_documented() -> None:
    from cryboiteen.config import AppConfig

    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    guide = (ROOT / "docs/DEPLOYMENT.md").read_text(encoding="utf-8")
    internal = {"sync_commands", "scheduler_interval_seconds", "heartbeat_file"}
    for name in AppConfig.model_fields.keys() - internal:
        assert name.upper() in example, name
    for name in AppConfig.model_fields:
        assert name.upper() in guide, name
