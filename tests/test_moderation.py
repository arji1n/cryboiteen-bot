from __future__ import annotations

import asyncio
from datetime import timedelta
from unittest.mock import MagicMock

import discord
import pytest
from conftest import GUILD
from sim import Sim, user_payload
from sqlalchemy import select, update

from cryboiteen.counters import MemoryCounters
from cryboiteen.db import Database
from cryboiteen.db import models as m
from cryboiteen.errors import UserError
from cryboiteen.services.automod import AutomodService, invite_codes
from cryboiteen.services.moderation import ModerationService
from cryboiteen.settings import Automod, Raid
from cryboiteen.timeutil import utcnow

ADMIN, MOD, MEMBER, OTHER = 2, 3, 10, 11
REVIEW, LOG = 710, 711


@pytest.fixture
async def staffed(sim: Sim) -> Sim:
    await sim.configure("moderation", review_channel_id=REVIEW)
    await sim.configure("logging", moderation_channel_id=LOG)
    return sim


async def actions(db: Database) -> list[tuple[str, str]]:
    async with db.session() as session:
        rows = (await session.execute(select(m.ModerationAction).order_by(m.ModerationAction.id))).scalars()
        return [(r.action.value, r.status.value) for r in rows]


def message(sim: Sim, author: int, content: str = "selam", mentions=(), channel: int = 700) -> MagicMock:
    result = MagicMock(spec=discord.Message)
    result.author, result.guild, result.content = sim.member(author), sim.guild, content
    result.channel = sim.guild.get_channel(channel)
    result.mentions, result.role_mentions = [sim.member(i) for i in mentions], []
    result.is_system.return_value = False
    return result


# -- permissions -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("command", "options"),
    [
        ("mod warn", {"member": OTHER, "reason": "sebep"}),
        ("mod timeout", {"member": OTHER, "duration": "1h", "reason": "sebep"}),
        ("mod kick", {"member": OTHER, "reason": "sebep"}),
        ("mod softban", {"member": OTHER, "reason": "sebep"}),
        ("mod ban", {"user": OTHER, "reason": "sebep"}),
        ("mod unban", {"user": 77}),
        ("mod purge", {"count": 5}),
        ("mod history", {"user": OTHER}),
        ("mod reports", {}),
    ],
)
async def test_members_cannot_moderate(staffed: Sim, command: str, options: dict) -> None:
    before = len(staffed.requests)
    [reply] = await staffed.command(MEMBER, command, **options)
    assert "izn" in reply.text or "yetkili" in reply.text
    assert staffed.requests[before:] == [] and await actions(staffed.bot.db) == []


async def test_a_moderator_role_is_not_a_way_around_discord_permissions(staffed: Sim) -> None:
    await staffed.configure("permissions", moderator=[613])
    staffed.member(MEMBER)._roles.add(613)
    assert "tertemiz" in (await staffed.command(MEMBER, "mod history", user=OTHER))[0].text
    assert "ban_members" in (await staffed.command(MEMBER, "mod ban", user=OTHER, reason="sebep"))[0].text


async def test_hierarchy(staffed: Sim) -> None:
    for target, expected in ((ADMIN, "daha yüksek"), (MOD, "kendine"), (1, "sahibine"), (500, "Bana mı")):
        [reply] = await staffed.command(MOD, "mod kick", member=target, reason="sebep")
        assert expected in reply.text
    assert staffed.called("DELETE", "/members/") == []


async def test_bot_without_permission_says_so(staffed: Sim) -> None:
    staffed.guild.get_role(601)._permissions = 0
    assert "bana `kick_members`" in (await staffed.command(ADMIN, "mod kick", member=MEMBER, reason="abc"))[0].text


# -- actions -----------------------------------------------------------------------------------------


async def test_ban_is_recorded_logged_and_announced_to_the_member_first(staffed: Sim) -> None:
    [reply] = await staffed.command(
        ADMIN, "mod ban", user=MEMBER, reason="reklam", evidence="https://x.y", delete_days=2
    )
    assert "#1" in reply.text
    [ban] = staffed.called("PUT", f"/bans/{MEMBER}")
    assert ban == {"delete_message_seconds": 172800}
    paths = [path for _, path, _ in staffed.requests]
    assert paths.index(f"/channels/{MEMBER + 8000}/messages") < next(i for i, p in enumerate(paths) if "/bans/" in p)
    assert "reklam" in staffed.in_channel(LOG)[0].text
    assert await actions(staffed.bot.db) == [("ban", "done")]


