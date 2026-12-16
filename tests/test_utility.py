from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest
from conftest import GUILD
from sim import Sim
from sqlalchemy import func, select, update

from cryboiteen.db import Database
from cryboiteen.db import models as m
from cryboiteen.errors import UserError
from cryboiteen.services.giveaways import GiveawayService, ranking, report
from cryboiteen.services.planned import following, parse_when
from cryboiteen.services.polls import PollService, parse_options
from cryboiteen.timeutil import utcnow

HOUR = timedelta(hours=1)


async def run_jobs(sim: Sim, kind: str) -> None:
    async with sim.bot.db.session() as session:
        await session.execute(
            update(m.ScheduledTask).where(m.ScheduledTask.kind == kind).values(run_at=utcnow() - HOUR)
        )
    await sim.bot.scheduler.run_due()


def test_options() -> None:
    assert parse_options("pizza | Döner ;hiçbiri|PIZZA") == ["PIZZA", "Döner", "hiçbiri"]
    for bad in ("tek", "a|a", "|".join("abcdefghijk"), "a|" + "b" * 81):
        with pytest.raises(UserError):
            parse_options(bad)


# -- polls ---------------------------------------------------------------------------------------------


async def test_poll(sim: Sim) -> None:
    await sim.command(10, "poll create", question="Ne yiyelim?", options="pizza | döner")
    [post] = sim.in_channel(700)
    await sim.click(11, post, "pizza")
    await sim.click(12, post, "döner")
    await sim.click(11, post, "döner")  # changes the vote
    assert "döner**\n▰▰▰▰▰▰▰▰▰▰▰▰ 2 · 100%" in post.text
    await sim.click(12, post, "döner")  # takes it back
    assert "1 oy" in post.text
    assert "<@11>" in (await sim.command(13, "poll voters", poll=1))[0].text
    assert "yetkin yok" in (await sim.command(11, "poll end", poll=1))[0].text
    await sim.command(10, "poll end", poll=1)
    assert "Bitti" in post.text and post.components == []
    await run_jobs(sim, "poll.end")  # the timer still fires, and changes nothing
    assert "1 oy" in post.text


async def test_secret_ballot_hides_and_then_forgets_votes(sim: Sim) -> None:
    await sim.command(10, "poll create", question="Kim kalsın?", options="a | b", secret=True, multiple=True)
    [post] = sim.in_channel(700)
    await sim.click(11, post, "a")
    await sim.click(11, post, "b")
    assert "2 oy" in post.text and "%" not in post.text
    assert "gizli" in (await sim.command(1, "poll voters", poll=1))[0].text
    await run_jobs(sim, "poll.end")
    assert "1 · 50%" in post.text
    async with sim.bot.db.session() as session:
        assert (await session.execute(select(func.count()).select_from(m.PollVote))).scalar_one() == 0


async def test_parallel_clicks_count_once(db: Database) -> None:
    service = PollService(db)
    poll = await service.create(GUILD, 1, "x?", ["a", "b"], utcnow() + HOUR, anonymous=False, multiple=False)
    clicks = [service.vote(GUILD, poll.options[i % 2].id, 2) for i in range(7)]
    await asyncio.gather(*clicks)
    _, tally = await service.end(poll.id)
    assert sum(tally.values()) <= 1
    with pytest.raises(UserError):
        await service.vote(GUILD, poll.options[0].id, 3)
    with pytest.raises(UserError):
        await service.vote(GUILD + 1, poll.options[0].id, 3)


async def test_polls_for_staff_only(sim: Sim) -> None:
    await sim.configure("utility", members_can_poll=False)
    assert "yetkililere" in (await sim.command(10, "poll create", question="Ne?", options="a|b"))[0].text


async def test_no_posting_through_the_bot_in_a_hidden_channel(sim: Sim) -> None:
    replies = await sim.command(10, "poll create", in_channel_=710, question="Ne?", options="a|b")
    assert "yazamıyorsun" in replies[0].text and sim.in_channel(710) == []


# -- giveaways -----------------------------------------------------------------------------------------


