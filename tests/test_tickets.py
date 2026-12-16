from __future__ import annotations

import asyncio
from datetime import date, timedelta

import pytest
from conftest import GUILD
from sim import JOINED, Sent, Sim, user_payload
from sqlalchemy import select
from test_moderation import message

from cryboiteen.db import Database
from cryboiteen.db import models as m
from cryboiteen.errors import UserError
from cryboiteen.services.analytics import AnalyticsService
from cryboiteen.services.tickets import TicketService

VIEW, SEND = 1 << 10, 1 << 11


@pytest.fixture
async def desk(sim: Sim) -> Sim:
    """Role 610 is the ticket team (member 15); role 613 handles partnerships (member 16)."""
    await sim.configure("tickets", category_id=720, log_channel_id=713)
    await sim.configure("permissions", tickets=[610])
    await sim.command(1, "ticket setcategory", category="partnership", role=613)
    sim.member(15)._roles.add(610)
    sim.member(16)._roles.add(613)
    return sim


async def open_ticket(sim: Sim, user: int = 10, category: str = "support") -> Sent:
    await sim.command(user, "ticket open", category=category)
    replies = await sim.submit(user, "Giremiyorum", "kapı kilitli")
    assert "Açıldı" in replies[-1].text, replies[-1].text
    return next(m for m in reversed(sim.messages.values()) if any("claim" in c["custom_id"] for c in m.components))


def access(body: dict) -> dict[int, tuple[bool, bool]]:
    return {
        int(o["id"]): (bool(int(o["allow"]) & VIEW), bool(int(o["deny"]) & VIEW))
        for o in body["permission_overwrites"]
    }


async def test_ticket_channel_is_private(desk: Sim) -> None:
    first = await open_ticket(desk)
    [body] = desk.called("POST", f"/guilds/{GUILD}/channels")
    assert access(body) == {GUILD: (False, True), 500: (True, False), 10: (True, False), 610: (True, False)}
    assert body["parent_id"] == 720 and "<@&610>" in first.payload["content"]
    await open_ticket(desk, 11, "partnership")
    body = desk.called("POST", f"/guilds/{GUILD}/channels")[1]
    assert access(body) == {GUILD: (False, True), 500: (True, False), 11: (True, False), 613: (True, False)}


async def test_life_of_a_ticket(desk: Sim) -> None:
    first = await open_ticket(desk)
    channel = first.channel_id
    for outsider in (16, 11):  # 16 handles another category
        assert "yetkililere" in (await desk.click(outsider, first, "Üstlen"))[0].text
        assert "yetkililere" in (await desk.click(outsider, first, "Kapat"))[0].text
        assert "yetkililere" in (await desk.command(outsider, "ticket transcript", in_channel_=channel))[0].text
    assert "<@15>" in (await desk.click(15, first, "Üstlen"))[0].text
    assert "ekipte değil" in (await desk.command(15, "ticket assign", in_channel_=channel, member=11))[0].text

    desk.history[channel] = [
        desk._message_payload(first)
        | {"author": user_payload(10), "content": "gizli mesaj", "embeds": [], "timestamp": JOINED}
    ]
    await desk.fire("message", message(desk, 10, "gizli mesaj", channel=channel))
    await desk.click(15, first, "Kapat")
    replies = await desk.submit(15, "çözüldü", channel=channel)
    assert "kapatıldı" in replies[-1].text
    [log] = desk.in_channel(713)
    assert b"gizli mesaj" in log.files[0].fp.read()
    blocked = desk.called("PUT", f"/channels/{channel}/permissions/10")[-1]
    assert int(blocked["deny"]) & SEND and int(blocked["allow"]) & VIEW
    await desk.deliver()
    assert "çözüldü" in desk.dms(10)[0].text

    notice = desk.in_channel(channel)[-1]
    assert "yetkililere" in (await desk.click(10, notice, "Kanalı sil"))[0].text
    await desk.click(10, notice, "Yeniden aç")
    assert int(desk.called("PUT", f"/channels/{channel}/permissions/10")[-1]["allow"]) & SEND
    assert "ilgilenilmiş" in (await desk.click(15, notice, "Kanalı sil"))[0].text  # open again

    await desk.command(10, "ticket close", in_channel_=channel)
    notice = desk.in_channel(channel)[-1]
    [question] = await desk.click(15, notice, "Kanalı sil")
    await desk.click(15, question, "Kanalı sil")
    assert desk.called("DELETE", f"/channels/{channel}")
    async with desk.bot.db.session() as session:
        row = (await session.execute(select(m.Ticket))).scalar_one()
        meta = (await session.execute(select(m.TicketMessageMetadata))).scalar_one()
        dump = str([r._mapping for r in await session.execute(select(m.AuditLog.__table__))])
    assert row.status == "closed" and row.channel_id is None
    assert meta.author_id == 10 and "gizli mesaj" not in dump