async def test_failed_action_is_recorded_as_failed(staffed: Sim) -> None:
    staffed.fail["DELETE /members/"] = (403, 50013)
    [reply] = await staffed.command(ADMIN, "mod kick", member=MEMBER, reason="sebep")
    assert "kabul etmedi" in reply.text
    assert await actions(staffed.bot.db) == [("kick", "failed")]
    assert staffed.in_channel(LOG) == []
    assert "başarısız" in (await staffed.command(ADMIN, "mod history", user=MEMBER))[0].text


async def test_banning_someone_with_closed_dms_still_works(staffed: Sim) -> None:
    staffed.fail["POST /users/@me/channels"] = (403, 50007)
    await staffed.command(ADMIN, "mod ban", user=MEMBER, reason="sebep")
    assert await actions(staffed.bot.db) == [("ban", "done")]


async def test_timeout_softban_and_unban(staffed: Sim) -> None:
    await staffed.command(MOD, "mod timeout", member=MEMBER, duration="2sa", reason="sakinleş")
    assert staffed.called("PATCH", f"/members/{MEMBER}")[0]["communication_disabled_until"]
    assert "28d" in (await staffed.command(MOD, "mod timeout", member=MEMBER, duration="60d", reason="abc"))[0].text
    await staffed.command(MOD, "mod softban", member=MEMBER, reason="spam")
    assert staffed.called("PUT", "/bans/") and len(staffed.called("DELETE", "/bans/")) == 1
    await staffed.command(MOD, "mod unban", user=77)
    assert await actions(staffed.bot.db) == [("timeout", "done"), ("softban", "done"), ("unban", "done")]


async def test_purge(staffed: Sim) -> None:
    now = utcnow()
    staffed.history[700] = [
        {"id": str(discord.utils.time_snowflake(now - timedelta(minutes=i)) + i), "channel_id": "700",
         "author": user_payload(MEMBER if i % 2 else OTHER), "content": "x", "timestamp": now.isoformat(),
         "edited_timestamp": None, "tts": False, "mention_everyone": False, "mentions": [], "mention_roles": [],
         "attachments": [], "embeds": [], "pinned": i == 3, "type": 0} for i in range(1, 8)
    ]  # fmt: skip
    [reply] = await staffed.command(MOD, "mod purge", count=50, member=MEMBER)
    assert "3 mesaj" in reply.text  # 1, 5 and 7; 3 is pinned
    assert len(staffed.called("POST", "/bulk-delete")[0]["messages"]) == 3
    assert "3" in staffed.in_channel(LOG)[0].text


# -- warnings ----------------------------------------------------------------------------------------


async def test_threshold_asks_a_human(staffed: Sim) -> None:
    for _ in range(3):
        await staffed.command(MOD, "mod warn", member=MEMBER, reason="kural")
    assert staffed.called("PATCH", "/members/") == []
    [suggestion] = staffed.in_channel(REVIEW)
    assert "Susturma (1h)" in suggestion.text
    assert "izn" in (await staffed.click(OTHER, suggestion, "Öneriyi uygula"))[0].text
    await staffed.click(MOD, suggestion, "Öneriyi uygula")
    assert len(staffed.called("PATCH", f"/members/{MEMBER}")) == 1
    assert suggestion.components == []


async def test_threshold_can_be_automatic(staffed: Sim) -> None:
    await staffed.configure("moderation", warning_thresholds=["1:kick"], auto_apply_thresholds=True)
    await staffed.command(MOD, "mod warn", member=MEMBER, reason="kural")
    assert await actions(staffed.bot.db) == [("warn", "done"), ("kick", "done")]


async def test_warnings_expire_and_can_be_revoked(db: Database, config_service, notifications) -> None:
    service = ModerationService(db, config_service, notifications)
    results = await asyncio.gather(*(service.warn(GUILD, 1, 2, "x") for _ in range(3)))
    assert sorted(r.active for r in results) == [1, 2, 3]
    assert sum(r.threshold is not None for r in results) == 1
    await service.revoke_warning(results[0].action.id)
    assert await service.active_warnings(GUILD, 2) == 2
    async with db.session() as session:
        await session.execute(update(m.MemberWarning).values(expires_at=utcnow()))
    assert await service.active_warnings(GUILD, 2) == 0


