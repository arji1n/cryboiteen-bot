# CRYBOITEEN

**Türkçe:** bütün özellikler ve komutlar için [README.tr.md](README.tr.md)

A Discord bot that runs a community: introductions, profiles, role panels, collaborations, events, a music hub, levels,
polls, giveaways, tickets, moderation and statistics. It speaks Turkish and English, and each member picks their own.

## Quick start

```sh
cp .env.example .env            # fill in DISCORD_TOKEN and POSTGRES_PASSWORD
docker compose up -d --build
```

Then run `/setup` in your server. Creating the Discord application, the two intents it needs and the invite link are
covered in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Documentation

| | |
| --- | --- |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Developer Portal, installing, updating, backups, logs, troubleshooting |
| [COMMANDS.md](docs/COMMANDS.md) | Every command |
| [CHECKLIST.md](docs/CHECKLIST.md) | The specification, point by point, and what has not been verified |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Structure, decisions, risks, data retention |
| [GIVEAWAYS.md](docs/GIVEAWAYS.md) | How draws work and how to check one |

## Modules

Each can be switched off with `/config modules`.

| Module | What members get |
| --- | --- |
| Community | `/profile`, `/introduce`, `/directory`, role panels, welcome and leave messages, private welcome channels, verification |
| Social | `/collab` listings and applications, `/connect`, `/block` |
| Events | `/event` with RSVP, capacity, reminders and repeats |
| Music | `/demo` with staff review, `/feedback`, showcase |
| Engagement | `/level`, `/badge`, daily questions and weekly challenges |
| Utility | `/poll`, `/giveaway`, `/remind`, `/suggest`, `/random`, `/announce`, `/server`, button panels with `/panel` |
| Tickets | `/ticket` private channels with transcripts |
| Moderation | `/mod`, `/purge`, reports, appeals, automoderation, raid alerts |
| Analytics | `/stats`, and `/stats pending` for what staff still have to do |

Members control their own data with `/preferences` and `/privacy` (export and delete).

## Development

```sh
uv sync                                  # Python 3.12, dependencies and test tools
uv run pytest                            # starts its own throwaway PostgreSQL
uv run ruff format . && uv run ruff check . && uv run mypy
```

Tests run the real bot, command tree, buttons and forms against a real PostgreSQL; only Discord's HTTP API is simulated
(`tests/sim.py`). Set `TEST_DATABASE_URL` to use your own server. **Its contents are erased.**

To run it for real during development, set `DEV_GUILD_ID` so commands show up at once.

### Adding things

* **A setting:** a field in `settings.py` and a label under `[config.<section>]` in both `admin.toml` files. `/config`
  shows it without further code.
* **A command:** a method in a cog, with texts under `[cmd]` and `[param]` in both languages. Then run
  `python scripts/commands_doc.py`.
* **A button that survives restarts:** `PersistentButton("area.action", id)` and a method marked `@component("area.action")`.
* **A language:** a folder in `locales/` and an entry in `i18n.LANGUAGES`.

The tests fail on missing translations, buttons without a handler, and models without a migration.
