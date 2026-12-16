from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta

import fakeredis
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import GUILD, alembic_config
from pydantic import ValidationError
from sqlalchemy import select

from cryboiteen import i18n, scheduler
from cryboiteen.config import AppConfig
from cryboiteen.counters import MemoryCounters, RedisCounters
from cryboiteen.db import Database
from cryboiteen.db import models as m
from cryboiteen.errors import UserError
from cryboiteen.healthcheck import healthy
from cryboiteen.log import JsonFormatter, redact
from cryboiteen.scheduler import Scheduler
from cryboiteen.services.common import fold, parse_tags, to_id
from cryboiteen.services.config import ConfigService
from cryboiteen.services.notifications import Kind, NotificationService, Undeliverable
from cryboiteen.settings import GuildSettings
from cryboiteen.timeutil import next_local_hour, next_occurrence, parse_duration, parse_local_datetime, utcnow

NOW = datetime(2027, 1, 10, 12, 0, tzinfo=UTC)
LIMITS = {"minimum": timedelta(minutes=1), "maximum": timedelta(days=30)}


# -- configuration and logging -----------------------------------------------------------------------


def test_config_normalises_url_and_hides_secrets() -> None:
    config = AppConfig(_env_file=None, discord_token="tok", database_url="postgres://u:hunter2@h/d")
    assert config.database_url.get_secret_value() == "postgresql+asyncpg://u:hunter2@h/d"
    assert "hunter2" not in repr(config) and "tok" not in repr(config).replace("discord_token", "")


def test_config_rejects_other_databases() -> None:
    with pytest.raises(ValidationError):
        AppConfig(_env_file=None, discord_token="x", database_url="sqlite:///x.db")


def test_logs_never_contain_tokens_or_passwords() -> None:
    token = "MTA5" + "a" * 20 + ".GabcDe." + "b" * 38
    assert token not in redact(f"login with {token}")
    assert "hunter2" not in redact("postgresql://bot:hunter2@db/x")
    record = logging.LogRecord("x", logging.INFO, "f", 1, "token %s", (token,), None)
    record.guild_id = 5
    entry = json.loads(JsonFormatter().format(record))
    assert entry["guild_id"] == 5 and token not in entry["message"]


def test_healthcheck(tmp_path) -> None:
    beat = tmp_path / "beat"
    assert not healthy(beat)
    beat.touch()
    assert healthy(beat)
    assert not healthy(beat, now=beat.stat().st_mtime + 500)


# -- translations ------------------------------------------------------------------------------------


def test_languages_have_the_same_keys_and_placeholders() -> None:
    import string

    turkish, english = i18n.catalog("tr"), i18n.catalog("en")
    assert turkish.keys() ^ english.keys() == set()
    for key, text in english.items():
        if isinstance(text, str):
            fields = [{f for _, f, _, _ in string.Formatter().parse(s) if f} for s in (text, turkish[key])]
            assert fields[0] == fields[1], key
        else:
            assert len(text) == len(turkish[key]), key


def test_translation_fallback() -> None:
    assert i18n.t("common.cancel", "en") == "Cancel"
    assert i18n.t("common.cancel", "xx") == "Vazgeç"
    assert i18n.t("no.such.key", "en") == "no.such.key"


# -- parsing -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        ("30m", 30),
        ("1h30m", 90),
        ("2 saat 15 dk", 135),
        ("1 gün", 1440),
        ("1 hafta", 10080),
        ("2 hours", 120),
        ("1d 2h", 1560),
    ],
)
def test_durations(text: str, minutes: int) -> None:
    assert parse_duration(text, **LIMITS) == timedelta(minutes=minutes)


@pytest.mark.parametrize(
    "text", ["", "soon", "30", "5 elma", "1h and a bit", "60d", "0m", "30s", "9999999999999999w"]
)
def test_bad_durations(text: str) -> None:
    with pytest.raises(UserError):
        parse_duration(text, **LIMITS)


