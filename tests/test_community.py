from __future__ import annotations

import json
from datetime import timedelta

import discord
import pytest
from conftest import GUILD
from sim import Sim, role_payload
from sqlalchemy import select

from cryboiteen import i18n
from cryboiteen.db import Database
from cryboiteen.db import models as m
from cryboiteen.errors import NotFound, UserError
from cryboiteen.services.common import to_id
from cryboiteen.services.connections import ConnectionService
from cryboiteen.services.privacy import PrivacyService
from cryboiteen.services.profiles import ProfileService
from cryboiteen.timeutil import utcnow

SKILL, INTEREST = m.AttributeKind.SKILL, m.AttributeKind.INTEREST


# -- profiles ----------------------------------------------------------------------------------------


async def test_profile_from_creation_to_reset(sim: Sim) -> None:
    assert "/profile edit" in (await sim.command(10, "profile view"))[0].text
    await sim.command(10, "profile edit")
    [card] = await sim.submit(10, "Ece", "gece üretirim")
    assert "Ece" in card.text and card.ephemeral
    await sim.command(10, "profile edit", section="tags")
    [card] = await sim.submit(10, "anime, Ramen", "", "prodüksiyon", "miksaj")
    assert "`anime` `Ramen`" in card.text and "gece üretirim" in card.text
    # editing one list keeps equal values and replaces the rest
    await sim.command(10, "profile edit", section="tags")
    assert sim.modal["components"][0]["components"][0]["value"] == "anime, Ramen"
    [card] = await sim.submit(10, "ramen, kaykay", "", "", "")
    assert "`ramen` `kaykay`" in card.text and "miksaj" not in card.text
    [seen] = await sim.command(11, "profile view", member=10)
    assert "Ece" in seen.text

    [question] = await sim.command(10, "profile reset")
    await sim.click(10, question, "Vazgeç")
    assert "Ece" in (await sim.command(11, "profile view", member=10))[0].text
    [question] = await sim.command(10, "profile reset")
    await sim.click(10, question, "Profilimi sıfırla")
    assert "Ece" not in (await sim.command(11, "profile view", member=10))[0].text


async def test_profile_context_menu_and_english(sim: Sim) -> None:
    await ProfileService(sim.bot.db).update(GUILD, 10, biography="hi")
    await sim.command(11, "preferences language", language="en")
    [card] = await sim.menu(11, "Profile", 10)
    assert "Profile since" in card.text


async def test_profile_visibility(db: Database, notifications) -> None:
    profiles, connections = ProfileService(db), ConnectionService(db, notifications)
    await profiles.update(GUILD, 1, {SKILL: ["Mixing"]}, biography="x")
    assert await profiles.visible(GUILD, 2, 1)
    await profiles.update(GUILD, 1, visibility=m.Visibility.CONNECTIONS)
    assert await profiles.visible(GUILD, 2, 1) is None
    assert await profiles.search(GUILD, 2, text="mix") == []
    await connections.request(GUILD, 2, 1, "two")
    assert await profiles.visible(GUILD, 2, 1) is None  # a pending request opens nothing
    await connections.respond(GUILD, 1, 2, accept=True)
    assert await profiles.visible(GUILD, 2, 1)
    assert [p.user_id for p in await profiles.search(GUILD, 2, text="mix")] == [1]
    await profiles.update(GUILD, 1, visibility=m.Visibility.PRIVATE)
    assert await profiles.visible(GUILD, 2, 1) is None
    assert await profiles.visible(GUILD, 1, 1)


async def test_blocking_hides_both_ways(db: Database, notifications) -> None:
    profiles, connections = ProfileService(db), ConnectionService(db, notifications)
    for user in (1, 2):
        await profiles.update(GUILD, user, {SKILL: ["Mixing"]})
    await connections.block(1, 2)
    for a, b in ((1, 2), (2, 1)):
        assert await profiles.visible(GUILD, a, b) is None
        assert await profiles.search(GUILD, a, text="mixing") == []
        with pytest.raises(UserError, match="cannot_connect"):
            await connections.request(GUILD, a, b, "x")
    await connections.unblock(1, 2)
    assert await profiles.visible(GUILD, 2, 1)


