from __future__ import annotations

import asyncio
import os
import subprocess
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import discord
import pytest
from alembic import command
from alembic.config import Config
from sim import Sim
from sqlalchemy import text

from cryboiteen.counters import MemoryCounters
from cryboiteen.db import Database, models
from cryboiteen.services.config import ConfigService
from cryboiteen.services.notifications import NotificationService

ROOT = Path(__file__).parent.parent
GUILD = 900000000000000001


@pytest.fixture(scope="session")
def database_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """TEST_DATABASE_URL if given (its contents are erased!), otherwise a private throwaway PostgreSQL."""
    if url := os.environ.get("TEST_DATABASE_URL"):
        yield url
        return
    import pixeltable_pgserver

    data = tmp_path_factory.mktemp("pg")
    if os.name == "nt":  # the package cannot read initdb's output on, for example, a Turkish Windows
        initdb = Path(pixeltable_pgserver.__file__).parent / "pginstall/bin/initdb.exe"
        arguments = ["-D", str(data), "-U", "postgres", "--auth=trust", "--encoding=UTF8", "--locale=C"]
        subprocess.run([str(initdb), *arguments], check=True, capture_output=True)  # noqa: S603
    server = pixeltable_pgserver.get_server(data, cleanup_mode="delete")
    yield server.get_uri().replace("postgresql://", "postgresql+asyncpg://")
    server.cleanup()


def alembic_config(url: str) -> Config:
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "src/cryboiteen/migrations"))
    config.attributes["url"] = url
    return config


@pytest.fixture(scope="session")
async def migrated(database_url: str) -> str:
    """Build the schema with the real migrations, starting from nothing."""
    database = Database(database_url)
    async with database.engine.begin() as connection:
        await connection.execute(text("DROP SCHEMA public CASCADE"))
        await connection.execute(text("CREATE SCHEMA public"))
    await database.close()
    await asyncio.to_thread(command.upgrade, alembic_config(database_url), "head")
    return database_url


@pytest.fixture
async def db(migrated: str) -> AsyncIterator[Database]:
    database = Database(migrated)
    tables = ", ".join(models.Base.metadata.tables)
    async with database.engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        await connection.execute(
            text(f"INSERT INTO guilds (id, created_at, updated_at) VALUES ({GUILD}, now(), now())")
        )
        await connection.execute(
            text(
                "INSERT INTO users (id, created_at, updated_at) SELECT i, now(), now() FROM generate_series(1, 40) i"
            )
        )
    yield database
    await database.close()


@pytest.fixture
def config_service(db: Database) -> ConfigService:
    return ConfigService(db, "tr", "Europe/Istanbul")


@pytest.fixture
def notifications(db: Database, config_service: ConfigService) -> NotificationService:
    return NotificationService(db, config_service)


@pytest.fixture
def counters() -> MemoryCounters:
    return MemoryCounters()


@pytest.fixture
async def sim(db: Database) -> AsyncIterator[Sim]:
    simulation = Sim(db, GUILD)
    await simulation.start()
    yield simulation
    await simulation.stop()


@pytest.fixture
def sim_commands(sim: Sim) -> set[str]:
    commands = sim.bot.tree.walk_commands(type=discord.AppCommandType.chat_input)
    return {command.qualified_name.replace(" ", "_") for command in commands}
