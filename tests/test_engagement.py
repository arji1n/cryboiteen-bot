from __future__ import annotations

import asyncio
from datetime import date, timedelta

from conftest import GUILD
from sim import Sim
from sqlalchemy import select, update
from test_moderation import message

from cryboiteen.counters import MemoryCounters
from cryboiteen.db import Database
from cryboiteen.db import models as m
from cryboiteen.services.engagement import AchievementService, XpService, level_at, xp_for
from cryboiteen.services.profiles import ProfileService
from cryboiteen.services.prompts import PromptService
from cryboiteen.settings import Engagement
from cryboiteen.timeutil import utcnow


def test_level_curve() -> None:
    assert [xp_for(n) for n in range(4)] == [0, 100, 255, 475]
    assert [level_at(x) for x in (0, 99, 100, 254, 255)] == [0, 0, 1, 1, 2]
    assert all(level_at(xp_for(n)) == n and level_at(xp_for(n + 1) - 1) == n for n in range(60))


async def test_once() -> None:
    clock = [0.0]
    counters = MemoryCounters(clock=lambda: clock[0])
    results = []
    for _ in range(5):  # asking again must not extend the wait
        results.append(await counters.once("a", 10))
        clock[0] += 4
    assert results == [True, False, False, True, False]


async def test_xp_only_for_real_conversation(sim: Sim) -> None:
    clock = [0.0]
    sim.bot.counters = MemoryCounters(clock=lambda: clock[0])
    xp = sim.bot.get_cog("Engagement").xp

    async def say(text: str, after: float = 61, user: int = 10, channel: int = 700) -> int:
        clock[0] += after
        await sim.fire("message", message(sim, user, text, channel=channel))
        row, _ = await xp.get(GUILD, user)
        return row.xp if row else 0

    assert await say("kısa") == 0
    assert await say("bugün yeni bir şey denedim") == 15
    assert await say("hemen ardından bir mesaj daha", after=5) == 15
    assert await say("bugün  YENİ bir şey denedim") == 15  # the same thing again
    assert await say("tamamen başka bir konu açıyorum") == 30
    await sim.configure("engagement", excluded_channel_ids=[701], excluded_role_ids=[613])
    assert await say("bot komutları kanalındayım", channel=701) == 30
    sim.member(10)._roles.add(613)
    assert await say("rolüm yüzünden sayılmamalı") == 30


async def test_daily_limit_and_parallel_messages(db: Database, config_service, notifications) -> None:
    service = XpService(db, config_service, notifications)
    conf = Engagement(xp_per_message=40, daily_xp_cap=100)
    await asyncio.gather(*(service.award(GUILD, 1, conf) for _ in range(6)))
    row, _ = await service.get(GUILD, 1)
    assert (row.xp, row.level) == (100, 1)
    async with db.session() as session:
        await session.execute(update(m.XpRecord).values(day=date(2020, 1, 1)))
    await service.award(GUILD, 1, conf)
    assert (await service.get(GUILD, 1))[0].xp == 140


async def test_level_up_rewards(sim: Sim) -> None:
    await sim.configure("engagement", xp_per_message=100, level_channel_id=701)
    await sim.command(2, "level reward", level=1, role=613)
    assert "yönetim yetkisi" in (await sim.command(2, "level reward", level=2, role=612))[0].text
    await sim.fire("message", message(sim, 10, "seviye atlamak istiyorum"))
    assert sim.member(10).get_role(613)
    assert "<@10>" in sim.in_channel(701)[0].text
    await sim.deliver()
    assert "Seviye 1" in sim.dms(10)[0].text
    assert "seviye 1" in (await sim.command(10, "level view"))[0].text
    assert "<@10>" in (await sim.command(11, "level leaderboard"))[0].text
    await ProfileService(sim.bot.db).update(GUILD, 10, show_stats=False)
    assert "<@10>" not in (await sim.command(11, "level leaderboard"))[0].text


async def test_staff_give_xp(sim: Sim) -> None:
    await sim.configure("engagement", level_channel_id=701, daily_xp_cap=50)
    await sim.configure("permissions", community=[611])
    await sim.command(2, "level reward", level=2, role=613)
    assert "yetkili" in (await sim.command(10, "level give", member=10, amount=500))[0].text
    sim.member(11)._roles.add(611)
    [reply] = await sim.command(11, "level give", member=10, amount=300)
    assert "300 XP aldı" in reply.text and "seviye **2**" in reply.text
    assert sim.member(10).get_role(613) and "<@10>" in sim.in_channel(701)[0].text
    [reply] = await sim.command(11, "level give", member=10, amount=-1000)  # never below zero
    assert "geri alındı" in reply.text and "toplam 0 XP" in reply.text
    assert len(sim.in_channel(701)) == 1
    assert "Değiştirecek" in (await sim.command(11, "level give", member=10, amount=0))[0].text
    async with sim.bot.db.session() as session:
        logged = (await session.execute(select(m.AuditLog).filter_by(action="xp.give"))).scalars().all()
    assert [(row.actor_id, row.details["amount"]) for row in logged] == [(11, 300), (11, -1000)]


