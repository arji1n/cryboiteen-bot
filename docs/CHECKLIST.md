# Implementation checklist

The specification, point by point. **Done** means implemented and covered by automated tests. What has not been
verified is at the end.

| § | Requirement | Status | Where |
| --- | --- | --- | --- |
| 1 | Turkish and English, per-user and per-server language, texts outside the code | Done | `i18n.py`, `locales/` |
| 1 | One visual theme | Done | `ui/theme.py` |
| 2 | Modular async architecture, locked dependencies, migrations, structured logs, clean shutdown | Done | [ARCHITECTURE.md](ARCHITECTURE.md), `uv.lock` |
| 3 | Welcome, leave, direct messages, automatic roles, account age, verification | Done | `cogs/welcome.py` |
| 3 | Profiles with visibility settings | Done | `cogs/profiles.py` |
| 3 | Introductions: form, own questions, editing, approval, archive | Done | `cogs/introductions.py` |
| 3 | Role panels: categories, limits, exclusive choice | Done | `cogs/role_panels.py` |
| – | Visual style, button panels, forms with file upload and menus | Done; the forms have not been tried on Discord itself | `ui/theme.py`, `ui/components.py`, `cogs/panels.py` |
| 3 | Directory | Done | `/directory` |
| 4 | Collaboration listings, applications, expiry, filters | Done | `cogs/collabs.py` |
| 4 | Discovery, connections, blocking, reporting | Done | `cogs/connections.py`, `/mod report` |
| 5 | Events: RSVP, capacity, reminders, repeats, history, timezones | Done | `cogs/events.py` |
| 6 | Moderation commands, warnings, thresholds, history, appeals, reports | Done | `cogs/moderation.py` |
| 6 | Automoderation and raid alerts with human review | Done | `services/automod.py` |
| 7 | Demos: submission, review, archive, withdrawal | Done | `cogs/music.py` |
| 7 | Feedback: requests, answers, anonymous option, status, history | Done | `cogs/music.py` |
| 7 | Showcase: selected, weekly, community highlight, artist spotlight, with consent | Done | `cogs/music.py` |
| 8 | XP, cooldown, anti-spam, levels, leaderboard, exclusions, role rewards | Done | `cogs/engagement.py` |
| 8 | Configurable badges | Done | `services/engagement.py` |
| 8 | Daily questions, weekly and event challenges | Done | `cogs/prompts.py` |
| 9 | Polls and secret ballots, auditable giveaways | Done | `cogs/polls.py`, [GIVEAWAYS.md](GIVEAWAYS.md) |
| 9 | Reminders, scheduled and temporary announcements, random picks, suggestions, info pages | Done | `cogs/utility.py` |
| 10 | Tickets: types, private channels, assignment, reopen, transcripts, access per category | Done | `cogs/tickets.py` |
| 11 | Statistics with aggregation and caching | Done | `cogs/analytics.py` |
| 12 | Central notifications: opt-out, languages, rate limits, retries, no duplicates | Done | `services/notifications.py` |
| 13 | Configuration with validation, and a setup wizard | Done | `cogs/admin.py` |
| 14 | All listed tables, keys, indexes, retention | Done | `db/models/`, `services/privacy.py` |
| 15 | Secrets, permissions, validation, export and deletion, log masking | Done | `permissions.py`, `log.py` |
| 16 | Persistent components, expired interactions, deleted channels, jobs surviving restarts | Done | `ui/components.py`, `scheduler.py` |
| 17 | Tests with a real database | Done | `tests/` |
| 18 | Dockerfile, Compose, backup and restore, instructions | Done, except the backup scripts | see below |

## Where the result differs from the specification

* **`/profile`, `/stats` and `/config` alone** do not exist: Discord does not let a command with subcommands be called by
  itself. Use `/profile view`, `/stats overview` and `/config overview`.
* **Soft deletion** is done with status values (withdrawn demos, closed listings, revoked warnings, cancelled events), not
  with a `deleted_at` column. Personal data that a member deletes is really deleted.
* **Automoderation never punishes.** It can delete a message and it opens a case for staff. Warning thresholds can be
  applied automatically if an administrator turns that on.
* **Redis** is only used for short-lived counters, because PostgreSQL already handles jobs and notifications.
* **Giveaway odds** cannot be proven against the person who operates the database; see [GIVEAWAYS.md](GIVEAWAYS.md).

## Added later

| Requirement | Status | Where |
| --- | --- | --- |
| Join and leave announcements with their own texts and channel | Done | `cogs/welcome.py`, `/config welcome` |
| `/purge`: all messages of a member, with confirmation, progress, stop, honest report | Done | `cogs/purge.py` |
| Private welcome channel with a guided introduction and the `Member` role | Done | `cogs/onboarding.py` |
| `/help` by topic, with every command and its description | Done | `cogs/account.py` |
| Staff overview of what is waiting | Done | `/stats pending` |
| Profiles: what someone is looking for, and answers to the server's own questions | Done | `/profile edit` |

Considered and left as they are: notification choices (`/preferences notifications`), event management (`/event edit`
and `/event cancel`), collaboration discovery (`/collab browse`, `/directory shared`) and error messages. They already did
what was asked, and more commands would only make them harder to find.

## Not verified

The bot has run in a real server with Docker. These have not been tried there:

* **What was added later** (the table above). The tests check every request against a simulation of Discord's API and its
  documented limits. Try `/purge` on a test account first.
* **The backup and restore scripts.** Only the dump and restore options they use were tested.
* **A real Redis server.** Only a simulated one was used.

Suggested first run in a test server: `/setup`, then one role panel, one event that starts in ten minutes, one demo with a
file, one ticket that you close, `docker compose restart bot` followed by pressing an old button, and one backup and
restore.