async def test_ticket_lists(desk: Sim) -> None:
    await open_ticket(desk, 10, "support")
    await open_ticket(desk, 11, "partnership")
    assert "`#1`" in (await desk.command(10, "ticket list"))[0].text
    assert "`#1`" not in (await desk.command(11, "ticket list"))[0].text
    team = (await desk.command(15, "ticket list"))[0].text
    assert "`#1`" in team and "`#2`" not in team
    owner = (await desk.command(1, "ticket list"))[0].text
    assert "`#1`" in owner and "`#2`" in owner


async def test_transcript_is_not_sent_to_a_public_channel(desk: Sim) -> None:
    first = await open_ticket(desk)
    desk.guild.get_channel(713)._overwrites.clear()
    replies = await desk.command(15, "ticket close", in_channel_=first.channel_id)
    assert "döküm kaydedilmedi" in replies[-1].text
    assert desk.in_channel(713) == []


async def test_ticket_limits(desk: Sim, db: Database, notifications) -> None:
    desk.fail["POST /guilds"] = (400, 30013)
    await desk.command(10, "ticket open", category="support")
    assert "Kanal açamadım" in (await desk.submit(10, "konu", "detay"))[-1].text
    service = TicketService(db, notifications)
    results = await asyncio.gather(
        *(service.open(GUILD, 10, "support", "x", limit=2) for _ in range(5)), return_exceptions=True
    )
    assert sum(isinstance(r, UserError) for r in results) == 3


async def test_channel_deleted_by_hand(desk: Sim) -> None:
    first = await open_ticket(desk)
    channel = desk.guild.get_channel(first.channel_id)
    await desk.fire("guild_channel_delete", channel)
    assert "henüz bir şey yok" in (await desk.command(10, "ticket list"))[0].text
    assert "kanal silinmiş" in (await desk.command(10, "ticket list", status="closed"))[0].text


async def test_panel_and_categories(desk: Sim) -> None:
    assert "yetkililere" in (await desk.command(10, "ticket panel", channel=701))[0].text
    await desk.command(2, "ticket setcategory", category="Kadro", label="Kadro başvurusu", role=611)
    await desk.command(2, "ticket removecategory", category="other")
    assert "Kısa ad" in (await desk.command(2, "ticket setcategory", category="iş başvurusu"))[0].text
    await desk.command(2, "ticket panel", channel=701)
    [panel] = desk.in_channel(701)
    assert [c["custom_id"].split(":")[-1] for c in panel.components] == [
        "support", "appeal", "partnership", "application", "kadro"
    ]  # fmt: skip
    await desk.click(10, panel, "Kadro başvurusu")
    assert desk.modal["title"] == "Kadro başvurusu"
    await desk.submit(10, "ben de", "gelmek istiyorum")
    assert 611 in access(
        desk.called("POST", "/channels")[0] if False else desk.called("POST", f"{GUILD}/channels")[0]
    )
    with pytest.raises(UserError):
        await desk.bot.get_cog("Tickets").service.get(GUILD + 1, 1)


# -- analytics -----------------------------------------------------------------------------------------


async def test_counting(db: Database) -> None:
    service, today = AnalyticsService(db), date(2027, 3, 14)
    for user in (1, 1, 2):
        service.message(GUILD, user, today)
    await service.flush()
    service.message(GUILD, 2, today)
    service.message(GUILD, 3, today - timedelta(days=10))
    service.message(GUILD, 3, today - timedelta(days=40))
    await service.flush()
    await service.member_change(GUILD, today, joined=True, member_count=50)
    await service.member_change(GUILD, today, joined=False, member_count=49)
    series = await service.series(GUILD, today)
    assert (series.messages[-1], series.active[-1], series.messages[-11]) == (4, 2, 1)
    assert (series.joins[-1], series.leaves[-1], series.previous_messages) == (1, 1, 1)
    assert (series.weekly_active, series.monthly_active, len(series.days)) == (2, 3, 30)
    service.message(GUILD, 4, today)
    await service.flush()
    assert await service.series(GUILD, today) is series  # cached


async def test_counts_survive_a_database_failure(db: Database, monkeypatch) -> None:
    service, today = AnalyticsService(db), date(2027, 3, 14)
    service.message(GUILD, 1, today)
    with monkeypatch.context() as patch, pytest.raises(RuntimeError):
        patch.setattr(service, "_add", lambda *a, **k: (_ for _ in ()).throw(RuntimeError()))
        await service.flush()
    await service.flush()
    assert (await service.series(GUILD, today)).messages[-1] == 1


async def test_stats_commands(sim: Sim) -> None:
    await sim.fire("message", message(sim, 10, "selam"))
    await sim.bot.get_cog("Analytics").service.flush()
    await sim.command(3, "mod warn", member=10, reason="spam yaptı")
    for name in ("overview", "members", "activity", "events", "moderation"):
        assert "yetkililere" in (await sim.command(10, f"stats {name}"))[0].text
        [reply] = await sim.command(1, f"stats {name}")
        assert "Son 30 gün" in reply.text and reply.ephemeral
    assert "**1** · " in (await sim.command(3, "stats moderation"))[0].text
    assert "yetkililere" in (await sim.command(3, "stats overview"))[0].text
