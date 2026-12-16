"""The private welcome channel, from joining to its removal."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from sim import VIEW, Sent, Sim
from sqlalchemy import select, update

from cryboiteen import i18n
from cryboiteen.db import models as m
from cryboiteen.errors import UserError
from cryboiteen.services.profiles import ProfileService
from cryboiteen.settings import Onboarding
from cryboiteen.timeutil import utcnow

NEW, ROLE, AUTO, STAFF = 30, 613, 610, 611


@pytest.fixture
async def door(sim: Sim) -> Sim:
    await sim.configure("welcome", channel_id=701)
    await sim.configure("permissions", community=[STAFF])
    await sim.configure("roles", auto_role_ids=[AUTO])
    await sim.configure("onboarding", category_id=720, member_role_id=ROLE, enabled=True)
    sim.member(15)._roles.add(STAFF)
    return sim


async def row(sim: Sim, user: int = NEW) -> m.Onboarding | None:
    async with sim.bot.db.session() as session:
        return await session.get(m.Onboarding, (sim.guild_id, user))


async def panel(sim: Sim, user: int = NEW) -> Sent:
    progress = await row(sim, user)
    assert progress and progress.message_id
    return sim.messages[progress.message_id]


async def run_jobs(sim: Sim) -> None:
    async with sim.bot.db.session() as session:
        await session.execute(
            update(m.ScheduledTask).where(m.ScheduledTask.status == "pending").values(run_at=utcnow())
        )
    while await sim.bot.scheduler.run_due():
        pass


def welcome_channels(sim: Sim) -> list:
    return [c for c in sim.guild.text_channels if c.name.startswith("welcome-")]


async def answer_all(sim: Sim, user: int = NEW) -> Sent:
    """Through all five built-in questions, up to the summary."""
    await sim.join(user)
    message = await panel(sim, user)
    channel = message.channel_id
    await sim.click(user, message, "Başlayalım")
    await sim.click(user, message, "Cevapla")
    await sim.submit(user, "Ece", channel=channel, message=message)
    await sim.choose(user, message, "Müzik", "Oyun")
    await sim.choose(user, message, "Vokal")
    await sim.click(user, message, "Cevapla")
    await sim.submit(user, "beraber şarkı yapacak birileri", channel=channel, message=message)
    await sim.click(user, message, "Geç")
    return message


async def test_from_joining_to_member(door: Sim) -> None:
    message = await answer_all(door)
    [channel] = welcome_channels(door)
    assert channel.name == "welcome-user30" and channel.category_id == 720
    rules = {target.id: value for target, value in channel.overwrites.items()}
    assert rules[door.guild_id].view_channel is False
    assert {i for i, value in rules.items() if value.view_channel} == {NEW, STAFF, 500}

    assert "Ece" in message.text and "`Müzik` `Oyun`" in message.text and "—" in message.text
    assert not door.member(NEW).get_role(AUTO)  # automatic roles wait for the end
    await door.click(NEW, message, "Bitir")
    assert "Artık içeridesin" in message.text and message.components == []
    assert "<#700>" in message.text and "<#710>" not in message.text
    assert door.member(NEW).get_role(ROLE) and door.member(NEW).get_role(AUTO)
    profile = await ProfileService(door.bot.db).get(door.guild_id, NEW)
    assert profile and profile.display_name == "Ece" and profile.looking_for == "beraber şarkı yapacak birileri"
    assert profile.values(m.AttributeKind.INTEREST) == ["Müzik", "Oyun"]
    assert profile.values(m.AttributeKind.DISCIPLINE) == ["Vokal"]
    assert "beraber şarkı" in (await door.command(11, "profile view", member=NEW))[0].text

    assert welcome_channels(door)  # there is time to read the goodbye
    await run_jobs(door)
    assert welcome_channels(door) == [] and await row(door) is None


async def test_progress_is_shown_and_can_go_back(door: Sim) -> None:
    await door.join(NEW)
    message = await panel(door)
    assert "`/profile privacy`" in message.text
    await door.click(NEW, message, "Başlayalım")
    assert "Soru 1 / 5" in message.text and "▱▱▱" in message.text
    assert not [c for c in message.components if c.get("label") == "Geç"]  # a name is needed
    await door.click(NEW, message, "Cevapla")
    await door.submit(NEW, "Ece", channel=message.channel_id, message=message)
    assert "Soru 2 / 5" in message.text and "▰" in message.text
    await door.click(NEW, message, "Kendim yazayım")
    await door.submit(NEW, "ramen, Müzik", channel=message.channel_id, message=message)
    await door.click(NEW, message, "Geri")
    assert "`ramen` `Müzik`" in message.text
    assert [o["value"] for o in message.select["options"] if o.get("default")] == ["Müzik"]
    await door.choose(NEW, message, "Anime")  # what was typed stays
    await door.click(NEW, message, "Geri")
    assert "`Anime` `ramen`" in message.text


async def test_language(door: Sim) -> None:
    await door.join(NEW)
    message = await panel(door)
    await door.click(NEW, message, "English")
    await door.click(NEW, message, "Let's go")
    assert "What should we call you?" in message.text and "Question 1 / 5" in message.text


async def test_only_the_member_answers(door: Sim) -> None:
    await door.join(NEW)
    message = await panel(door)
    assert "kanalın sahibine" in (await door.click(15, message, "Başlayalım"))[0].text
    assert (await row(door)).step == 0


async def test_one_channel_per_member(door: Sim) -> None:
    await door.join(NEW)
    cog, member = door.bot.get_cog("Onboarding"), door.member(NEW)
    state = await door.bot.config_service.guild(door.guild_id)
    found = await asyncio.gather(*(cog.open(member, state) for _ in range(5)))
    assert len({c.id for c in found}) == 1 == len(welcome_channels(door))
    # the bot stopped after making the channel and before storing its number
    await cog.service.place(door.guild_id, NEW, None, None)
    post = door.in_channel(701)[0]
    [reply] = await door.click(NEW, post, "Kanalımı aç")
    assert found[0].mention in reply.text and len(welcome_channels(door)) == 1


async def test_survives_a_restart(door: Sim, db) -> None:
    await door.join(NEW)
    message = await panel(door)
    await door.click(NEW, message, "Başlayalım")
    await door.click(NEW, message, "Cevapla")
    await door.submit(NEW, "Ece", channel=message.channel_id, message=message)
    [channel] = welcome_channels(door)
    await door.stop()
    fresh = Sim(db, door.guild_id)
    await fresh.start()
    try:
        fresh.guild._add_channel(channel)
        fresh.messages[message.id] = message
        state = fresh.bot._connection
        fresh.guild._add_member(
            type(door.member(NEW))(data=fresh.member_payload(NEW), guild=fresh.guild, state=state)
        )
        await fresh.bot.get_cog("Onboarding").on_ready()
        assert fresh.guild.get_channel(channel.id)
        await fresh.choose(NEW, message, "Müzik")
        assert "Soru 3 / 5" in message.text and (await row(fresh)).answers["name"] == "Ece"
    finally:
        await fresh.stop()


async def test_cleans_up_what_happened_while_away(door: Sim) -> None:
    for user in (30, 31, 32):
        await door.join(user)
    door.guild._remove_member(door.member(30))  # left unnoticed
    async with door.bot.db.session() as session:
        await session.delete(await session.get(m.Onboarding, (door.guild_id, 31)))
    await door.command(2, "config overview")
    other = door.guild.get_channel(700)
    other.topic, other.name = "welcome [12]", "welcome-hall"  # not ours
    await door.bot.get_cog("Onboarding").on_ready()
    assert [c.name for c in welcome_channels(door)] == ["welcome-hall", "welcome-user32"]
    assert (await row(door, 30)).channel_id is None


async def test_leaving_halfway_and_coming_back(door: Sim) -> None:
    await door.join(NEW)
    message = await panel(door)
    await door.click(NEW, message, "Başlayalım")
    await door.click(NEW, message, "Cevapla")
    await door.submit(NEW, "Ece", channel=message.channel_id, message=message)
    await door.leave(NEW)
    assert welcome_channels(door) == []
    assert "tanışmayı bitirmeden gitti" in door.in_channel(701)[-1].text
    await door.join(NEW)
    again = await panel(door)
    assert again.id != message.id and "Soru 2 / 5" in again.text


async def test_leaving_while_the_channel_is_made(door: Sim, monkeypatch, caplog) -> None:
    cog = door.bot.get_cog("Onboarding")
    original = cog._create

    async def slow(member, state):
        channel = await original(member, state)
        door.guild._remove_member(member)
        return channel

    monkeypatch.setattr(cog, "_create", slow)
    await door.join(NEW)
    assert welcome_channels(door) == []


async def test_idle_channel_closes_and_answers_are_forgotten_later(door: Sim) -> None:
    await door.join(NEW)
    await run_jobs(door)
    assert len(welcome_channels(door)) == 1  # not idle for long enough
    async with door.bot.db.session() as session:
        await session.execute(update(m.Onboarding).values(active_at=utcnow() - timedelta(hours=49)))
    await run_jobs(door)
    progress = await row(door)
    assert welcome_channels(door) == [] and progress and progress.channel_id is None
    [reply] = await door.click(NEW, door.in_channel(701)[0], "Kanalımı aç")
    assert "hazır" in reply.text and len(welcome_channels(door)) == 1
    async with door.bot.db.session() as session:
        await session.execute(update(m.Onboarding).values(active_at=utcnow() - timedelta(days=15)))
    await run_jobs(door)
    assert await row(door) is None and welcome_channels(door) == []


async def test_erased_member_leaves_no_channel_behind(door: Sim) -> None:
    await door.join(NEW)
    [question] = await door.command(NEW, "privacy delete")
    await door.click(NEW, question, "Verilerimi sil")
    await asyncio.sleep(0.2)
    assert welcome_channels(door) == [] and await row(door) is None


async def test_role_problem_keeps_everything(door: Sim) -> None:
    message = await answer_all(door)
    door.guild.get_role(ROLE)._permissions = 1 << 5  # became dangerous
    replies = await door.click(NEW, message, "Bitir")
    assert "rolünü veremedim" in replies[-1].text and welcome_channels(door)
    assert "yönetim yetkisi" in door.in_channel(message.channel_id)[-1].text
    assert (await row(door)).completed_at is None
    door.guild.get_role(ROLE)._permissions = 0
    door.fail[f"PUT /guilds/{door.guild_id}/members/{NEW}/roles"] = (403, 50013)
    await door.click(NEW, message, "Bitir")
    assert not door.member(NEW).get_role(ROLE) and (await row(door)).completed_at is None
    door.fail.clear()
    await door.click(NEW, message, "Bitir")
    assert door.member(NEW).get_role(ROLE)


async def test_staff_help(door: Sim) -> None:
    await door.join(NEW)
    message = await panel(door)
    await door.click(NEW, message, "Yardım lazım")
    call = door.in_channel(message.channel_id)[-1]
    assert f"<@&{STAFF}>" in call.payload["content"] and "yardım istiyor" in call.text
    assert "az önce" in (await door.click(NEW, message, "Yardım lazım"))[0].text
    assert "yetkililere" in (await door.click(NEW, call, "İçeri al"))[0].text
    assert f"<@{NEW}>" in (await door.command(15, "onboarding pending"))[0].text
    assert "içeri alındı" in (await door.click(15, call, "İçeri al"))[0].text
    assert door.member(NEW).get_role(ROLE)
    assert "ilgilenilmiş" in (await door.command(15, "onboarding admit", member=NEW))[0].text
    async with door.bot.db.session() as session:
        assert "onboarding.admit" in (await session.execute(select(m.AuditLog.action))).scalars().all()


async def test_restart_by_staff(door: Sim) -> None:
    await answer_all(door)
    [old] = welcome_channels(door)
    assert "yetkililere" in (await door.command(11, "onboarding restart", member=NEW))[0].text
    await door.command(15, "onboarding restart", member=NEW)
    [new] = welcome_channels(door)
    assert new.id != old.id and (await row(door)).answers == {}


async def test_sharing_the_introduction(door: Sim) -> None:
    await door.configure("introductions", channel_id=700)
    message = await answer_all(door)
    await door.click(NEW, message, "Bitir ve paylaş")
    await asyncio.sleep(0.2)
    [post] = door.in_channel(700)
    assert "Sana nasıl seslenelim?: Ece" in post.text and "Müzik, Oyun" in post.text


async def test_own_questions_and_profile_answers(door: Sim) -> None:
    await door.configure(
        "onboarding", questions=["text: En sevdiğin albüm?", "interests: Neler?"], interest_options=["Rap"]
    )
    await door.join(NEW)
    message = await panel(door)
    await door.click(NEW, message, "Başlayalım")
    assert "En sevdiğin albüm?" in message.text
    await door.click(NEW, message, "Cevapla")
    await door.submit(NEW, "Ok Computer", channel=message.channel_id, message=message)
    await door.choose(NEW, message, "Rap")
    await door.click(NEW, message, "Bitir")
    assert "En sevdiğin albüm?: Ok Computer" in (await door.command(NEW, "profile view"))[0].text
    await door.command(NEW, "profile edit", section="answers")
    [edited] = await door.submit(NEW, "Kid A")
    assert "Kid A" in edited.text
    await door.command(NEW, "profile edit", section="answers")
    assert "albüm" not in (await door.submit(NEW, ""))[0].text
    assert "henüz bir şey yok" in (await door.command(NEW, "profile edit", section="answers"))[0].text


async def test_settings_are_checked(door: Sim) -> None:
    for bad in (["Adın ne?"], ["name: a", "name: b"], ["text:"], ["colour: x"]):
        with pytest.raises(UserError):
            await door.configure("onboarding", questions=bad)
    with pytest.raises(UserError):
        await door.configure("onboarding", interest_options=["a, b"])


async def test_every_built_in_question_is_valid() -> None:
    for language in i18n.LANGUAGES:
        Onboarding(
            questions=i18n.t_list("onboard.questions", language),
            interest_options=i18n.t_list("onboard.interests_options", language),
            work_options=i18n.t_list("onboard.work_options", language),
        )


async def test_raid_does_not_fill_the_server_with_channels(door: Sim) -> None:
    for user in range(1000, 1025):
        await door.join(user)
    assert len(welcome_channels(door)) == 20
    await door.click(1024, door.in_channel(701)[-1], "Kanalımı aç")  # those who ask still get one
    assert len(welcome_channels(door)) == 21


async def test_failures_are_reported_to_staff(door: Sim) -> None:
    await door.configure("moderation", review_channel_id=710)
    door.fail[f"POST /guilds/{door.guild_id}/channels"] = (400, 30013)
    await door.join(NEW)
    assert "sınırına" in door.in_channel(710)[0].text
    door.fail[f"POST /guilds/{door.guild_id}/channels"] = (403, 50013)
    await door.join(31)
    assert "Discord buna izin vermedi" in door.in_channel(710)[1].text
    door.fail.clear()
    door.guild.get_role(601)._permissions = VIEW
    assert "manage_channels" in (await door.click(31, door.in_channel(701)[-1], "Kanalımı aç"))[0].text


async def test_channel_deleted_by_hand(door: Sim) -> None:
    await door.join(NEW)
    [channel] = welcome_channels(door)
    door.guild._remove_channel(channel)
    await door.fire("guild_channel_delete", channel)
    assert (await row(door)).channel_id is None
    await door.click(NEW, door.in_channel(701)[0], "Kanalımı aç")
    assert len(welcome_channels(door)) == 1


async def test_switched_off(sim: Sim) -> None:
    await sim.join(NEW)
    assert welcome_channels(sim) == [] and await row(sim) is None
    await sim.configure("welcome", channel_id=701)
    await sim.configure("onboarding", enabled=True)  # without a role it stays off, and /config says so
    await sim.join(31)
    assert welcome_channels(sim) == []
    assert "Verilecek rol seçilmemiş" in (await sim.command(2, "config overview"))[0].text
    assert (
        "`/onboarding setup`" in (await sim.command(2, "welcome panel", panel_type="onboarding", channel=701))[0].text
    )


async def test_setup(sim: Sim) -> None:
    assert "yetkililere" in (await sim.command(3, "onboarding setup"))[0].text
    [question] = await sim.command(2, "onboarding setup")
    assert "**#welcome** oluşturulacak" in question.text and "**@Member** oluşturulacak" in question.text
    replies = await sim.click(2, question, "Kur ve aç")
    assert "Tanışma açık" in replies[-1].text and "<#700>" in replies[-1].text and "rolü yok" in replies[-1].text
    conf = (await sim.bot.config_service.guild(sim.guild_id)).settings
    channel, role = sim.guild.get_channel(conf.welcome.channel_id), sim.guild.get_role(conf.onboarding.member_role_id)
    assert channel.name == "welcome" and role.name == "Member" and role.permissions.value == 0
    assert channel.overwrites_for(sim.guild.default_role).send_messages is False
    assert conf.onboarding.enabled and sim.in_channel(channel.id)[0].button("Kanalımı aç")
    await sim.join(NEW)
    [mine] = welcome_channels(sim)
    assert mine.category_id == conf.onboarding.category_id
    # a second run uses what is there
    [question] = await sim.command(2, "onboarding setup")
    assert "oluşturulacak" not in question.text and channel.mention in question.text


async def test_already_a_member(door: Sim) -> None:
    await door.join(NEW)
    door.member(11)._roles.add(ROLE)
    await door.command(2, "welcome panel", panel_type="onboarding", channel=701)
    assert "Zaten içeridesin" in (await door.click(11, door.in_channel(701)[-1], "Kanalımı aç"))[0].text
