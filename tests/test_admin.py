from __future__ import annotations

import pytest
from conftest import GUILD
from sim import Sent, Sim
from sqlalchemy import select

from cryboiteen import i18n
from cryboiteen.cogs.admin import CHANNEL_UI, ROLE_UI, SECTIONS, WIZARD_FIELDS, limit_of
from cryboiteen.db import models as m
from cryboiteen.settings import Ui, editable_fields


async def value(sim: Sim, section: str, field: str):
    return getattr(getattr((await sim.bot.config_service.guild(GUILD)).settings, section), field)


def test_every_setting_has_a_label_and_limits() -> None:
    import annotated_types

    for section, model in SECTIONS.items():
        fields = editable_fields(model)
        assert 1 <= len(fields) <= 25
        for field, ui in fields.items():
            for language in i18n.LANGUAGES:
                label = i18n.catalog(language).get(f"config.{section}.{field}")
                assert label and len(label) <= 45, (language, section, field)
            if ui is Ui.INTEGER:
                assert limit_of(section, field, annotated_types.Le, "le") is not None
            if ui in (Ui.TEXT, Ui.LINES):
                assert limit_of(section, field, annotated_types.MaxLen, "max_length")
    for section, field, module in WIZARD_FIELDS:
        assert editable_fields(SECTIONS[section])[field] in CHANNEL_UI | ROLE_UI
        assert i18n.has(f"setup.why.{section}_{field}") and (module is None or i18n.has(f"config.modules.{module}"))


async def test_only_administrators(sim: Sim) -> None:
    for command in ("config welcome", "config overview", "config audit", "setup", "config permissions"):
        assert "yetkililere" in (await sim.command(3, command))[0].text  # even a moderator
    await sim.configure("permissions", admin=[613])
    sim.member(10)._roles.add(613)
    assert "Karşılama" in (await sim.command(10, "config welcome"))[0].text
    assert "yalnızca Discord" in (await sim.command(10, "config permissions"))[0].text


async def test_losing_the_role_while_the_editor_is_open(sim: Sim) -> None:
    await sim.configure("permissions", admin=[613])
    sim.member(10)._roles.add(613)
    [editor] = await sim.command(10, "config welcome")
    sim.member(10)._roles.remove(613)
    assert "yetkililere" in (await sim.choose(10, editor, "dm_enabled"))[0].text
    assert await value(sim, "welcome", "dm_enabled") is False


async def test_editing_each_kind_of_setting(sim: Sim) -> None:
    [editor] = await sim.command(2, "config welcome")
    await sim.choose(2, editor, "dm_enabled")
    assert await value(sim, "welcome", "dm_enabled") is True
    await sim.choose(2, editor, "channel_id")
    await sim.choose(2, editor, 701, kind=8)
    assert await value(sim, "welcome", "channel_id") == 701 and "<#701>" in editor.text
    await sim.click(2, editor, "Temizle")
    assert await value(sim, "welcome", "channel_id") is None
    await sim.choose(2, editor, "verified_role_id")
    assert "yönetim yetkisi" in (await sim.choose(2, editor, 612, kind=6))[0].text
    await sim.choose(2, editor, 613, kind=6)
    assert await value(sim, "welcome", "verified_role_id") == 613
    await sim.choose(2, editor, "min_account_age_days")
    assert "0 ile 365" in (await sim.submit(2, "900", message=editor))[0].text
    await sim.choose(2, editor, "min_account_age_days")
    await sim.submit(2, "14", message=editor)
    assert await value(sim, "welcome", "min_account_age_days") == 14
    await sim.choose(2, editor, "message")
    await sim.submit(2, "hoş geldin {user}", message=editor)
    assert await value(sim, "welcome", "message") == "hoş geldin {user}" and "hoş geldin" in editor.text

    [editor] = await sim.command(2, "config moderation")
    await sim.choose(2, editor, "review_channel_id")
    assert "herkese açık" in (await sim.choose(2, editor, 701, kind=8))[0].text
    await sim.choose(2, editor, 710, kind=8)
    assert await value(sim, "moderation", "review_channel_id") == 710
    await sim.choose(2, editor, "warning_thresholds")
    assert "3:timeout:60" in (await sim.submit(2, "çok olursa at", message=editor))[0].text
    await sim.choose(2, editor, "warning_thresholds")
    await sim.submit(2, "2:timeout:30\n\n4:ban", message=editor)
    assert await value(sim, "moderation", "warning_thresholds") == ["2:timeout:30", "4:ban"]

    [editor] = await sim.command(1, "config permissions")
    await sim.choose(1, editor, "moderator")
    await sim.choose(1, editor, 610, 611, kind=6)
    assert await value(sim, "permissions", "moderator") == [610, 611]


