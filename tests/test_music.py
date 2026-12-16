from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from conftest import GUILD
from sim import Sim
from sqlalchemy import select, update

from cryboiteen.db import Database
from cryboiteen.db import models as m
from cryboiteen.errors import UserError
from cryboiteen.services.connections import ConnectionService
from cryboiteen.services.demos import DemoService, check_file, check_link
from cryboiteen.timeutil import utcnow

ARTIST, LISTENER, STAFF, REVIEW = 10, 11, 2, 710
D = m.DemoStatus


@pytest.fixture
async def studio(sim: Sim) -> Sim:
    await sim.configure("music", review_channel_id=REVIEW, showcase_channel_id=701, feedback_channel_id=700)
    return sim


async def send_demo(sim: Sim, *, consent: bool = True, title: str = "Gece") -> None:
    await sim.command(ARTIST, "demo submit", allow_showcase=consent)
    replies = await sim.submit(ARTIST, "Ece", title, "https://soundcloud.com/ece/gece", "Cloud Rap", "ilk demom")
    assert "ekipte" in replies[-1].text


async def approve(sim: Sim, note: str = "çok iyi") -> None:
    await sim.click(STAFF, sim.in_channel(REVIEW)[-1], "Onayla")
    await sim.submit(STAFF, note)


@pytest.mark.parametrize(
    "link",
    ["http://x.com/a", "javascript:alert(1)", "https://localhost", "https://u:p@x.com", "soundcloud.com/a",
     "https://x.com/a b", "https://x.com/)[x](y", ""],
)  # fmt: skip
def test_bad_links(link: str) -> None:
    with pytest.raises(UserError):
        check_link(link)


def test_files() -> None:
    assert check_file("../../etc/Şarkı 1.MP3", 10, 100) == "etc_ark_1.mp3"
    assert check_file("🎵.wav", 10, 100) == "demo.wav"
    for name, size in (("x.exe", 1), ("x.mp3.exe", 1), ("mp3", 1), ("x.mp3", 101)):
        with pytest.raises(UserError):
            check_file(name, size, 100)


async def test_demo_review(studio: Sim) -> None:
    await send_demo(studio)
    [review] = studio.in_channel(REVIEW)
    assert "cloud rap" in review.text
    assert "yetkili" in (await studio.click(LISTENER, review, "Onayla"))[0].text
    assert "boş" in (await studio.command(LISTENER, "demo browse"))[0].text
    await studio.click(STAFF, review, "İncelemeye al")
    await approve(studio)
    assert review.components == [] and "çok iyi" in review.text
    await studio.deliver()
    texts = " ".join(d.text for d in studio.dms(ARTIST))
    assert "inceleniyor" in texts and "çok iyi" in texts and "Üreten" in texts  # the approval earns a badge
    assert "çok iyi" in (await studio.command(ARTIST, "demo status"))[0].text
    [card] = await studio.command(LISTENER, "demo browse", tag="CLOUD RAP")
    assert "Ece — Gece" in card.text and "çok iyi" not in card.text


async def test_private_demos_are_never_published(studio: Sim) -> None:
    await send_demo(studio, consent=False)
    await approve(studio)
    assert "boş" in (await studio.command(LISTENER, "demo browse"))[0].text
    assert "yayın izni" in (await studio.command(STAFF, "demo showcase", demo=1))[0].text
    await studio.configure("music", weekly_showcase=True)
    await run_weekly(studio)
    assert studio.in_channel(701) == []
    service = DemoService(studio.bot.db, studio.bot.notifications)
    with pytest.raises(UserError):
        await service.get(GUILD, 1, LISTENER)


async def run_weekly(sim: Sim) -> None:
    await sim.fire("settings_changed", GUILD, "music")
    async with sim.bot.db.session() as session:
        await session.execute(
            update(m.ScheduledTask).where(m.ScheduledTask.kind == "showcase.weekly").values(run_at=utcnow())
        )
    await sim.bot.scheduler.run_due()


async def test_weekly_showcase_features_each_demo_once(studio: Sim) -> None:
    await studio.configure("music", weekly_showcase=True)
    for title in ("Bir", "İki"):
        await send_demo(studio, title=title)
        await approve(studio)
    for _ in range(3):
        await run_weekly(studio)
    posts = studio.in_channel(701)
    assert ["Bir" in posts[0].text, "İki" in posts[1].text, len(posts)] == [True, True, 2]
    async with studio.bot.db.session() as session:
        query = select(m.ScheduledTask).filter_by(kind="showcase.weekly")
        job = (await session.execute(query)).scalar_one()
    assert job.status == "pending" and job.run_at.weekday() == 4