async def test_directory_search(db: Database) -> None:
    profiles = ProfileService(db)
    await profiles.update(GUILD, 1, {SKILL: ["İllüstrasyon"], INTEREST: ["rap"]})
    await profiles.update(
        GUILD, 2, {INTEREST: ["illüstrasyon", "Rap"]}, collab_preference=m.CollabPreference.MUSIC_ONLY
    )

    async def ids(**kwargs) -> list[int]:
        return sorted(p.user_id for p in await profiles.search(GUILD, 9, **kwargs))

    assert await ids(text="ILLÜSTRASYON") == [1, 2]
    assert await ids(text="illüst", kind=SKILL) == [1]
    assert await ids(collab=m.CollabPreference.MUSIC_ONLY) == [2]
    assert await ids(text="%") == []  # wildcards are plain text
    assert await ids() == [1, 2]
    assert await profiles.search(GUILD + 1, 9, text="rap") == []  # other servers see nothing


async def test_shared_interests(sim: Sim) -> None:
    profiles = ProfileService(sim.bot.db)
    await profiles.update(GUILD, 10, {INTEREST: ["rap", "anime"], SKILL: ["mix"]})
    await profiles.update(GUILD, 11, {INTEREST: ["Anime"]})
    await profiles.update(GUILD, 12, {INTEREST: ["Rap"], SKILL: ["Mix"]})
    await profiles.update(GUILD, 13, {INTEREST: ["tarih"]})
    assert [(u, sorted(v)) for u, v in await profiles.shared(GUILD, 10)] == [(12, ["Mix", "Rap"]), (11, ["Anime"])]
    [card] = await sim.command(10, "directory shared")
    assert card.text.index("<@12>") < card.text.index("<@11>")


async def test_directory_paging_and_connect_button(sim: Sim) -> None:
    profiles = ProfileService(sim.bot.db)
    for user in (11, 12):
        await profiles.update(GUILD, user, {INTEREST: ["rap"]}, biography=f"bio{user}")
    [page] = await sim.command(10, "directory search", text="rap")
    assert "bio12" in page.text and page.button("1 / 2")
    [page] = await sim.click(10, page, "▶")
    assert "bio11" in page.text
    [reply] = await sim.click(10, page, "Bağlantı kur")
    assert "<@11>" in reply.text
    await sim.deliver()
    assert "connect requests" in sim.dms(11)[0].text
    [request] = await sim.command(11, "connect requests")
    await sim.click(11, request, "Kabul et")
    assert "<@11>" in (await sim.command(10, "connect list"))[0].text
    # somebody else's private pager ignores strangers
    assert await sim.click(12, page, "◀") == []


async def test_crossed_requests_connect(db: Database, notifications) -> None:
    service = ConnectionService(db, notifications)
    assert await service.request(GUILD, 1, 2, "a") == "pending"
    with pytest.raises(UserError, match="already_requested"):
        await service.request(GUILD, 1, 2, "a")
    with pytest.raises(UserError):  # you cannot accept your own request
        await service.respond(GUILD, 1, 2, accept=True)
    assert await service.request(GUILD, 2, 1, "b") == "accepted"
    await service.remove(GUILD, 1, 2)
    assert (await service.overview(GUILD, 1)) == ([], [])


# -- introductions -----------------------------------------------------------------------------------


async def test_introduction_is_posted_then_edited_in_place(sim: Sim) -> None:
    assert "/config" in (await sim.command(10, "introduce"))[0].text
    await sim.configure("introductions", channel_id=701)
    await sim.command(10, "introduce")
    await sim.submit(10, "Ece", "çizerim")
    [post] = sim.in_channel(701)
    assert "çizerim" in post.text
    await sim.command(10, "introduce")
    assert sim.modal["components"][1]["components"][0]["value"] == "çizerim"
    await sim.submit(10, "Ece", "artık bestelerim")
    [post] = sim.in_channel(701)
    assert "bestelerim" in post.text
    assert "bestelerim" in (await sim.command(11, "introduction archive"))[0].text
    await sim.command(10, "introduction remove")
    assert sim.in_channel(701) == []


async def test_introduction_approval(sim: Sim) -> None:
    await sim.configure(
        "introductions", channel_id=701, review_channel_id=710, approval_required=True, questions=["Ad?"]
    )
    await sim.command(10, "introduce")
    await sim.submit(10, "Ece")
    assert sim.in_channel(701) == []
    assert "henüz bir şey yok" in (await sim.command(11, "introduction view", member=10))[0].text
    [review] = sim.in_channel(710)
    [denied] = await sim.click(11, review, "Onayla")
    assert "yetkili" in denied.text and sim.in_channel(701) == []
    [done] = await sim.click(2, review, "Onayla")
    assert "<@2>" in done.text and done.components == []
    assert "Ece" in sim.in_channel(701)[0].text
    await sim.deliver()
    assert len(sim.dms(10)) == 1
    assert "<@2>" not in sim.dms(10)[0].text