# -- appeals -----------------------------------------------------------------------------------------


async def test_banned_member_appeals_by_dm(staffed: Sim) -> None:
    await staffed.command(ADMIN, "mod ban", user=MEMBER, reason="yanlış anlaşılma")
    [notice] = staffed.dms(MEMBER)
    assert await_text(await staffed.click(OTHER, notice, "İtiraz et", dm=True)) == "Öyle bir kayıt bulamadım."
    await staffed.click(MEMBER, notice, "İtiraz et", dm=True)
    await staffed.submit(MEMBER, "o ben değildim, kuzenimdi", dm=True, channel=notice.channel_id)
    assert "zaten itiraz" in (await staffed.click(MEMBER, notice, "İtiraz et", dm=True))[0].text
    [review] = staffed.in_channel(REVIEW)
    assert "kuzenimdi" in review.text
    await staffed.click(MOD, review, "Kabul et")
    assert len(staffed.called("DELETE", f"/bans/{MEMBER}")) == 1
    await staffed.deliver()
    assert "geri aldı" in staffed.dms(MEMBER)[-1].text


def await_text(replies) -> str:
    return replies[0].payload["embeds"][0]["description"]


async def test_accepted_warning_appeal_revokes_it(staffed: Sim) -> None:
    await staffed.command(MOD, "mod warn", member=MEMBER, reason="kural")
    await staffed.deliver()
    await staffed.click(MEMBER, staffed.dms(MEMBER)[0], "İtiraz et", dm=True)
    await staffed.submit(MEMBER, "haksızlık bu, bakın", dm=True)
    service = staffed.bot.get_cog("Moderation").service
    [review] = staffed.in_channel(REVIEW)
    assert "yetkili" in (await staffed.click(OTHER, review, "Kabul et"))[0].text
    assert await service.active_warnings(GUILD, MEMBER) == 1
    await staffed.click(MOD, review, "Kabul et")
    assert await service.active_warnings(GUILD, MEMBER) == 0


# -- reports -----------------------------------------------------------------------------------------


async def test_report_is_confidential(staffed: Sim) -> None:
    [reply] = await staffed.command(MEMBER, "mod report", member=OTHER, reason="beni rahatsız ediyor")
    assert reply.ephemeral
    [report] = staffed.in_channel(REVIEW)
    assert "rahatsız" in report.text
    assert staffed.in_channel(700) == staffed.in_channel(LOG) == []
    assert "yetkili" in (await staffed.click(OTHER, report, "Üstlen"))[0].text
    await staffed.click(MOD, report, "Üstlen")
    assert "İnceleniyor" in report.text
    await staffed.click(MOD, report, "Çözüldü")
    assert report.components == []
    await staffed.deliver()
    assert len(staffed.dms(MEMBER)) == 1 and staffed.dms(OTHER) == []


async def test_report_limits(staffed: Sim) -> None:
    assert "kendine" in (await staffed.command(MEMBER, "mod report", member=MEMBER, reason="kendim"))[0].text
    for _ in range(5):
        await staffed.command(MEMBER, "mod report", member=OTHER, reason="tekrar")
    assert "5 bildirimin" in (await staffed.command(MEMBER, "mod report", member=OTHER, reason="tekrar"))[0].text


# -- automod -----------------------------------------------------------------------------------------


def test_invites_are_recognised() -> None:
    assert invite_codes("gel https://discord.gg/AbC ve discord.com/invite/x-y") == {"abc", "x-y"}
    assert invite_codes("discord.com/channels/1/2 ve https://example.com/invite/abc") == set()
    conf = Automod(block_invites=True, allowed_invites=["https://discord.gg/Dost", "ortak"])
    assert AutomodService.content_rule(conf, "discord.gg/dost discord.gg/ORTAK", 0) is None
    assert AutomodService.content_rule(conf, "discord.gg/baska", 0) == "invite"


async def test_flood_and_repetition() -> None:
    clock = [0.0]
    service = AutomodService(MemoryCounters(clock=lambda: clock[0]))
    conf = Automod(flood_messages=5, flood_seconds=5, duplicate_messages=3)

    async def say(text: str, user: int = 1) -> str | None:
        clock[0] += 0.5
        return await service.message_rule(conf, 1, user, text, 0)

    assert [await say(f"mesaj {i}") for i in range(5)] == [None] * 4 + ["flood"]
    assert await say("başkası", user=2) is None
    clock[0] += 100
    results = []
    for text in ("Bedava nitro", "bedava  NITRO", "BEDAVA nitro"):
        clock[0] += 6
        results.append(await say(text))
    assert results == [None, None, "duplicate"]
    assert await service.message_rule(Automod(flood_messages=0, duplicate_messages=0), 1, 1, "x" * 9, 0) is None


