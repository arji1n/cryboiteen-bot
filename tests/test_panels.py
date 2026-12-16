"""How messages look, and the panels whose buttons stand in for commands."""

from __future__ import annotations

from unittest.mock import AsyncMock

from sim import Sent, Sim
from test_sweep import UPLOAD

from cryboiteen import i18n
from cryboiteen.bot import NOTICES
from cryboiteen.ui import theme

SUCCESS, DANGER = 3, 4


def embed_of(message: Sent) -> dict:
    return message.payload["embeds"][0]


async def panel(sim: Sim, kind: str, channel: int = 701) -> Sent:
    replies = await sim.command(2, "panel", panel_type=kind, channel=channel)
    assert "gönderdim" in replies[-1].text, replies[-1].text
    return sim.in_channel(channel)[-1]


def test_titles_have_one_emoji() -> None:
    assert theme.embed("Destek", icon="🎫").title == "🎫 Destek"
    assert theme.embed("🎭 Kendini seç", icon="🎭").title == "🎭 Kendini seç"
    assert theme.embed("<:cb:1> Kendini seç", icon="🎭").title == "<:cb:1> Kendini seç"
    assert theme.embed("Destek", footer="kısa not").footer.text == "CRYBOITEEN · kısa not"


def test_every_direct_message_has_a_look() -> None:
    keys = {k.split(".")[1] for k in i18n.catalog("tr") if k.startswith("notify.")}
    assert keys == set(NOTICES)


async def test_presence(sim: Sim) -> None:
    assert "/help" in sim.bot.activity.name


async def test_only_administrators_post_panels(sim: Sim) -> None:
    for user in (10, 3):
        assert "yetkililere" in (await sim.command(user, "panel", panel_type="collab", channel=701))[0].text
    for kind in ("demo", "suggestion", "info"):  # nothing behind the button yet
        [reply] = await sim.command(2, "panel", panel_type=kind, channel=701)
        assert "/" in reply.text
    await sim.configure("modules", social=False)
    assert "kapalı" in (await sim.command(2, "panel", panel_type="collab", channel=701))[0].text
    assert sim.in_channel(701) == []


async def test_demo_panel(sim: Sim) -> None:
    await sim.configure("music", review_channel_id=710, showcase_channel_id=701)
    sim.bot.http.get_from_cdn = AsyncMock(return_value=b"audio")
    box = await panel(sim, "demo")
    assert embed_of(box)["title"] == "📥 Demo gönder" and embed_of(box)["color"] == 0x7C5CFF

    await sim.click(10, box, "Demo gönder")
    assert "bağlantı ya da dosya" in (await sim.submit(10, "Gece", "", "", "", "no"))[-1].text
    await sim.click(10, box, "Demo gönder")
    assert "dosya türünü" in (await sim.submit(10, "Gece", UPLOAD | {"filename": "a.exe"}, "", "", "no"))[-1].text
    assert sim.in_channel(710) == []

    await sim.click(10, box, "Demo gönder")
    assert "Demon ekipte" in (await sim.submit(10, "Gece", UPLOAD, "", "ilk demom", "no"))[-1].text
    [review] = sim.in_channel(710)
    assert review.files[0].filename == "a.mp3" and "Hayır" in review.text
    await sim.click(10, box, "Demo gönder")
    await sim.submit(10, "Sabah", "", "https://example.com/a", "", "yes")
    assert "Evet" in sim.in_channel(710)[-1].text


async def test_collaboration_panel(sim: Sim) -> None:
    await sim.configure("collaborations", channel_id=700, expiry_days=10, max_open_per_member=2)
    box = await panel(sim, "collab")
    assert "10 gün" in embed_of(box)["footer"]["text"] and "2 açık" in embed_of(box)["footer"]["text"]
    assert "/collab create" in (await sim.click(11, box, "İlanlara göz at"))[0].text
    await sim.click(10, box, "İlan aç")
    await sim.submit(10, "visual", "Kapak lazım", "albüm kapağı arıyorum", "illüstrasyon", "remote")
    [listing] = [m for m in sim.in_channel(700) if "Kapak lazım" in m.text]
    assert "Görsel sanatlar" in listing.text and "Uzaktan" in listing.text
    [found] = await sim.click(11, box, "İlanlara göz at")
    assert "Kapak lazım" in found.text and found.ephemeral