async def test_badges_from_activity(sim: Sim, notifications) -> None:
    db = sim.bot.db
    service = AchievementService(db, notifications)
    async with db.session() as session:
        for i in range(5):
            event = m.Event(guild_id=GUILD, title="x", starts_at=utcnow(), timezone="UTC", status="completed")
            session.add(event)
            await session.flush()
            session.add(m.EventAttendee(event_id=event.id, user_id=10, response="going"))
            session.add(m.EventAttendee(event_id=event.id, user_id=11, response="going" if i else "maybe"))
    regular = next(b for b in await service.all(GUILD) if b.key == "event_regular")
    await sim.command(2, "badge edit", badge=regular.id, role=613)
    for _ in range(2):  # announcing progress twice grants once
        await sim.fire("achievement_progress", GUILD, [10, 11])
    assert [a.key for a, _ in await service.of(GUILD, 10)] == ["event_regular"]
    assert await service.of(GUILD, 11) == []
    assert sim.member(10).get_role(613)
    await sim.deliver()
    assert len(sim.dms(10)) == 1 and "Etkinlik Müdavimi" in sim.dms(10)[0].text
    assert "Müdavimi" in (await sim.command(11, "badge view", member=10))[0].text


async def test_listings_nobody_joined_earn_nothing(db: Database, notifications) -> None:
    service = AchievementService(db, notifications)
    async with db.session() as session:
        for i in (1, 2):
            collab = m.Collaboration(
                guild_id=GUILD, owner_id=i, title="x", description="y", category="music", expires_at=utcnow()
            )
            session.add(collab)
            await session.flush()
        session.add(m.CollaborationApplication(collaboration_id=2, applicant_id=3, message="x", status="accepted"))
    assert [e.user_id for e in await service.check(GUILD, [1, 2])] == [2]


async def test_tenure_and_manual_badges(sim: Sim, db: Database) -> None:
    cog = sim.bot.get_cog("Engagement")
    await cog._tenure(None)
    await cog._tenure(None)
    assert [a.key for a, _ in await cog.badges.of(GUILD, 10)] == ["early_member"]
    assert "yetkili" in (await sim.command(10, "badge create", name="Efsane", description="efsane"))[0].text
    await sim.command(2, "badge create", name="Efsane", description="çok efsane")
    assert "zaten var" in (await sim.command(2, "badge create", name="efsane", description="xx"))[0].text
    badge = (await cog.badges.all(GUILD))[-1]
    await sim.command(2, "badge grant", badge=badge.id, member=11)
    assert "zaten onda" in (await sim.command(2, "badge grant", badge=badge.id, member=11))[0].text
    await sim.command(2, "badge revoke", badge=badge.id, member=11)
    assert "Efsane" not in (await sim.command(11, "badge view"))[0].text


async def test_prompts_rotate(db: Database) -> None:
    service, today = PromptService(db), date(2027, 1, 1)
    built_in = {await service.next(GUILD, "tr", today + timedelta(days=i), weekly=False) for i in range(14)}
    assert len(built_in) == 14
    for text in ("bir", "iki"):
        await service.add(GUILD, 1, text, weekly=False)
    assert [await service.next(GUILD, "tr", today, weekly=False) for _ in range(3)] == ["bir", "iki", "bir"]
    assert await service.next(GUILD, "tr", today, weekly=True) not in ("bir", "iki")


async def test_daily_prompt_job(sim: Sim) -> None:
    async def run() -> m.ScheduledTask:
        async with sim.bot.db.session() as session:
            await session.execute(
                update(m.ScheduledTask).where(m.ScheduledTask.kind == "prompt").values(run_at=utcnow())
            )
        await sim.bot.scheduler.run_due()
        async with sim.bot.db.session() as session:
            from sqlalchemy import select

            return (await session.execute(select(m.ScheduledTask).filter_by(kind="prompt"))).scalar_one()

    await sim.configure("prompts", channel_id=701, daily_enabled=True, hour=9)
    await sim.fire("settings_changed", GUILD, "prompts")
    job = await run()
    assert job.status == "pending" and job.run_at.hour == 6  # 09:00 in Istanbul
    assert "Günün sorusu" in sim.in_channel(701)[0].text
    await sim.configure("prompts", daily_enabled=False)
    assert (await run()).status == "done"
    assert len(sim.in_channel(701)) == 1