async def test_withdrawn_demo_disappears(studio: Sim) -> None:
    await send_demo(studio)
    await approve(studio)
    assert "bulamadım" in (await studio.command(LISTENER, "demo withdraw", demo=1))[0].text
    await studio.command(ARTIST, "demo withdraw", demo=1)
    assert "boş" in (await studio.command(LISTENER, "demo browse"))[0].text
    assert "yayın izni" in (await studio.command(STAFF, "demo showcase", demo=1))[0].text
    assert "Geri çekildi" in studio.in_channel(REVIEW)[0].text


async def test_attachment_is_kept_in_the_review_channel(studio: Sim) -> None:
    upload = {
        "id": "5",
        "filename": "gece işi.mp3",
        "size": 1000,
        "url": "https://cdn/x",
        "proxy_url": "https://cdn/x",
    }
    with patch.object(studio.bot.http, "get_from_cdn", AsyncMock(return_value=b"audio")):
        await studio.command(ARTIST, "demo submit", allow_showcase=True, file=upload)
        await studio.submit(ARTIST, "Ece", "Gece")
        [review] = studio.in_channel(REVIEW)
        assert review.files[0].filename == "gece_i_i.mp3"
        await approve(studio)
        [card] = await studio.command(LISTENER, "demo browse")
        [reply] = await studio.click(LISTENER, card, "Dinle")
        assert reply.components[0]["url"] == "https://cdn/gece_i_i.mp3"
        await studio.command(STAFF, "demo showcase", demo=1, kind="spotlight")
        assert studio.in_channel(701)[0].files[0].filename == "gece_i_i.mp3"


async def test_failed_submission_leaves_nothing_behind(studio: Sim) -> None:
    studio.fail[f"POST /channels/{REVIEW}/messages"] = (403, 50001)
    await studio.command(ARTIST, "demo submit", allow_showcase=True)
    replies = await studio.submit(ARTIST, "Ece", "Gece", "https://x.com/a")
    assert "kanala yazamıyorum" in replies[-1].text
    async with studio.bot.db.session() as session:
        assert (await session.execute(select(m.DemoSubmission))).first() is None


async def test_feedback(studio: Sim) -> None:
    await studio.configure("music", anonymous_feedback=True)
    await send_demo(studio, consent=False)
    [question] = await studio.command(ARTIST, "feedback request", demo=1)  # private, so it asks first
    await studio.click(ARTIST, question, "Vazgeç")
    assert studio.in_channel(700) == []
    [question] = await studio.command(ARTIST, "feedback request", demo=1)
    await studio.click(ARTIST, question, "Evet")
    [post] = studio.in_channel(700)
    await studio.click(LISTENER, post, "Yorum yap")
    await studio.submit(LISTENER, "bas biraz fazla ama atmosfer harika")
    await studio.command(12, "feedback give", demo=1, anonymous=True)
    await studio.submit(12, "vokali öne almanı öneririm")
    await studio.deliver()
    assert len(studio.dms(ARTIST)) == 2 and all("<@" not in d.text for d in studio.dms(ARTIST))

    [page] = await studio.command(ARTIST, "feedback read", demo=1)
    assert "İsimsiz" in page.text and "<@12>" not in page.text
    [reply] = await studio.click(ARTIST, page, "İşime yaradı")
    assert "12" not in reply.text
    [page] = await studio.click(ARTIST, page, "▶")
    assert "<@11>" in page.text
    assert "İşe yaradı" in (await studio.command(12, "feedback history"))[0].text
    assert "bulamadım" in (await studio.command(LISTENER, "feedback read", demo=1))[0].text
    await studio.command(ARTIST, "feedback close", demo=1)
    assert "bulamadım" in (await studio.click(12, post, "Yorum yap"))[0].text


async def test_feedback_rules(db: Database, notifications) -> None:
    service = DemoService(db, notifications)
    fields = {"artist_name": "x", "title": "y", "link": "https://x.y", "max_pending": 1}
    demo = await service.submit(GUILD, 1, **fields)
    with pytest.raises(UserError, match="too_many_demos"):
        await service.submit(GUILD, 1, **fields)
    await service.set_feedback(GUILD, demo.id, 1, is_open=True)
    options = {"anonymous": False, "anonymous_allowed": False}
    with pytest.raises(UserError, match="own_demo"):
        await service.give_feedback(GUILD, demo.id, 1, "x", **options)
    with pytest.raises(UserError, match="no_anonymous"):
        await service.give_feedback(GUILD, demo.id, 2, "x", anonymous=True, anonymous_allowed=False)
    await ConnectionService(db, notifications).block(1, 2)
    with pytest.raises(UserError):
        await service.give_feedback(GUILD, demo.id, 2, "x", **options)
    entry = await service.give_feedback(GUILD, demo.id, 3, "x", **options)
    with pytest.raises(UserError):  # only the artist decides what helped
        await service.mark_helpful(GUILD, entry.id, 3)
    assert utcnow() - entry.created_at < timedelta(minutes=1)