async def test_suggestion_panel(sim: Sim) -> None:
    await sim.configure("utility", suggestion_channel_id=700)
    box = await panel(sim, "suggestion")
    await sim.click(10, box, "Öneri yaz")
    await sim.submit(10, "haftalık film gecesi yapalım")
    assert any("film gecesi" in m.text for m in sim.in_channel(700))


async def test_information_panel(sim: Sim) -> None:
    for name in ("iletişim", "SSS", "Kurallar"):
        await sim.command(2, "server editpage", page=name)
        await sim.submit(2, f"{name} metni")
    await sim.configure("tickets", categories=[])
    box = await panel(sim, "info")
    assert [(c["emoji"]["name"], c["label"]) for c in box.components] == [
        ("📜", "Kurallar"), ("❓", "SSS"), ("📄", "İletişim")
    ]  # fmt: skip
    [page] = await sim.click(10, box, "Kurallar")
    assert embed_of(page)["title"] == "📜 Kurallar" and page.ephemeral
    await sim.command(2, "server deletepage", page="kurallar")
    assert "Böyle bir sayfa yok" in (await sim.click(10, box, "Kurallar"))[0].text


async def test_information_panel_leads_to_roles_and_support(sim: Sim) -> None:
    await sim.command(2, "server editpage", page="kurallar")
    await sim.submit(2, "metin")
    await sim.command(2, "rolepanel create", category="music", title="Kendini seç")
    await sim.command(2, "rolepanel add", panel=1, role=613)
    box = await panel(sim, "info")
    [pickers] = await sim.click(10, box, "Roller")
    [picker] = await sim.click(10, pickers, "Kendini seç")
    assert [c["custom_id"] for c in picker.components] == ["cb:b:role.toggle:1:613"]
    [topics] = await sim.click(10, box, "Destek")
    assert topics.ephemeral and "Ortaklık" in topics.text + str(topics.components)
    await sim.click(10, topics, "Ortaklık")
    assert sim.modal["title"] == "Ortaklık"


async def test_role_panel_explains_itself(sim: Sim) -> None:
    for number, limit in enumerate((0, 1, 3), 1):
        await sim.command(2, "rolepanel create", category="music", title="Kendini seç", max_choices=limit)
        await sim.command(2, "rolepanel add", panel=number, role=613)
        await sim.command(2, "rolepanel post", panel=number, channel=701)
    texts = [m.text for m in sim.in_channel(701)]
    assert "istediğin kadar" in texts[0] and "yalnızca bir" in texts[1] and "en fazla 3" in texts[2]


async def test_important_announcements_stand_out(sim: Sim) -> None:
    for important in (False, True):
        await sim.command(2, "announce create", channel=701, important=important)
        await sim.submit(2, "Yeni sezon", "cuma başlıyoruz")
    plain, loud = sim.in_channel(701)
    assert embed_of(plain)["title"] == "📢 Yeni sezon"
    assert (embed_of(plain)["color"], embed_of(loud)["color"]) == (0x7C5CFF, 0xFAA61A)


async def test_old_ticket_panels_with_a_menu_still_work(sim: Sim) -> None:
    options = [{"label": "Genel destek", "value": "support"}]
    menu = {"type": 3, "custom_id": "cb:s:ticket.open:", "max_values": 1, "options": options}
    old = sim._store({"content": "Yardım", "components": [{"type": 1, "components": [menu]}]}, 701, None)
    await sim.choose(10, old, "support")
    assert sim.modal["title"] == "Genel destek"


async def test_red_is_not_used_on_panels(sim: Sim) -> None:
    await sim.configure("music", review_channel_id=710)
    await sim.configure("utility", suggestion_channel_id=700)
    await sim.configure("welcome", verification_enabled=True, verified_role_id=613)
    for kind in ("demo", "collab", "suggestion"):
        await panel(sim, kind)
    await sim.command(2, "welcome panel", panel_type="verify", channel=701)
    await sim.command(2, "ticket panel", channel=701)
    posted = sim.in_channel(701)
    assert len(posted) == 5
    assert not [c for message in posted for c in message.components if c.get("style") == DANGER]
    verify, tickets = posted[3:]
    assert embed_of(verify)["color"] == 0x3BA55D and verify.button("Doğrula ve gir")["style"] == SUCCESS
    assert embed_of(tickets)["title"] == "🎫 Destek" and embed_of(tickets)["color"] == 0x5865F2