async def test_giveaway_can_be_verified_by_hand(sim: Sim) -> None:
    await sim.command(2, "giveaway create", prize="Plak", duration="1sa", winners=2)
    [post] = sim.in_channel(700)
    seal = re.search(r"`([0-9a-f]{64})`", post.text)
    assert seal
    for user in (10, 11, 12, 13, 14):
        await sim.click(user, post, "Katıl")
    await sim.click(14, post, "Katıl")  # changed their mind
    assert "Kendi" in (await sim.click(2, post, "Katıl"))[0].text
    assert "sürüyor" in (await sim.command(10, "giveaway audit", giveaway=1))[0].text
    assert "sürüyor" in (await sim.command(2, "giveaway reroll", giveaway=1))[0].text
    await run_jobs(sim, "giveaway.end")
    announcement = sim.in_channel(700)[-1].text
    winners = [int(u) for u in re.findall(r"<@(\d+)>", announcement)]
    assert len(winners) == 2

    # What a suspicious member would do with nothing but the published file:
    [reply] = await sim.command(10, "giveaway audit", giveaway=1)
    content = reply.files[0].fp.read().decode()
    seed = re.search(r"^seed +([0-9a-f]+)$", content, re.M)[1]
    assert hashlib.sha256(seed.encode()).hexdigest() == seal[1]
    entrants = [int(u) for u in re.findall(r"^\d+ +(\d+) ", content, re.M)]
    assert sorted(entrants) == [10, 11, 12, 13]
    order = sorted(entrants, key=lambda u: hmac.new(seed.encode(), str(u).encode(), "sha256").hexdigest())
    assert order[:2] == winners and entrants == order

    await sim.command(2, "giveaway reroll", giveaway=1)
    assert f"<@{order[2]}>" in sim.in_channel(700)[-1].text
    await sim.command(2, "giveaway reroll", giveaway=1, count=5)
    assert "kimse kalmadı" in (await sim.command(2, "giveaway reroll", giveaway=1))[0].text
    await sim.deliver()
    assert all(len(sim.dms(u)) == 1 for u in entrants)


async def test_people_who_left_are_skipped(db: Database, notifications) -> None:
    service = GiveawayService(db, notifications)
    row = await service.create(GUILD, 1, "x", 1, utcnow())
    for user in range(2, 8):
        await service.toggle(GUILD, row.id, user)
    first, second = ranking(row.seed, range(2, 8))[:2]
    _, winners, _ = await service.draw(row.id, lambda user: user != first)
    assert winners == [second]
    _, again, _ = await service.draw(row.id, lambda user: True)
    assert again == [second]  # a repeated job does not draw anew
    assert "skipped" in report(*await service.get(GUILD, row.id))


def test_ranking_is_fair() -> None:
    wins = Counter(ranking(f"seed{i}", range(1, 6))[0] for i in range(5000))
    assert all(900 < wins[user] < 1100 for user in range(1, 6))


# -- reminders and announcements -----------------------------------------------------------------------


def test_when() -> None:
    assert abs(parse_when("2sa", "UTC") - utcnow() - 2 * HOUR) < timedelta(seconds=5)
    tomorrow = (utcnow() + timedelta(days=1)).strftime("%d.%m.%Y 20:30")
    assert parse_when(tomorrow, "Europe/Istanbul").astimezone(UTC).strftime("%H:%M") == "17:30"
    for bad in ("dün", "2020-01-01 10:00", "2099-01-01 10:00", "900g"):
        with pytest.raises(UserError):
            parse_when(bad, "UTC")


def test_repeats_do_not_drift() -> None:
    start = datetime(2026, 1, 31, 9, tzinfo=UTC)
    job = m.ScheduledTask(payload={"repeat": "monthly", "tz": "UTC", "start": start.isoformat()})
    at = following(job)
    assert at and at > utcnow() and at.hour == 9 and at.day >= 28
    assert following(m.ScheduledTask(payload={})) is None


async def test_reminder(sim: Sim) -> None:
    await sim.command(10, "remind create", when="2sa", text="çamaşırı {al} <@&602>")
    await sim.command(10, "remind create", when="1g", text="su iç", recurrence="daily")
    assert "su iç" in (await sim.command(10, "remind list"))[0].text
    assert "bulamadım" in (await sim.command(11, "remind cancel", reminder=1))[0].text
    assert "henüz bir şey yok" in (await sim.command(11, "remind list"))[0].text
    await run_jobs(sim, "reminder")
    await sim.deliver()
    texts = " ".join(d.text for d in sim.dms(10))
    assert len(sim.dms(10)) == 2 and "{al}" in texts and "su iç" in texts
    left = (await sim.command(10, "remind list"))[0].text
    assert "su iç" in left and "çamaşırı" not in left


