# CRYBOITEEN architecture

## Starting point

The repository was empty: no code, no infrastructure and nothing to migrate.

## Layers

```
Discord gateway / interactions
        |
   cogs/            one extension per module: commands, listeners, component handlers
        |               parses input, checks permissions, talks to the Discord API, renders
        |
   ui/              theme (the only place embeds are created), persistent components,
        |               paginator, confirm dialog, generic modal
        |
   services/        business rules; no interaction objects, no embeds
        |
   db/              SQLAlchemy models and the session factory
        |
   PostgreSQL       (optional Redis for short-lived counters)
```

Dependencies point downwards only. Services never import cogs or `ui`, so they can be tested against
a real database without Discord.

| File | Responsibility |
| --- | --- |
| `config.py` | Process configuration from environment variables |
| `settings.py` | Per-server settings: typed, validated sections stored in `guild_config` |
| `i18n.py`, `locales/` | Turkish and English strings, one TOML file per module |
| `context.py` | Per-interaction context: language, timezone, settings, reply helpers |
| `errors.py` | `UserError` (translated, shown to the user) and the central handler |
| `permissions.py` | Staff groups, Discord permission checks and role hierarchy checks |
| `scheduler.py` | Durable job runner over `scheduled_tasks` |
| `counters.py` | Sliding-window counters, in memory or in Redis |
| `bot.py` | Wiring, start-up and graceful shutdown |

## Key decisions

**Persistent components are data, not objects.** Every long-lived button or menu has a custom ID of the form
`cb:b:<action>:<argument>`, and two `DynamicItem` classes route it to a registered handler. All state is in
the ID and the database, so buttons sent before a restart keep working. A view holding these items must never
be stopped or given a timeout: discord.py would then unregister the pattern for the whole process.
`ui/components.py` enforces this by always building fresh `timeout=None` views.

**Scheduling lives in PostgreSQL.** Reminders, event starts, poll and giveaway endings, listing expiry,
scheduled messages, prompts and retention are rows in `scheduled_tasks`. Workers claim due rows using
`FOR UPDATE SKIP LOCKED` and a lease. If the process dies mid-job, the lease runs out and the job is picked up
again. Delivery is therefore *at least once*, so handlers check current state before acting.

**Notifications are an outbox.** A service inserts a notification in the same transaction as the change that
caused it. A unique `dedupe_key` prevents duplicates. The delivery worker applies rate limits, retries with
backoff and renders in the recipient's language at send time.

**Server settings are validated JSONB.** `guild_config` has real columns for language and timezone, and one
JSONB column for module settings, which always passes through the Pydantic models in `settings.py`. These are
read as a whole, never joined on, and refer to Discord IDs that PostgreSQL could not enforce anyway. Everything
that *is* queried or related (profiles, attributes, RSVPs, votes and so on) is a normal relational table.

**Profiles are per server.** Something a member shares in one community never appears in another.
Language, timezone and notification choices belong to the user and apply everywhere.

**Uncertain detection never punishes.** Automod can delete a message (if configured) and opens a flag for
a human to decide on. Warning thresholds produce a recommendation unless an administrator turns on
automatic application, because warnings are themselves human decisions.

**Moderation needs Discord's own permission.** A configured moderator role opens reports and history, but
banning still requires *Ban Members*. The bot never becomes a way around Discord permissions.

**Redis is optional.** One process comfortably serves the servers a single VPS bot will have. With `REDIS_URL`
set, rate limits, XP cooldowns and flood/raid windows live in Redis and survive restarts.

**Statistics count, they do not watch.** Messages are counted in memory, written once a minute and on shutdown. A crash
loses at most that minute. What remains per person is one row per active day, deleted after 35 days.

**Ticket access is per category.** A category with its own roles is closed to the general ticket team. Transcripts are
built when needed and sent only to a channel that `@everyone` cannot see; this is checked again every time.

**The settings editor is generated.** `/config` reads the fields and their `ui` hints from `settings.py`. Channels and
roles are checked when they are chosen and again when they are used.

**`/purge` is not a scheduled job.** It can run for hours, and the scheduler runs its jobs one after another. The cog runs
it as a task of its own and stores the remaining channels, the position and the counters in `purges` after every page
of history, so that it continues after a restart. It reads history instead of using Discord's message search, whose
index can lag behind. A place that cannot be read and a message that cannot be deleted are counted and reported; the
report only says "all" about the places that were searched.

**Onboarding keeps its state in the database.** One message in the private channel is edited from step to step, and every
answer is stored before the next question appears. The channel topic ends in a marker with the member's ID. If the
bot stops between creating a channel and storing its number, the marker is how it finds the channel again instead of
making a second one. A lock per member keeps joining, clicking and leaving apart. The role is given before anything
is cleaned up: if that fails, the channel and the answers stay, and staff are told.

**Features meet through events, not imports.** Onboarding publishes an introduction by dispatching `introduction_shared`,
and `/privacy delete` announces `user_erased`. Each cog can still be read, tested and switched off by itself.

## Discord limits that shaped the command list

* A command that has subcommands cannot itself be invoked. `/profile`, `/stats` and `/config` on their own are
  therefore `/profile view` (defaults to you), `/stats overview` and `/config overview`.
* An app may have 100 top-level commands, with 25 subcommands each.
* Modals have at most five inputs and must be the *first* response to an interaction, so handlers that open
  one do only cached or very fast lookups beforehand.

* Messages older than 14 days cannot be deleted in bulk. `/purge` deletes them one at a time, as fast as Discord's rate
  limits allow.
* Messages in archived threads cannot be deleted. `/purge` opens the thread, deletes, and archives it again. Private
  threads the bot is not in are invisible without *Manage Threads*.
* Some system messages cannot be deleted by anyone.
* An interaction's reply can be edited for 15 minutes. After that, progress is shown by using `/purge` again, and the
  result arrives as a direct message and in the moderation log.
* A server may have 500 channels, and a category 50. Automatic welcome channels are therefore limited to 20 per minute;
  during a raid, further members get one by pressing the button in the welcome channel.
* Discord does not say whether a member left, was kicked or was banned, so the leave message is the same for all three.

## Risks

| Risk | Handling |
| --- | --- |
| Privileged intents (members, message content) not enabled | Clear start-up error; documented in `DEPLOYMENT.md` |
| Members with closed DMs | Notification marked failed, no retry loop |
| Attachment links expire on Discord's CDN | Demo files are re-uploaded to the private review channel |
| Deleted channels and roles | Resolved at use time; missing targets are reported in `/config` and logged |
| Two workers running the same job | Row locks and leases |
| Giveaway fairness disputes | Commit-reveal draw, see `GIVEAWAYS.md` |
| Audit of staff and config changes | `audit_logs` and `moderation_actions`, written with the change |

## Data retention

| Data | Kept |
| --- | --- |
| Delivered notifications, finished jobs | 30 days |
| Per-day active member rows | 35 days, then only daily totals remain |
| Audit log | 365 days (`AUDIT_RETENTION_DAYS`) |
| Closed reports | 365 days |
| Finished `/purge` counters | 30 days; the moderation record stays |
| Unfinished onboarding answers | 14 days without activity (`/config onboarding`) |
| Data of servers the bot has left | 30 days |
| Message content | Never stored; transcripts are files sent to the staff log channel |

`/privacy export` returns everything held about a user. `/privacy delete` removes it, except moderation records,
which are kept so that deletion cannot be used to escape a ban.