def test_local_datetime() -> None:
    assert parse_local_datetime("2027-01-10 15:00", "Europe/Istanbul") == datetime(2027, 1, 10, 12, tzinfo=UTC)
    assert parse_local_datetime("10.01.2027 15:00", "Europe/Istanbul") == datetime(2027, 1, 10, 12, tzinfo=UTC)
    for bad in ("tomorrow", "2027-02-30 10:00"):
        with pytest.raises(UserError):
            parse_local_datetime(bad, "Europe/Istanbul")
    with pytest.raises(UserError):  # this hour does not exist in Berlin
        parse_local_datetime("2027-03-28 02:30", "Europe/Berlin")


def test_recurrence_keeps_local_time_across_dst() -> None:
    start = parse_local_datetime("2027-03-27 20:00", "Europe/Berlin")
    after = next_occurrence(start, "weekly", "Europe/Berlin")
    assert after == parse_local_datetime("2027-04-03 20:00", "Europe/Berlin")
    assert after - start != timedelta(days=7)


def test_monthly_recurrence_returns_to_the_31st() -> None:
    start = datetime(2027, 1, 31, 12, tzinfo=UTC)
    february = next_occurrence(start, "monthly", "UTC", anchor_day=31)
    march = next_occurrence(february, "monthly", "UTC", anchor_day=31)
    assert (february.day, march.day) == (28, 31)


def test_next_local_hour() -> None:
    assert next_local_hour(NOW, "Europe/Istanbul", 16) == datetime(2027, 1, 10, 13, tzinfo=UTC)
    assert next_local_hour(NOW, "Europe/Istanbul", 15) == datetime(2027, 1, 11, 12, tzinfo=UTC)
    monday = next_local_hour(NOW, "UTC", 9, weekday=0)
    assert monday == datetime(2027, 1, 11, 9, tzinfo=UTC)


def test_tags_and_ids() -> None:
    assert parse_tags("Rap, mix  mastering,rap,, ") == ["Rap", "mix mastering"]
    assert fold("IŞIK") == fold("ışık") and fold("İllüstrasyon") == fold("illüstrasyon")
    with pytest.raises(UserError):
        parse_tags(",".join(map(str, range(11))))
    assert to_id(" #42 ") == 42
    for bad in ("", "-1", "1; DROP", "٣", "9" * 19):
        with pytest.raises(UserError):
            to_id(bad)


# -- counters ----------------------------------------------------------------------------------------


async def test_memory_counter_slides_and_sweeps() -> None:
    clock = [0.0]
    counters = MemoryCounters(clock=lambda: clock[0], sweep_every=4)
    assert [await counters.hit("a", 10), await counters.hit("a", 10)] == [1, 2]
    clock[0] = 10.5
    assert await counters.hit("b", 10) == 1
    assert await counters.hit("b", 10) == 2  # fourth call sweeps
    assert "a" not in counters._hits


async def test_redis_counter() -> None:
    counters = RedisCounters(fakeredis.FakeAsyncRedis())
    assert [await counters.hit("a", 0.2), await counters.hit("a", 0.2)] == [1, 2]
    await asyncio.sleep(0.25)
    assert await counters.hit("a", 0.2) == 1
    assert [await counters.once("b", 0.2), await counters.once("b", 0.2)] == [True, False]
    await asyncio.sleep(0.25)
    assert await counters.once("b", 0.2)


# -- migrations --------------------------------------------------------------------------------------


async def test_migrations_match_models(db: Database) -> None:
    async with db.engine.connect() as connection:
        diff = await connection.run_sync(
            lambda c: compare_metadata(MigrationContext.configure(c, opts={"compare_type": True}), m.Base.metadata)
        )
    assert diff == []


async def test_migrations_can_be_rolled_back(migrated: str) -> None:
    config = alembic_config(migrated)
    await asyncio.to_thread(command.downgrade, config, "base")
    await asyncio.to_thread(command.upgrade, config, "head")


# -- server settings ---------------------------------------------------------------------------------


async def test_settings_are_validated_stored_and_audited(db: Database, config_service: ConfigService) -> None:
    await config_service.set_field(GUILD, 1, "automod", "mention_limit", 9)
    fresh = ConfigService(db, "tr", "UTC")
    assert (await fresh.guild(GUILD)).settings.automod.mention_limit == 9
    with pytest.raises(UserError):
        await config_service.set_field(GUILD, 1, "automod", "mention_limit", 999)
    assert (await fresh.guild(GUILD)).settings.automod.mention_limit == 9
    async with db.session() as session:
        entry = (await session.execute(select(m.AuditLog))).scalars().one()
    assert (entry.target, entry.actor_id, entry.details["after"]) == ("automod.mention_limit", 1, "9")