@pytest.mark.parametrize("section", list(SECTIONS))
async def test_every_section_opens(sim: Sim, section: str) -> None:
    [editor] = await sim.command(1, f"config {section}")
    assert i18n.t(f"config.section.{section}", "tr") in editor.text
    for field, ui in list(editable_fields(SECTIONS[section]).items())[:8]:
        if ui in CHANNEL_UI | ROLE_UI:
            await sim.choose(1, editor, field)
            assert editor.components[1]["type"] in (6, 8)


async def test_overview_lists_problems(sim: Sim) -> None:
    assert "/setup" in (await sim.command(2, "config overview"))[0].text
    await sim.configure("events", channel_id=999)
    await sim.configure("logging", moderation_channel_id=701)
    text = (await sim.command(2, "config overview"))[0].text
    assert "Bu kanal artık yok" in text and "herkese açık" in text


async def test_language(sim: Sim) -> None:
    assert "saat dilimi yok" in (await sim.command(2, "config language", timezone="Ay/Üssü"))[0].text
    await sim.command(2, "config language", language="en", timezone="Europe/Berlin")
    assert "Settings" in (await sim.command(2, "config overview"))[0].text


async def step(sim: Sim, wizard: Sent, times: int = 1) -> None:
    sim.bot.counters._hits.clear()
    for _ in range(times):
        await sim.click(2, wizard, "İleri")


async def test_setup_wizard(sim: Sim) -> None:
    await sim.bot.on_guild_join(sim.guild)
    [hello] = sim.in_channel(700)
    assert "yetkililere" in (await sim.click(10, hello, "Kurulumu başlat"))[0].text
    [wizard] = await sim.click(2, hello, "Kurulumu başlat")
    await sim.choose(2, wizard, "Europe/Berlin", kind=3, index=1)
    await step(sim, wizard)
    await sim.choose(2, wizard, "community", "events", "utility")  # music, tickets and others off
    await step(sim, wizard)
    assert "Topluluk ekibi" in wizard.text
    await sim.choose(2, wizard, 610, kind=6)
    await step(sim, wizard)
    await sim.choose(2, wizard, 701, kind=8)
    await step(sim, wizard, 4)
    assert "Yönetim kayıtları" in wizard.text
    assert "herkese açık" in (await sim.choose(2, wizard, 701, kind=8))[0].text
    await sim.choose(2, wizard, 712, kind=8)
    await step(sim, wizard)
    await sim.click(2, wizard, "Bitir")
    state = await sim.bot.config_service.guild(GUILD)
    assert state.setup_completed and state.timezone == "Europe/Berlin"
    assert state.settings.welcome.channel_id == 701 and state.settings.permissions.community == [610]
    assert state.settings.logging.audit_channel_id == 712 and not state.settings.modules.music
    assert "kapalı" in (await sim.command(10, "demo browse"))[0].text

    await sim.bot.get_cog("Admin")._post_audit()
    log = " ".join(post.text for post in sim.in_channel(712))
    assert "welcome.channel_id" in log and "<@2>" in log
    posts = len(sim.in_channel(712))
    await sim.bot.get_cog("Admin")._post_audit()
    assert len(sim.in_channel(712)) == posts  # nothing is posted twice
    assert "config.update" in (await sim.command(2, "config audit"))[0].text


async def test_switching_prompts_on_schedules_them(sim: Sim) -> None:
    [editor] = await sim.command(2, "config prompts")
    await sim.choose(2, editor, "daily_enabled")
    async with sim.bot.db.session() as session:
        jobs = (await session.execute(select(m.ScheduledTask).filter_by(kind="prompt"))).scalars().all()
    assert [job.payload["period"] for job in jobs] == ["daily"]


async def test_pending_work(sim: Sim) -> None:
    from cryboiteen.db import models as m

    assert "yetkililere" in (await sim.command(10, "stats pending"))[0].text
    assert "Keyfine bak" in (await sim.command(2, "stats pending"))[0].text
    async with sim.bot.db.session() as session:
        session.add(m.Report(guild_id=sim.guild_id, reporter_id=11, target_id=10, reason="x"))
        session.add(m.Ticket(guild_id=sim.guild_id, opener_id=10, category="support", subject="x"))
    text = (await sim.command(2, "stats pending"))[0].text
    assert "**1** · Bekleyen şikâyet" in text and "**1** · Açık talep" in text
    text = (await sim.command(3, "stats pending"))[0].text  # moderators do not see other teams' work
    assert "Bekleyen şikâyet" in text and "Açık talep" not in text


async def test_section_hint_wins_over_shared_hint(sim: Sim) -> None:
    from cryboiteen.cogs.admin import hint_for

    assert hint_for("onboarding", "questions") == "config.hint.onboarding_questions"
    assert hint_for("introductions", "questions") == "config.hint.questions"
    assert hint_for("welcome", "message") is None
