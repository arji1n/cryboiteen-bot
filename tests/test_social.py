from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from conftest import GUILD
from sim import Sim
from sqlalchemy import select, update

from cryboiteen.db import Database
from cryboiteen.db import models as m
from cryboiteen.errors import UserError
from cryboiteen.services.collabs import CollabService
from cryboiteen.services.connections import ConnectionService
from cryboiteen.services.events import EventService
from cryboiteen.timeutil import utcnow
from cryboiteen.ui.theme import COLOURS


async def make_collab(service: CollabService, owner: int = 1, **kwargs) -> m.Collaboration:
    fields = {"title": "EP", "description": "lo-fi ep", "skills": ["Vokal"], "category": m.CollabCategory.MUSIC}
    return await service.create(GUILD, owner, **{"expiry_days": 30, "max_open": 3, **fields, **kwargs})


async def make_event(service: EventService, **kwargs) -> m.Event:
    fields = {"title": "Dinleti", "starts_at": utcnow() + timedelta(days=3), "timezone": "Europe/Istanbul"}
    return await service.create(GUILD, 1, **{"reminders": [1440, 60], **fields, **kwargs})


async def rewind(db: Database, model, row_id: int, **values) -> None:
    async with db.session() as session:
        await session.execute(update(model).where(model.id == row_id).values(**values))


# -- collaborations ----------------------------------------------------------------------------------


async def test_collaboration_from_listing_to_acceptance(sim: Sim) -> None:
    await sim.configure("collaborations", channel_id=701)
    await sim.command(10, "collab create", category="music", mode="remote")
    replies = await sim.submit(10, "EP için vokal", "karanlık bir ep yapıyorum", "Vokal, söz yazımı")
    assert "#1" in replies[-1].text
    [post] = sim.in_channel(701)
    assert "`vokal` `söz yazimi`" in post.text.replace("ı", "i")

    assert "Kendi ilanına" in (await sim.click(10, post, "Başvur"))[0].text
    await sim.click(11, post, "Başvur")
    await sim.submit(11, "sesim fena değil, dinle")
    await sim.click(11, post, "Başvur")
    assert "zaten başvurdun" in (await sim.submit(11, "bir daha deniyorum"))[0].text
    await sim.deliver()
    assert "fena değil" in sim.dms(10)[0].text

    assert "senin değil" in (await sim.command(11, "collab manage", listing=1))[0].text
    [page] = await sim.command(10, "collab manage", listing=1)
    [page] = await sim.click(10, page, "▶")
    await sim.click(10, page, "Kabul et")
    assert "zaten ilgilenilmiş" in (await sim.click(10, page, "Reddet"))[0].text
    await sim.deliver()
    assert "<@10>" in sim.dms(11)[0].text

    await sim.command(10, "collab close", listing=1)
    assert "Kapalı" in sim.messages[post.id].text and sim.messages[post.id].components == []
    assert "açık değil" in (await sim.click(11, post_with_button(sim, post), "Başvur"))[0].text


def post_with_button(sim: Sim, post):
    """What someone sees who has not refreshed yet."""
    stale = sim._store(
        {"content": "x", "components": [{"type": 1, "components": [
            {"type": 2, "label": "Başvur", "custom_id": "cb:b:collab.apply:1", "style": 1}]}]}, 701)  # fmt: skip
    return stale


async def test_collab_filters(db: Database, notifications) -> None:
    service = CollabService(db, notifications)
    await make_collab(service, 1)
    await make_collab(service, 2, title="Kısa film", category=m.CollabCategory.VIDEO, skills=["kurgu"], mode="local")

    async def titles(viewer: int = 9, **kwargs) -> set[str]:
        return {c.title for c in await service.browse(GUILD, viewer, **kwargs)}

    assert await titles() == {"EP", "Kısa film"}
    assert await titles(skill="VOKAL") == {"EP"}
    assert await titles(category=m.CollabCategory.VIDEO) == {"Kısa film"}
    assert await titles(mode=m.CollabMode.REMOTE) == {"EP"}  # "either" fits, "local" does not
    assert await titles(text="film") == {"Kısa film"}
    await ConnectionService(db, notifications).block(2, 9)
    assert await titles() == {"EP"}
    with pytest.raises(UserError):
        await service.view(GUILD, 9, 2)
    with pytest.raises(UserError):
        await service.view(GUILD + 1, 1, 1)