# -- roles -------------------------------------------------------------------------------------------


async def make_panel(sim: Sim, *roles: int, max_choices: int = 0):
    await sim.command(2, "rolepanel create", category="music", title="Enstrüman", max_choices=max_choices)
    for role in roles:
        await sim.command(2, "rolepanel add", panel=1, role=role)
    await sim.command(2, "rolepanel post", panel=1, channel=701)
    return sim.in_channel(701)[0]


async def test_role_panel(sim: Sim) -> None:
    post = await make_panel(sim, 610, 611)
    [picker] = await sim.click(10, post, "Rollerini seç")
    first, second = picker.components
    assert picker.ephemeral and {first["style"], second["style"]} == {2}
    await sim.click(10, picker, first["label"])  # one press is enough
    assert sim.member(10).get_role(610) and "+ <@&610>" in picker.text
    assert [c["style"] for c in picker.components] == [3, 2]
    await sim.click(10, picker, second["label"])
    assert sim.member(10).get_role(610) and sim.member(10).get_role(611)
    await sim.click(10, picker, first["label"])
    assert sim.member(10).get_role(611) and not sim.member(10).get_role(610)
    assert "− <@&610>" in picker.text and [c["style"] for c in picker.components] == [2, 3]
    async with sim.bot.db.session() as session:
        assert (await session.execute(select(m.UserRole.role_id))).scalars().all() == [611]


async def test_role_panel_cannot_hand_out_power(sim: Sim) -> None:
    await sim.command(2, "rolepanel create", category="other", title="x")
    assert "yönetim yetkisi" in (await sim.command(2, "rolepanel add", panel=1, role=612))[0].text
    assert "yetkili" in (await sim.command(3, "rolepanel add", panel=1, role=610))[0].text
    assert "yetkili" in (await sim.command(10, "rolepanel add", panel=1, role=610))[0].text
    post = await make_panel_existing(sim)
    [menu] = await sim.click(10, post, "Rollerini seç")
    # the role gains staff permissions after it was put on the panel
    sim.guild.get_role(610)._permissions = 1 << 5
    [refused] = await sim.click(10, menu, menu.components[0]["label"])
    assert "yönetim yetkisi" in refused.text and not sim.member(10).get_role(610)


async def test_role_panel_is_updated_and_deleted(sim: Sim) -> None:
    post = await make_panel(sim, 610, 611)
    await sim.command(2, "rolepanel remove", panel=1, role=610)
    [menu] = await sim.click(10, post, "Rollerini seç")
    assert [c["custom_id"] for c in menu.components] == ["cb:b:role.toggle:1:611"]
    assert "emoji" in (await sim.command(2, "rolepanel add", panel=1, role=613, emoji="abc"))[0].text.lower()
    assert "Enstrüman" in (await sim.command(2, "rolepanel list"))[0].text
    [question] = await sim.command(2, "rolepanel delete", panel=1)
    await sim.click(2, question, "Vazgeç")
    [question] = await sim.command(2, "rolepanel delete", panel=1)
    await sim.click(2, question, question.components[0]["label"])
    assert "bulamadım" in (await sim.click(10, post, "Rollerini seç"))[0].text


async def make_panel_existing(sim: Sim):
    await sim.command(2, "rolepanel add", panel=1, role=610)
    await sim.command(2, "rolepanel post", panel=1, channel=701)
    return sim.in_channel(701)[0]


async def test_role_panel_with_todays_ids(sim: Sim) -> None:
    """The short IDs used elsewhere in these tests once hid that 19-digit ones were refused."""
    role, user = 1562886222668636280, 1439644512250232965
    data = role_payload(role, "Producer", 0, 1)
    sim.guild._add_role(discord.Role(guild=sim.guild, state=sim.bot._connection, data=data))
    await sim.join(user)
    post = await make_panel(sim, role)
    [picker] = await sim.click(user, post, "Rollerini seç")
    await sim.click(user, picker, "Producer")
    assert sim.member(user).get_role(role)
    await sim.click(user, picker, "Producer")
    assert not sim.member(user).get_role(role)


def test_ids() -> None:
    assert to_id("#12") == 12 and to_id(str(2**63 - 1)) == 2**63 - 1
    for text in ("", "-1", "1.5", "²", str(2**63), "9" * 30):
        with pytest.raises(NotFound):
            to_id(text)