async def test_concurrent_settings_changes_are_both_kept(db: Database, config_service: ConfigService) -> None:
    await config_service.guild(GUILD)
    await asyncio.gather(
        config_service.set_field(GUILD, 1, "events", "channel_id", 11),
        config_service.set_field(GUILD, 1, "music", "review_channel_id", 22),
    )
    settings = (await ConfigService(db, "tr", "UTC").guild(GUILD)).settings
    assert (settings.events.channel_id, settings.music.review_channel_id) == (11, 22)


async def test_a_broken_section_does_not_break_the_server(db: Database, config_service: ConfigService) -> None:
    await config_service.guild(GUILD)
    async with db.session() as session:
        row = await session.get(m.GuildConfig, GUILD)
        row.settings = {"automod": {"mention_limit": "lots"}, "events": {"channel_id": 5}}
    settings = (await ConfigService(db, "tr", "UTC").guild(GUILD)).settings
    assert settings.automod == GuildSettings().automod and settings.events.channel_id == 5


def test_threshold_syntax() -> None:
    settings = GuildSettings()
    settings.moderation.warning_thresholds = ["2:timeout:30", "4:ban"]
    assert settings.moderation.thresholds()[2].minutes == 30
    for bad in (["x"], ["2:explode"], ["2:timeout"], ["2:kick", "2:ban"]):
        with pytest.raises(ValidationError):
            settings.moderation.warning_thresholds = bad


async def test_language_choice(config_service: ConfigService) -> None:
    assert await config_service.language_for(1, GUILD) == "tr"
    await config_service.set_basics(GUILD, 1, language="en")
    assert await config_service.language_for(1, GUILD) == "en"
    await config_service.set_prefs(1, language="tr")
    assert await config_service.language_for(1, GUILD) == "tr"
    with pytest.raises(UserError):
        await config_service.set_prefs(1, language="xx")


# -- scheduler ---------------------------------------------------------------------------------------


async def job_row(db: Database, job_id: int) -> m.ScheduledTask:
    async with db.session() as session:
        return await session.get_one(m.ScheduledTask, job_id)


async def add_job(db: Database, kind: str, run_at: datetime = NOW, **kwargs) -> int:
    async with db.session() as session:
        return await scheduler.schedule(session, kind, run_at, **kwargs)


async def test_job_runs_once_even_with_two_workers(db: Database) -> None:
    runs = []

    async def handler(job):
        runs.append(job.payload)
        await asyncio.sleep(0.05)

    workers = [Scheduler(db, 1), Scheduler(db, 1)]
    for worker in workers:
        worker.register("x", handler)
    job_id = await add_job(db, "x", n=1)
    await add_job(db, "x", NOW + timedelta(hours=1), n=2)
    await asyncio.gather(*(w.run_due(NOW) for w in workers))
    assert runs == [{"n": 1}]
    assert (await job_row(db, job_id)).status == "done"


async def test_failing_job_is_retried_then_given_up(db: Database) -> None:
    worker, now = Scheduler(db, 1), NOW

    async def handler(job):
        raise RuntimeError("nope")

    worker.register("x", handler)
    job_id = await add_job(db, "x")
    for attempt in range(1, 6):
        assert await worker.run_due(now) == 1
        row = await job_row(db, job_id)
        assert row.attempts == attempt
        now = row.run_at
    assert row.status == "failed" and "nope" in row.last_error


async def test_job_interrupted_by_a_crash_is_picked_up_after_the_lease(db: Database) -> None:
    runs, dead, alive = [], Scheduler(db, 1), Scheduler(db, 1)

    async def handler(job):
        runs.append(job.id)

    dead.register("x", handler)
    alive.register("x", handler)
    await add_job(db, "x")
    await dead._claim(NOW, 10)  # claimed, then the process dies
    assert await alive.run_due(NOW + timedelta(minutes=1)) == 0
    assert await alive.run_due(NOW + timedelta(minutes=6)) == 1
    assert len(runs) == 1