async def test_listing_limit_holds_under_concurrency(db: Database, notifications) -> None:
    service = CollabService(db, notifications)
    results = await asyncio.gather(*(make_collab(service, max_open=2) for _ in range(5)), return_exceptions=True)
    assert sum(isinstance(r, m.Collaboration) for r in results) == 2


async def test_listing_expires_and_can_be_renewed(sim: Sim) -> None:
    await sim.configure("collaborations", channel_id=701)
    service = sim.bot.get_cog("Collabs").service
    await sim.command(10, "collab create", category="tech")
    await sim.submit(10, "Uygulama", "bir uygulama yapalım", "")
    past = utcnow() - timedelta(minutes=1)
    await rewind(sim.bot.db, m.Collaboration, 1, expires_at=past)
    async with sim.bot.db.session() as session:
        await session.execute(
            update(m.ScheduledTask).where(m.ScheduledTask.kind.startswith("collab")).values(run_at=past)
        )
    await sim.bot.scheduler.run_due()
    assert "Süresi doldu" in sim.in_channel(701)[0].text
    await sim.deliver()
    assert "Uygulama" in sim.dms(10)[0].text
    assert (await service.renew(GUILD, 1, 10, expiry_days=5, max_open=1)).status == "open"


async def test_withdrawn_application_can_be_sent_again(db: Database, notifications) -> None:
    service = CollabService(db, notifications)
    await make_collab(service)
    await service.apply(GUILD, 1, 2, "x", "first")
    await service.withdraw(GUILD, 1, 2)
    assert (await service.applications(GUILD, 1, 1))[1] == []
    await service.apply(GUILD, 1, 2, "x", "second")
    assert [a.message for a in (await service.applications(GUILD, 1, 1))[1]] == ["second"]


# -- events ------------------------------------------------------------------------------------------


async def test_event_from_announcement_to_cancellation(sim: Sim) -> None:
    await sim.configure("events", channel_id=701, ping_role_id=610)
    start = (utcnow() + timedelta(days=3)).strftime("%Y-%m-%d 20:30")
    assert "yetkili" in (await sim.command(10, "event create", title="Parti", start=start))[0].text
    await sim.command(2, "event create", title="Parti", start=start, capacity=1, place=721)
    [post] = sim.in_channel(701)
    assert post.payload["content"] == "<@&610>" and post.payload["allowed_mentions"]["roles"] == [610]
    assert "<#721>" in post.text

    await sim.click(10, post, "Geliyorum")
    assert "Geliyorum · 1 / 1: <@10>" in sim.messages[post.id].text
    assert "Yer kalmadı" in (await sim.click(11, post, "Geliyorum"))[0].text
    await sim.click(11, post, "Belki")
    await sim.click(10, post, "Gelemem")
    assert "Geliyorum · 0 / 1" in sim.messages[post.id].text

    [card] = await sim.command(12, "event view", event=1)
    assert "20:30 (Europe/Istanbul)" in card.text
    await sim.click(12, card, "Geliyorum")  # answering in private also updates the public post
    assert "<@12>" in sim.messages[post.id].text

    assert "oluşturan" in (await sim.command(10, "event cancel", event=1))[0].text
    await sim.command(2, "event cancel", event=1)
    assert "İPTAL" in sim.messages[post.id].text and sim.messages[post.id].components == []
    await sim.deliver()
    assert len(sim.dms(11)) == len(sim.dms(12)) == 1 and sim.dms(10) == []
    assert "bitmiş" in (await sim.command(2, "event edit", event=1, title="Yok"))[0].text


async def test_bad_event_input(sim: Sim) -> None:
    for options in ({"start": "yarın"}, {"start": "2020-01-01 10:00"}, {"start": "2090-01-01 10:00"}):
        [reply] = await sim.command(2, "event create", title="Parti", **options)
        assert reply.payload["embeds"][0]["color"] == COLOURS["danger"]
    start = (utcnow() + timedelta(days=3)).strftime("%Y-%m-%d 20:30")
    assert "saat dilimi" in (await sim.command(2, "event create", title="P", start=start, timezone="Mars/X"))[0].text