async def test_role_panel_limit(sim: Sim) -> None:
    post = await make_panel(sim, 610, 611, 613, max_choices=2)
    [picker] = await sim.click(10, post, "Rollerini seç")
    labels = [c["label"] for c in picker.components]
    await sim.click(10, picker, labels[0])
    await sim.click(10, picker, labels[1])
    [refused] = await sim.click(10, picker, labels[2])
    assert "en fazla 2" in refused.text and not sim.member(10).get_role(613)


async def test_exclusive_panel_and_deleted_role(sim: Sim) -> None:
    post = await make_panel(sim, 610, 611, max_choices=1)
    [menu] = await sim.click(10, post, "Rollerini seç")
    first, second = (c["label"] for c in menu.components)
    await sim.click(10, menu, first)
    await sim.click(10, menu, second)  # replaces the first
    assert sim.member(10).get_role(611) and not sim.member(10).get_role(610)
    sim.guild._remove_role(610)
    sim.guild._remove_role(611)
    [reply] = await sim.click(10, post, "Rollerini seç")
    assert "seçilebilecek rol yok" in reply.text


# -- welcome -----------------------------------------------------------------------------------------


async def test_member_joins_and_leaves(sim: Sim) -> None:
    await sim.configure(
        "welcome",
        channel_id=701,
        leave_channel_id=701,
        dm_enabled=True,
        message="Selam {user}, {server}! {user.guild}",
    )
    await sim.configure("roles", auto_role_ids=[610, 612, 999])
    await sim.fire("member_join", sim.member(10))
    [post] = sim.in_channel(701)
    assert "Selam <@10>, underground! {user.guild}" in post.text
    assert sim.member(10).get_role(610) and not sim.member(10).get_role(612)
    await sim.deliver()
    assert "underground" in sim.dms(10)[0].text
    await sim.leave(10)
    assert "gitti" in sim.in_channel(701)[1].text


async def test_leaving_is_announced_where_joining_is(sim: Sim) -> None:
    await sim.configure(
        "welcome", channel_id=701, leave_message="{name} ({username}) çıktı, {joined}. {server}: {count}"
    )
    await sim.leave(10)
    [post] = sim.in_channel(701)
    assert "user10 (user10) çıktı, <t:1704067200:R>. underground: " in post.text and "`user10`" in post.text
    await sim.leave(4040)  # the bot did not have this one in its cache
    assert "user4040 (user4040) çıktı, ?" in sim.in_channel(701)[1].text
    await sim.configure("welcome", leave_channel_id=700)
    await sim.leave(11)
    assert len(sim.in_channel(700)) == 1
    await sim.configure("welcome", leave_enabled=False)
    await sim.leave(12)
    assert len(sim.in_channel(700)) == 1 and len(sim.in_channel(701)) == 2


async def test_bots_and_switched_off_module_are_not_announced(sim: Sim) -> None:
    await sim.configure("welcome", channel_id=701)
    sim.guild._add_member(
        discord.Member(data=sim.member_payload(77, bot=True), guild=sim.guild, state=sim.bot._connection)
    )
    await sim.leave(77)
    await sim.configure("modules", community=False)
    await sim.leave(10)
    assert sim.in_channel(701) == []


async def test_welcome_preview_shows_both_messages(sim: Sim) -> None:
    await sim.configure("welcome", leave_message="güle güle {name}")
    welcome, goodbye = await sim.command(2, "welcome preview")
    assert "Aramıza hoş geldin" in welcome.text and "15 üyeyiz" in welcome.text and "güle güle user2" in goodbye.text


async def test_verification(sim: Sim) -> None:
    await sim.configure("welcome", channel_id=701, verification_enabled=True, verified_role_id=613)
    await sim.configure("roles", auto_role_ids=[610])
    await sim.fire("member_join", sim.member(10))
    assert not sim.member(10).get_role(610)  # automatic roles wait for verification
    post = sim.in_channel(701)[0]
    # snowflake 10 dates from 2015, so the account is old enough; a brand-new one is not
    await sim.click(10, post, "Doğrula")
    assert sim.member(10).get_role(613) and sim.member(10).get_role(610)
    assert "Zaten" in (await sim.click(10, post, "Doğrula"))[0].text