async def test_announcements(sim: Sim) -> None:
    assert "yetkililere" in (await sim.command(10, "announce create", channel=701))[0].text
    await sim.command(2, "announce create", channel=701, delete_after="1sa", role=613)
    await sim.submit(2, "Dikkat", "kapılar açık @everyone")
    [post] = sim.in_channel(701)
    assert post.payload["content"] == "<@&613>"
    assert (
        post.payload["allowed_mentions"]["roles"] == [613]
        and "everyone" not in post.payload["allowed_mentions"]["parse"]
    )
    await run_jobs(sim, "announcement.delete")
    assert sim.in_channel(701) == []

    await sim.command(2, "announce create", channel=701, when="1g", recurrence="weekly")
    await sim.submit(2, "", "haftalık not")
    assert sim.in_channel(701) == [] and "haftalık not" in (await sim.command(1, "announce list"))[0].text
    await run_jobs(sim, "announcement")
    assert "haftalık not" in sim.in_channel(701)[0].text
    listed = (await sim.command(1, "announce list"))[0].text
    await sim.command(1, "announce cancel", id=int(re.search(r"#(\d+)", listed)[1]))
    assert "henüz bir şey yok" in (await sim.command(1, "announce list"))[0].text
    assert "ilk zamanı" in (await sim.command(2, "announce create", channel=701, recurrence="daily"))[0].text


async def test_random(sim: Sim) -> None:
    assert "**4**" in (await sim.command(10, "random number", maximum=4, minimum=4))[0].text
    assert re.search(r"\*\*[ab]\*\*", (await sim.command(10, "random choice", options="a|b"))[0].text)
    [reply] = await sim.command(10, "random member", role=603)
    assert "<@3>" in reply.text and not reply.ephemeral


# -- suggestions and pages -----------------------------------------------------------------------------


async def test_suggestions(sim: Sim) -> None:
    assert "/config utility" in (await sim.command(10, "suggest"))[0].text
    await sim.configure("utility", suggestion_channel_id=701)
    await sim.command(10, "suggest")
    await sim.submit(10, "haftada bir film gecesi olsun")
    [post] = sim.in_channel(701)
    up = next(c for c in post.components if "up" in c["custom_id"])

    async def press(user: int, button: dict) -> None:
        await sim._interact(user, 3, {"custom_id": button["custom_id"], "component_type": 2}, 701, post)

    await press(11, up)
    await press(12, up)
    await press(12, up)
    await press(13, post.components[1])
    assert "👍 1  👎 1" in post.text
    assert "yetkililere" in (await sim.command(11, "suggestion status", id=1, status="accepted"))[0].text
    await sim.command(2, "suggestion status", id=1, status="accepted", response="güzel fikir")
    assert "Kabul edildi" in post.text and post.components == []
    await sim.deliver()
    texts = " ".join(d.text for d in sim.dms(10))
    assert "güzel fikir" in texts and "Katkıcı" in texts  # the badge follows
    assert "**+0**" in (await sim.command(11, "suggestion list", status="accepted"))[0].text


async def test_server_pages(sim: Sim) -> None:
    await sim.configure("utility", server_info="Gece yaşayanların yeri.")
    assert "yetkililere" in (await sim.command(10, "server editpage", page="Kurallar"))[0].text
    await sim.command(2, "server editpage", page="Kurallar")
    await sim.submit(2, "Kırıcı olma.")
    assert "Kırıcı" in (await sim.command(10, "server page", page="KURALLAR"))[0].text
    info = (await sim.command(10, "server info"))[0].text
    assert "Gece yaşayanların" in info and "`kurallar`" in info
    await sim.command(2, "server editpage", page="kurallar")
    assert sim.modal["components"][0]["components"][0]["value"] == "Kırıcı olma."
    await sim.command(2, "server deletepage", page="kurallar")
    assert "Böyle bir sayfa yok" in (await sim.command(10, "server page", page="kurallar"))[0].text