async def test_last_place_is_given_once(db: Database, notifications) -> None:
    service = EventService(db, notifications._config, notifications)
    await make_event(service, capacity=3)
    answers = (service.rsvp(GUILD, 1, user, m.Rsvp.GOING) for user in range(1, 11))
    results = await asyncio.gather(*answers, return_exceptions=True)
    assert sum(isinstance(r, UserError) for r in results) == 7
    assert len((await service.view(GUILD, 1))[1].going) == 3
    going = (await service.view(GUILD, 1))[1].going[0]
    await service.rsvp(GUILD, 1, going, m.Rsvp.GOING)  # repeating your answer is fine when it is full
    with pytest.raises(UserError, match="capacity_below_going"):
        await service.edit(GUILD, 1, 1, reminders=[], capacity=2)


async def jobs(db: Database) -> dict[str, m.ScheduledTask]:
    async with db.session() as session:
        query = select(m.ScheduledTask).where(
            m.ScheduledTask.status == "pending", m.ScheduledTask.kind != "retention"
        )
        rows = (await session.execute(query)).scalars()
        return {r.dedupe_key: r for r in rows if r.dedupe_key}


async def test_moving_an_event_moves_its_jobs(db: Database, notifications) -> None:
    service = EventService(db, notifications._config, notifications)
    await make_event(service)
    assert set(await jobs(db)) == {"event:1:remind:1440", "event:1:remind:60", "event:1:finish"}
    await service.rsvp(GUILD, 1, 2, m.Rsvp.GOING)
    soon = utcnow() + timedelta(hours=3)
    await service.edit(GUILD, 1, 1, reminders=[1440, 60], starts_at=soon)
    planned = await jobs(db)
    assert set(planned) == {"event:1:remind:60", "event:1:finish"}
    assert planned["event:1:remind:60"].run_at == soon - timedelta(hours=1)
    async with db.session() as session:
        assert (await session.execute(select(m.Notification.key))).scalars().all() == ["event_changed"]
    await service.edit(GUILD, 1, 1, reminders=[60], title="Yeni ad")
    async with db.session() as session:
        assert len((await session.execute(select(m.Notification.key))).all()) == 1  # a new name is not urgent


async def test_reminder_goes_out_once(db: Database, notifications) -> None:
    service = EventService(db, notifications._config, notifications)
    await make_event(service, starts_at=utcnow() + timedelta(hours=1))
    for user, answer in ((2, "going"), (3, "maybe"), (4, "not_going")):
        await service.rsvp(GUILD, 1, user, m.Rsvp(answer))
    await service.remind(1, 60)
    await service.remind(1, 60)  # the job ran twice after a crash
    async with db.session() as session:
        assert sorted((await session.execute(select(m.Notification.user_id))).scalars()) == [2, 3]


async def test_recurring_event_continues_once(sim: Sim) -> None:
    await sim.configure("events", channel_id=701)
    service = sim.bot.get_cog("Events").service
    event = await make_event(service, recurrence=m.Recurrence.WEEKLY)
    await sim.bot.get_cog("Events")._announce(event)
    await service.rsvp(GUILD, event.id, 10, m.Rsvp.GOING)
    started = utcnow() - timedelta(days=15)  # the bot was offline for two weeks
    await rewind(sim.bot.db, m.Event, event.id, starts_at=started)
    async with sim.bot.db.session() as session:
        await session.execute(
            update(m.ScheduledTask).where(m.ScheduledTask.dedupe_key == "event:1:finish").values(run_at=started)
        )
    await sim.bot.scheduler.run_due()
    assert await service.finish(event.id) is None
    [following] = await service.list(GUILD)
    assert following.previous_id == event.id and utcnow() < following.starts_at < utcnow() + timedelta(days=7)
    assert following.starts_at - started == timedelta(days=21)
    old, new = sim.in_channel(701)
    assert old.components == [] and new.button("Geliyorum") and "Geliyorum · 0" in new.text
    assert (await service.view(GUILD, event.id))[0].status == "completed"


async def test_cancelling_one_occurrence_keeps_the_series(db: Database, notifications) -> None:
    service = EventService(db, notifications._config, notifications)
    await make_event(service, recurrence=m.Recurrence.DAILY)
    assert await service.cancel(GUILD, 1, 1, stop_series=False)
    assert await service.cancel(GUILD, 2, 1, stop_series=True) is None
    assert await service.list(GUILD) == []
