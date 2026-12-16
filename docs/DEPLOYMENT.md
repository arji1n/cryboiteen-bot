# Deploying CRYBOITEEN

You need a Linux VPS with 1 GB of memory, [Docker Engine with the Compose plugin](https://docs.docker.com/engine/install/),
and a Discord account that can add apps to your server.

## 1. Create the Discord application

In the [Discord Developer Portal](https://discord.com/developers/applications):

1. **New Application**, name it, then open **Bot**.
2. **Reset Token** and copy the token. It is shown once. Anyone who has it controls the bot.
3. Still on **Bot**, under *Privileged Gateway Intents*, turn on:
   * **Server Members Intent**: welcome messages, automatic roles, join and leave statistics, raid detection
   * **Message Content Intent**: automoderation, XP rules (length and repetition) and ticket transcripts

   Without both, the bot refuses to start and says so in the log. Apps in 100 or more servers need Discord's approval
   for these.
4. **Installation**: keep *Guild Install* only.

Invite it with this link, replacing `APPLICATION_ID` (on *General Information*):

```
https://discord.com/oauth2/authorize?client_id=APPLICATION_ID&scope=bot+applications.commands&permissions=1391839145014
```

| Permission | Used for |
| --- | --- |
| View Channels, Send Messages, Send Messages in Threads, Embed Links, Attach Files, Read Message History | Everything |
| Manage Roles | Role panels, automatic roles, verification, rewards, ticket access |
| Manage Channels | Ticket channels, private welcome channels |
| Manage Messages | `/purge`, `/mod purge`, automoderation |
| Manage Threads | `/purge` in archived, locked and private threads |
| Connect | `/purge` in the chat of voice channels |
| Moderate Members, Kick Members, Ban Members | `/mod` |
| Manage Server | Pausing invites during a raid |
| Mention Everyone | Pinging the role you choose for events, announcements and tickets |

If the bot is already in your server, add missing permissions to its role; it does not have to be invited again.
You can leave out permissions for features you do not use. `/config overview` lists what is missing.

After inviting it, open *Server Settings → Roles* and drag the bot's role **above** every role it should hand out and
every member it should be able to moderate. Discord enforces this.

## 2. Configure

Copy the project to the server, then in its folder:

```sh
cp .env.example .env
chmod 600 .env
nano .env
```

| Variable | Required | Meaning |
| --- | --- | --- |
| `DISCORD_TOKEN` | yes | The bot token |
| `POSTGRES_PASSWORD` | yes | Letters and digits only, because it becomes part of a URL. `openssl rand -hex 32` makes a good one |
| `DATABASE_URL` | without Compose | `postgresql://user:password@host:5432/name`. Compose sets it for you |
| `REDIS_URL` | no | See [Redis](#redis) |
| `DEFAULT_LANGUAGE` | no | `tr` (default) or `en`, for new servers |
| `DEFAULT_TIMEZONE` | no | Default `Europe/Istanbul`, for new servers |
| `LOG_LEVEL` | no | `DEBUG`, `INFO`, `WARNING` or `ERROR` |
| `LOG_JSON` | no | `false` for readable logs |
| `DEV_GUILD_ID` | no | Development: register commands in one server only |
| `AUDIT_RETENTION_DAYS` | no | Default 365, at least 30 |

Rarely needed, and not passed on by the Compose file: `SYNC_COMMANDS=false` (do not register commands at start),
`SCHEDULER_INTERVAL_SECONDS` (default 5) and `HEARTBEAT_FILE` (read by the health check).

`POSTGRES_PASSWORD` takes effect when the database is first created. Changing it later also needs
`ALTER USER cryboiteen PASSWORD '...'` inside the database.

## 3. Start

```sh
docker compose up -d --build
docker compose ps
docker compose logs -f bot
```

`migrate` creates the tables and exits with code 0. `bot` logs `ready`, and shows as `healthy` after about a minute.
New commands can take a few minutes to appear in Discord; restarting your Discord client helps.

Then run `/setup` in your server.

`/setup` and `/config` are visible to members with *Manage Server*. If you appoint bot administrators through
`/config permissions` who do not have it, also allow their role under *Server Settings → Integrations → the bot*.

## Private welcome channels

`/onboarding setup` creates what is missing (`#welcome`, a private category, the `Member` role) and switches onboarding
on. It never changes the permissions of existing channels, because only you know which ones newcomers may see. Do it in
this order, or existing members lose access:

1. Give every existing member the `Member` role.
2. In each channel that should be for members only, allow *View Channel* for `Member` and deny it for `@everyone`.
3. Join with a second account and go through the questions once.

Use either onboarding or the verification button, not both. Questions, lists and times: `/config onboarding`.

## Updating

```sh
sh scripts/backup.sh
git pull                        # or copy the new files over
docker compose up -d --build
```

Migrations run first, and the bot starts only if they succeed. Buttons, menus and scheduled jobs live in the database
and in Discord, so they keep working. Jobs that came due while the bot was down run as soon as it is back.

To go back to an older version, put the old code in place. If that version had fewer migrations, undo them **first**,
with the new code: `docker compose run --rm migrate alembic downgrade <revision>`. Downgrades can drop data. When in doubt,
restore the backup instead.

## Migrations by hand

```sh
docker compose run --rm migrate alembic current
docker compose run --rm migrate alembic upgrade head
```

For developers, after changing a model: `alembic revision --autogenerate -m "what changed"`, then read the generated file.
The tests fail if models and migrations disagree.

## Backups

```sh
sh scripts/backup.sh
KEEP_DAYS=14 sh scripts/backup.sh /srv/backups
```

Daily at 03:15, with `crontab -e`:

```
15 3 * * * cd /opt/cryboiteen && KEEP_DAYS=14 sh scripts/backup.sh >> /var/log/cryboiteen-backup.log 2>&1
```

Backups contain personal data: keep them private, and copy them to another machine, since a backup on the same disk does not
survive losing the disk. Keep `.env` somewhere safe as well; it is not part of the backup. Someone who deleted their
data is still in older backups, so do not keep those for longer than you need.

To restore:

```sh
sh scripts/restore.sh backups/cryboiteen-20270314T031500Z.dump
```

It checks the file, asks you to confirm, stops the bot, restores in a single transaction, applies newer migrations and
starts the bot. Try it once before you need it.

## Logs

Logs go to standard output as one JSON object per line. Docker keeps 5 files of 10 MB per container.

```sh
docker compose logs --since 1h bot
docker compose logs --no-log-prefix bot | grep '"level": "ERROR"'
docker compose logs --no-log-prefix bot | grep 1a2b3c4d    # the code a member was shown with an error
```

Tokens, webhook addresses and passwords in URLs are masked. Message content is never logged.

## Redis

One bot process does not need it. Without it, rate limits, XP cooldowns and flood windows start from zero after a restart.
To keep them, set `REDIS_URL=redis://redis:6379/0` in `.env` and run:

```sh
docker compose --profile redis up -d
```

Everything that matters is in PostgreSQL either way. Run only one bot process per token: two would each answer every
event. Sharding is not set up; Discord requires it from 2,500 servers.

## When something is wrong

| Symptom | Cause |
| --- | --- |
| `bot` restarts again and again | `docker compose logs bot`: a wrong token, or an intent that is not turned on |
| `migrate` fails, password error | `POSTGRES_PASSWORD` was changed after the database was created |
| Commands do not appear | The invite lacked `applications.commands`, or `DEV_GUILD_ID` is set |
| "my role is too low" | Drag the bot's role higher |
| A member gets no direct messages | They do not accept them from this server. The bot does not keep trying |
| `unhealthy` | Discord or the database was unreachable for 90 seconds. The bot reconnects by itself. Docker does not restart a container for being unhealthy; `docker compose restart bot` does |

## Without Docker

Python 3.12, PostgreSQL 14 or newer and [uv](https://docs.astral.sh/uv/):

```sh
uv sync --no-dev
export DATABASE_URL=postgresql://... DISCORD_TOKEN=...
uv run --no-dev alembic upgrade head
uv run --no-dev python -m cryboiteen
```

Run it under systemd with `Restart=always` and `TimeoutStopSec=40`. SIGTERM shuts it down cleanly.