async def test_recurring_and_rescheduled_jobs(db: Database) -> None:
    worker = Scheduler(db, 1)

    async def again(job):
        return NOW + timedelta(days=1)

    async def moved(job):
        await add_job(db, "moved", NOW + timedelta(days=5), dedupe_key="m")

    worker.register("again", again)
    worker.register("moved", moved)
    first = await add_job(db, "again")
    second = await add_job(db, "moved", dedupe_key="m")
    await worker.run_due(NOW)
    assert ((row := await job_row(db, first)).status, row.run_at) == ("pending", NOW + timedelta(days=1))
    assert ((row := await job_row(db, second)).status, row.run_at) == ("pending", NOW + timedelta(days=5))


async def test_cancelled_jobs_do_not_run(db: Database) -> None:
    worker, runs = Scheduler(db, 1), []

    async def handler(job):
        runs.append(1)

    worker.register("x", handler)
    await add_job(db, "x", dedupe_key="k")
    async with db.session() as session:
        assert await scheduler.cancel(session, m.ScheduledTask.dedupe_key == "k") == 1
    await worker.run_due(NOW)
    assert runs == []


async def test_scheduler_loop_starts_and_stops(db: Database) -> None:
    worker, done = Scheduler(db, 0.05), asyncio.Event()

    async def handler(job):
        done.set()

    worker.register("x", handler)
    await add_job(db, "x", utcnow())
    worker.start()
    await asyncio.wait_for(done.wait(), 5)
    await worker.stop()


# -- notifications -----------------------------------------------------------------------------------


async def enqueue(
    service: NotificationService, db: Database, kind: Kind = Kind.DEMO, user: int = 1, **kwargs
) -> bool:
    async with db.session() as session:
        return await service.enqueue(session, user, GUILD, kind, "demo_status", **kwargs)


async def test_duplicates_are_dropped(db: Database, notifications: NotificationService) -> None:
    assert await enqueue(notifications, db, dedupe="demo:1:approved")
    assert not await enqueue(notifications, db, dedupe="demo:1:approved")
    assert await enqueue(notifications, db, user=2, dedupe="demo:1:approved")


async def test_opt_out(db: Database, notifications: NotificationService, config_service: ConfigService) -> None:
    await config_service.set_prefs(1, muted={"demo"})
    assert not await enqueue(notifications, db)
    assert await enqueue(notifications, db, Kind.MODERATION)
    await config_service.set_field(GUILD, 9, "notifications", "direct_messages", False)
    assert not await enqueue(notifications, db, user=2)


async def test_notification_rolls_back_with_its_cause(db: Database, notifications: NotificationService) -> None:
    with pytest.raises(RuntimeError):
        async with db.session() as session:
            await notifications.enqueue(session, 1, GUILD, Kind.DEMO, "demo_status")
            raise RuntimeError
    async with db.session() as session:
        assert (await session.execute(select(m.Notification))).first() is None


async def test_delivery_retries_then_succeeds_in_the_users_language(
    db: Database, notifications: NotificationService, config_service: ConfigService
) -> None:
    await config_service.set_prefs(1, language="en")
    await enqueue(notifications, db)
    calls = []

    async def send(item, language):
        calls.append(language)
        if len(calls) == 1:
            raise ConnectionError

    now = utcnow()
    assert await notifications.deliver_due(send, now=now) == 0
    assert await notifications.deliver_due(send, now=now) == 0  # waiting for the backoff
    assert await notifications.deliver_due(send, now=now + timedelta(minutes=2)) == 1
    assert calls == ["en", "en"]


async def test_closed_dms_are_not_retried(db: Database, notifications: NotificationService) -> None:
    await enqueue(notifications, db)

    async def send(item, language):
        raise Undeliverable("50007")

    await notifications.deliver_due(send)
    async with db.session() as session:
        row = (await session.execute(select(m.Notification))).scalars().one()
    assert (row.status, row.error) == ("failed", "50007")


async def test_nobody_gets_flooded(db: Database, notifications: NotificationService) -> None:
    for _ in range(8):
        await enqueue(notifications, db)
    sent = []

    async def send(item, language):
        sent.append(item.id)

    now = utcnow()
    await notifications.deliver_due(send, now=now)
    assert len(sent) == 5
    await notifications.deliver_due(send, now=now + timedelta(minutes=2))
    assert len(sent) == 8
