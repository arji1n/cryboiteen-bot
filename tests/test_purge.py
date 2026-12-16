"""/purge: who may use it, what it deletes, and that it never claims more than it did."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import discord
import pytest
from sim import SEND, VIEW, Sim
from sqlalchemy import select

from cryboiteen.db import models as m
from cryboiteen.services.privacy import PrivacyService
from cryboiteen.timeutil import utcnow
from cryboiteen.ui.theme import COLOURS

DAY, OLD = timedelta(days=1), timedelta(days=40)
MANAGE_MESSAGES, HISTORY, CONNECT = 1 << 13, 1 << 16, 1 << 20
TARGET = 10


@pytest.fixture
async def mod(sim: Sim) -> Sim:
    await sim.configure("logging", moderation_channel_id=712)
    sim.bot.get_cog("Purge").pause = 0
    return sim


async def finished(sim: Sim) -> None:
    await asyncio.gather(*sim.bot.get_cog("Purge")._tasks.values())


async def confirm(sim: Sim, user: int = 2, target: int = TARGET, name: str | None = None, **options):
    [question] = await sim.command(user, "purge", user=target, **options)
    await sim.click(user, question, "Devam et")
    return await sim.submit(user, name or f"user{target}")


async def the_purge(sim: Sim) -> m.Purge:
    async with sim.bot.db.session() as session:
        return (await session.execute(select(m.Purge))).scalar_one()


def left(sim: Sim, channel: int, user: int = TARGET) -> int:
    return sum(x["author"]["id"] == str(user) for x in sim.history.get(channel, []))


async def test_deletes_everything_everywhere(mod: Sim) -> None:
    for _ in range(130):
        mod.wrote(700, TARGET, DAY)
        mod.wrote(700, 11, DAY)
    for _ in range(3):
        mod.wrote(701, TARGET, OLD)  # too old for bulk deletion
    mod.wrote(721, TARGET, DAY)  # voice channel chat
    mod.add_thread(800, 700, archived=False)
    mod.add_thread(801, 700, archived=True)
    mod.add_thread(802, 700, archived=True, private=True)
    for thread in (800, 801, 802):
        mod.wrote(thread, TARGET, OLD)
        mod.wrote(thread, 11, OLD)
    # A pointer to the message the thread was started from, and a webhook that looks like the member
    mod.wrote(800, TARGET, OLD, type=21)
    mod.wrote(701, TARGET, DAY, webhook_id="5")

    [progress] = await confirm(mod, reason="spam yaptı")
    assert progress.ephemeral and "siliniyor" in progress.text
    await finished(mod)
    assert "Silme işlemi bitti" in progress.text and "137 mesajın hepsi silindi" in progress.text
    assert left(mod, 700) == 0 and left(mod, 700, 11) == 130 and left(mod, 721) == 0
    assert left(mod, 701) == 1 and left(mod, 800) == 1  # the webhook and the pointer
    assert left(mod, 801) == left(mod, 802) == 0 and left(mod, 801, 11) == 1
    assert mod.threads[801]["thread_metadata"]["archived"] and mod.threads[802]["thread_metadata"]["archived"]

    row = await the_purge(mod)
    assert (row.status, row.found, row.deleted, row.failed) == ("done", 137, 137, 0)
    [log] = mod.in_channel(712)
    assert "137" in log.text and "<@2>" in log.text and "spam yaptı" in log.text
    async with mod.bot.db.session() as session:
        actions = (await session.execute(select(m.AuditLog.action).order_by(m.AuditLog.id))).scalars().all()
        assert actions[-2:] == ["purge.start", "purge.finish"]
        action = (await session.execute(select(m.ModerationAction))).scalar_one()
        assert action.action == "purge" and action.target_id == TARGET and action.status == "done"
        stored = str([dict(r) for r in (await session.execute(select(m.Purge.__table__))).mappings()])
    assert "gizli" not in stored + str(action.evidence) + log.text
    await mod.deliver()
    assert mod.dms(2) == []  # the answer was shown, no need to write again


async def test_who_may_use_it(mod: Sim) -> None:
    assert "yetkililere" in (await mod.command(TARGET, "purge", user=11))[0].text
    assert "yetkililere" in (await mod.command(3, "purge", user=TARGET))[0].text  # a moderator is not enough
    await mod.configure("permissions", admin=[610])
    mod.member(12)._roles.add(610)
    assert "manage_messages" in (await mod.command(12, "purge", user=TARGET))[0].text  # nor is a bot role alone
    assert "Bana mı" in (await mod.command(2, "purge", user=500))[0].text
    assert "sahibine" in (await mod.command(2, "purge", user=1))[0].text
    mod.member(12)._roles.add(602)
    assert "eşit ya da daha yüksek" in (await mod.command(2, "purge", user=12))[0].text
    assert "silinsin mi" in (await mod.command(1, "purge", user=12))[0].text
    assert "silinsin mi" in (await mod.command(2, "purge", user=2))[0].text
    assert "Sunucuda değil" in (await mod.command(2, "purge", user=4040))[0].text


async def test_confirmation(mod: Sim) -> None:
    mod.wrote(700, TARGET, DAY)
    [question] = await mod.command(2, "purge", user=TARGET)
    assert "`user10`" in question.text and "`10`" in question.text and "10 kanal" not in question.text
    await mod.click(2, question, "Vazgeç")
    assert "Vazgeçildi" in question.text
    assert "eşleşmedi" in (await confirm(mod, name="user11"))[0].text
    # someone else cannot press the button, and lost rights count until the very end
    [question] = await mod.command(2, "purge", user=TARGET)
    await mod.click(2, question, "Devam et")
    mod.member(2)._roles.remove(602)
    assert "yetkililere" in (await mod.submit(2, "user10"))[0].text
    assert left(mod, 700) == 1
    async with mod.bot.db.session() as session:
        assert (await session.execute(select(m.Purge))).first() is None


async def test_reports_what_it_could_not_delete(mod: Sim) -> None:
    first, second = mod.wrote(700, TARGET, OLD), mod.wrote(700, TARGET, OLD)
    mod.wrote(710, TARGET, OLD)
    mod.wrote(701, TARGET, DAY)
    mod.fail[f"DELETE /channels/700/messages/{first}"] = (403, 50021)  # Discord does not allow this one
    mod.fail[f"DELETE /channels/700/messages/{second}"] = (503, 0)  # and keeps failing here
    mod.fail["GET /channels/710/messages"] = (403, 50001)
    mod.guild.get_role(601)._permissions = VIEW | SEND | HISTORY | MANAGE_MESSAGES | (1 << 14) | CONNECT
    me = discord.PermissionOverwrite(view_channel=False)
    mod.guild.get_channel(711)._overwrites = [
        discord.abc._Overwrites({"id": 500, "type": 1, "allow": "0", "deny": str(me.pair()[1].value)})
    ]
    [progress] = await confirm(mod)
    await finished(mod)
    row = await the_purge(mod)
    assert (row.found, row.deleted, row.failed) == (3, 1, 2)
    assert {710, 711} <= set(row.skipped)
    assert "Her şey silinmedi" in progress.text and "2 tanesi duruyor" in progress.text
    assert "<#711>" in progress.text and "Alt Başlıkları Yönet" in progress.text
    assert progress.payload["embeds"][0]["color"] != COLOURS["success"]


async def test_bulk_deletion_falls_back_to_single(mod: Sim) -> None:
    ids = [mod.wrote(700, TARGET, DAY) for _ in range(5)]
    mod.fail["POST /channels/700/messages/bulk-delete"] = (400, 50034)
    mod.fail[f"DELETE /channels/700/messages/{ids[2]}"] = (403, 50021)
    await confirm(mod)
    await finished(mod)
    row = await the_purge(mod)
    assert (row.found, row.deleted, row.failed) == (5, 4, 1) and left(mod, 700) == 1


async def test_nothing_found(mod: Sim) -> None:
    [progress] = await confirm(mod)
    await finished(mod)
    assert "mesaj bulamadım" in progress.text


async def test_stop_and_one_at_a_time(mod: Sim, monkeypatch) -> None:
    for _ in range(5):
        mod.wrote(700, TARGET, OLD)
    cog = mod.bot.get_cog("Purge")
    gate, reached, original = asyncio.Event(), asyncio.Event(), cog._delete_one

    async def slow(purge, message):
        await original(purge, message)
        if purge.deleted == 2:
            reached.set()
            await gate.wait()

    monkeypatch.setattr(cog, "_delete_one", slow)
    [progress] = await confirm(mod)
    await asyncio.wait_for(reached.wait(), 5)
    assert "başka birinin" in (await mod.command(2, "purge", user=11))[0].text
    [again] = await mod.command(2, "purge", user=TARGET)  # asking again shows the same one
    assert "siliniyor" in again.text
    assert "yetkililere" in (await mod.click(TARGET, progress, "Durdur"))[0].text
    assert "Durduruyorum" in (await mod.click(2, progress, "Durdur"))[0].text
    gate.set()
    await finished(mod)
    assert "tamamlanmadan durdu" in again.text and "5 mesajdan 2 tanesi" in again.text
    row = await the_purge(mod)
    assert row.status == "stopped" and left(mod, 700) == 3
    assert "ilgilenilmiş" in (await mod.click(2, progress, "Durdur"))[0].text


async def test_continues_after_a_restart(mod: Sim, db) -> None:
    for _ in range(4):
        mod.wrote(700, TARGET, OLD)
        mod.wrote(701, TARGET, OLD)
    cog = mod.bot.get_cog("Purge")
    places = [700, 701]
    job = await cog.service.start(
        mod.guild_id, 2, TARGET, "x", queue=places, skipped=[],
        cutoff=discord.utils.time_snowflake(utcnow(), high=True),
    )  # fmt: skip
    job[0].found = job[0].deleted = 7
    await cog.service.save(job[0])
    history = mod.history
    await mod.stop()
    fresh = Sim(db, mod.guild_id)
    await fresh.start()
    try:
        fresh.history = history
        await fresh.fire("ready")
        await finished(fresh)
        row = await the_purge(fresh)
        assert (row.status, row.found, row.deleted) == ("done", 15, 15)
        assert left(fresh, 700) == left(fresh, 701) == 0
        await fresh.deliver()  # the reply belongs to the old process, so the result comes as a message
        assert "15 mesajın hepsi silindi" in fresh.dms(2)[0].text
    finally:
        await fresh.bot.scheduler.stop()
        await fresh.stop()


async def test_does_not_continue_for_someone_who_lost_their_rights(mod: Sim) -> None:
    mod.wrote(700, TARGET, OLD)
    cog = mod.bot.get_cog("Purge")
    await cog.service.start(
        mod.guild_id, 2, TARGET, "x", queue=[700], skipped=[],
        cutoff=discord.utils.time_snowflake(utcnow(), high=True),
    )  # fmt: skip
    mod.member(2)._roles.remove(602)
    await cog.on_ready()
    await finished(mod)
    assert (await the_purge(mod)).status == "stopped" and left(mod, 700) == 1


async def test_interrupted_by_a_bug_can_be_picked_up(mod: Sim, monkeypatch, caplog) -> None:
    mod.wrote(700, TARGET, OLD)
    cog = mod.bot.get_cog("Purge")
    with monkeypatch.context() as patch:
        patch.setattr(cog, "_page", None)
        await confirm(mod)
        await finished(mod)
    assert "purge interrupted" in caplog.text and (await the_purge(mod)).status == "active"
    progress, *_ = await mod.command(2, "purge", user=TARGET)
    await finished(mod)
    assert (await the_purge(mod)).status == "done" and left(mod, 700) == 0
    assert "silin" in progress.text


async def test_places_that_disappear(mod: Sim) -> None:
    cog = mod.bot.get_cog("Purge")
    job = await cog.service.start(
        mod.guild_id, 2, TARGET, "x", queue=[999, 700], skipped=[],
        cutoff=discord.utils.time_snowflake(utcnow(), high=True),
    )  # fmt: skip
    mod.wrote(700, TARGET, DAY)
    cog._launch(job)
    await finished(mod)
    row = await the_purge(mod)
    assert (row.places, row.deleted, row.skipped) == (2, 1, [])


async def test_private_thread_out_of_reach_does_not_stop_the_rest(mod: Sim) -> None:
    mod.add_thread(802, 700, archived=True, private=True)
    mod.fail["GET /channels/802"] = (403, 50001)
    mod.wrote(701, TARGET, DAY)
    [progress] = await confirm(mod)
    await finished(mod)
    row = await the_purge(mod)
    assert (row.status, row.deleted, row.skipped) == ("done", 1, [802])
    assert "Her şey silinmedi" in progress.text


async def test_long_archived_thread_is_opened_once(mod: Sim) -> None:
    mod.add_thread(801, 700, archived=True)
    for _ in range(230):
        mod.wrote(801, TARGET, DAY)
    await confirm(mod)
    await finished(mod)
    row = await the_purge(mod)
    assert (row.found, row.deleted, row.failed) == (230, 230, 0)
    assert [b["archived"] for b in mod.called("PATCH", "/channels/801")] == [False, True]


async def test_no_usable_channel(mod: Sim) -> None:
    mod.guild.get_role(601)._permissions = VIEW | SEND
    assert "silebileceğim bir kanal yok" in (await mod.command(2, "purge", user=TARGET))[0].text


async def test_old_records_are_removed(mod: Sim) -> None:
    await confirm(mod)
    await finished(mod)
    await PrivacyService(mod.bot.db).retention(utcnow() + timedelta(days=31))
    async with mod.bot.db.session() as session:
        assert (await session.execute(select(m.Purge))).first() is None
        assert (await session.execute(select(m.ModerationAction))).first()  # the case itself stays


async def test_temporary_search_errors_are_retried(mod: Sim, monkeypatch) -> None:
    mod.wrote(700, TARGET, DAY)
    cog = mod.bot.get_cog("Purge")
    original, calls = cog._page, []

    async def flaky(purge, place, target_id):
        calls.append(place.id)
        if len(calls) < 3:
            raise TimeoutError
        return await original(purge, place, target_id)

    monkeypatch.setattr(cog, "_page", flaky)
    await confirm(mod)
    await finished(mod)
    row = await the_purge(mod)
    assert calls[:3] == [700] * 3 and (row.deleted, row.skipped) == (1, [])


async def test_many_old_messages(mod: Sim) -> None:
    for _ in range(25):
        mod.wrote(700, TARGET, OLD)
    [progress] = await confirm(mod)
    await finished(mod)
    assert "25 mesajın hepsi silindi" in progress.text
    assert len(mod.called("DELETE", "/channels/700/messages/")) == 25