async def test_automod_removes_and_flags_but_never_punishes(staffed: Sim) -> None:
    await staffed.configure("automod", enabled=True, block_invites=True)
    spam = message(staffed, MEMBER, "gelin discord.gg/spam")
    await staffed.fire("message", spam)
    await staffed.fire("message", message(staffed, MEMBER, "gelin discord.gg/spam2"))
    spam.delete.assert_awaited_once()
    [flag] = staffed.in_channel(REVIEW)  # the second one within a minute is deleted quietly
    assert "Davet bağlantısı" in flag.text and await actions(staffed.bot.db) == []
    await staffed.deliver()
    assert "Davet bağlantısı" in staffed.dms(MEMBER)[0].text
    assert "izn" in (await staffed.click(OTHER, flag, "1 saat sustur"))[0].text
    await staffed.click(MOD, flag, "1 saat sustur")
    assert await actions(staffed.bot.db) == [("timeout", "done")] and flag.components == []


async def test_flag_stays_open_when_the_action_fails(staffed: Sim) -> None:
    await staffed.configure("automod", enabled=True, mention_limit=2)
    await staffed.fire("message", message(staffed, MEMBER, "hey", mentions=[11, 12]))
    [flag] = staffed.in_channel(REVIEW)
    staffed.fail["PATCH /members/"] = (500, 0)
    assert "kabul etmedi" in (await staffed.click(MOD, flag, "1 saat sustur"))[0].text
    staffed.fail.clear()
    await staffed.click(MOD, flag, "1 saat sustur")
    assert [s for _, s in await actions(staffed.bot.db)] == ["failed", "done"]


async def test_automod_exemptions(staffed: Sim) -> None:
    await staffed.configure(
        "automod", enabled=True, block_invites=True, exempt_role_ids=[613], exempt_channel_ids=[701]
    )
    staffed.member(OTHER)._roles.add(613)
    text = "discord.gg/abc"
    for item in (
        message(staffed, MOD, text),
        message(staffed, OTHER, text),
        message(staffed, MEMBER, text, channel=701),
    ):
        await staffed.fire("message", item)
        item.delete.assert_not_called()
    await staffed.configure("modules", moderation=False)
    item = message(staffed, MEMBER, text)
    await staffed.fire("message", item)
    item.delete.assert_not_called()


# -- raids -------------------------------------------------------------------------------------------


async def test_raid_alert_once(staffed: Sim) -> None:
    await staffed.configure("raid", enabled=True, joins=3, suspicious_account_days=0)
    for user in range(10, 16):
        await staffed.fire("member_join", staffed.member(user))
    [alert] = staffed.in_channel(REVIEW)
    assert staffed.called("PUT", "/incident-actions") == []
    assert "manage_guild" in (await staffed.click(MOD, alert, "Davetleri durdur"))[0].text
    await staffed.click(ADMIN, alert, "Davetleri durdur")
    assert staffed.called("PUT", "/incident-actions")[0]["invites_disabled_until"]
    assert alert.button("Davetleri aç")


async def test_raid_detection_counts_per_server() -> None:
    service, conf = AutomodService(MemoryCounters()), Raid(joins=3)
    assert [await service.is_raid(conf, g) for g in (1, 2, 1, 2, 1, 1)] == [False] * 4 + [True, False]


async def test_new_accounts_are_pointed_out(staffed: Sim) -> None:
    await staffed.configure("raid", enabled=True, suspicious_account_days=7)
    new_id = discord.utils.time_snowflake(utcnow() - timedelta(days=1))
    new = discord.Member(data=staffed.member_payload(new_id), guild=staffed.guild, state=staffed.bot._connection)
    await staffed.fire("member_join", new)
    await staffed.fire("member_join", staffed.member(MEMBER))
    [note] = staffed.in_channel(REVIEW)
    assert str(new_id) in note.text


def test_user_errors_are_not_bugs() -> None:
    assert UserError("x").key == "error.x" and UserError("a.b").key == "a.b"