async def test_join_buttons_are_only_for_the_newcomer(sim: Sim) -> None:
    await sim.configure("welcome", channel_id=701, verification_enabled=True, verified_role_id=613)
    await sim.configure("introductions", channel_id=702)
    await sim.fire("member_join", sim.member(10))
    [post] = sim.in_channel(701)
    for user in (11, 1):  # nor the owner
        for label in ("Doğrula ve gir", "Kendini tanıt"):
            [reply] = await sim.click(user, post, label)
            assert "yalnızca <@10> için" in reply.text and reply.ephemeral and sim.modal is None
        assert not sim.member(user).get_role(613)
    await sim.click(10, post, "Kendini tanıt")
    assert sim.modal
    await sim.click(10, post, "Doğrula ve gir")
    assert sim.member(10).get_role(613)
    await sim.command(2, "welcome panel", panel_type="introduce", channel=701)
    await sim.click(11, sim.in_channel(701)[-1], "Kendini tanıt")  # a panel greets nobody
    assert sim.modal

    await sim.configure("onboarding", enabled=True, category_id=720, member_role_id=613)
    await sim.fire("member_join", sim.member(12))
    post = next(p for p in reversed(sim.in_channel(701)) if p.payload.get("content") == "<@12>")
    [reply] = await sim.click(11, post, i18n.t("onboard.open", "tr"))
    assert "yalnızca <@12> için" in reply.text


async def test_new_accounts_must_wait(sim: Sim) -> None:
    new_id = discord.utils.time_snowflake(utcnow() - timedelta(days=1))
    sim.guild._add_member(discord.Member(data=sim.member_payload(new_id), guild=sim.guild, state=sim.bot._connection))
    await sim.configure("welcome", verification_enabled=True, verified_role_id=613, min_account_age_days=7)
    await sim.command(2, "welcome panel", panel_type="verify", channel=701)
    [reply] = await sim.click(new_id, sim.in_channel(701)[0], "Doğrula")
    assert "7 günlük" in reply.text and not sim.member(new_id).get_role(613)


# -- account -----------------------------------------------------------------------------------------


async def test_notification_preferences(sim: Sim) -> None:
    [menu] = await sim.command(10, "preferences notifications")
    assert all(o["default"] for o in menu.select["options"])
    await sim.choose(10, menu, "demo")
    prefs = await sim.bot.config_service.prefs(10)
    assert "demo" not in prefs.muted and "level_up" in prefs.muted


async def test_export_and_erase(sim: Sim, notifications) -> None:
    db = sim.bot.db
    service, profiles = PrivacyService(db), ProfileService(db)
    await profiles.update(GUILD, 10, {INTEREST: ["rap"]}, biography="gizli")
    await profiles.update(GUILD, 11, biography="başkası")
    await ConnectionService(db, notifications).block(11, 10)
    async with db.session() as session:
        action = m.ModerationAction(guild_id=GUILD, target_id=10, moderator_id=3, action="warn", reason="spam")
        session.add(action)
        session.add(m.Report(guild_id=GUILD, reporter_id=11, target_id=10, reason="beni rahatsız ediyor"))
        session.add(m.Event(guild_id=GUILD, creator_id=10, title="parti", starts_at=utcnow(), timezone="UTC"))

    [reply] = await sim.command(10, "privacy export")
    raw = reply.files[0].fp.read().decode()
    data = json.loads(raw)
    assert data["user_profiles"][0]["biography"] == "gizli"
    assert data["profile_attributes"] == [{"kind": "interest", "value": "rap"}]
    assert data["moderation_actions"][0]["reason"] == "spam"
    assert "moderator_id" not in raw and "rahatsız" not in raw and "user_blocks" not in data

    await service.erase(10)
    after = await service.export(10)
    assert set(after) == {"user_id", "exported_at", "users", "moderation_actions"} - {"users"}
    async with db.session() as session:
        assert (await session.execute(select(m.Event.creator_id))).scalar_one() is None
        assert (await session.execute(select(m.UserProfile.user_id))).scalars().all() == [11]
        assert await session.get(m.User, 10)  # kept: the warning refers to it
    await service.erase(11)
    async with db.session() as session:
        assert await session.get(m.User, 11) is None
        assert (await session.execute(select(m.Report.reporter_id))).scalar_one() is None


async def test_retention(db: Database) -> None:
    old = utcnow() - timedelta(days=400)
    async with db.session() as session:
        session.add(m.AuditLog(guild_id=GUILD, action="x", created_at=old, details={}))
        session.add(m.AuditLog(guild_id=GUILD, action="y", created_at=utcnow(), details={}))
        session.add(m.Guild(id=77, left_at=old))
        session.add(m.DailyActiveMember(guild_id=GUILD, user_id=1, day=old.date()))
    await PrivacyService(db).retention()
    async with db.session() as session:
        assert (await session.execute(select(m.AuditLog.action))).scalars().all() == ["y"]
        assert await session.get(m.Guild, 77) is None
        assert (await session.execute(select(m.DailyActiveMember))).first() is None
