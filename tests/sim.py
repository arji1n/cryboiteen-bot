"""A simulated Discord.

Runs the real bot, command tree, views and modals. Only the two HTTP clients are replaced: requests are checked
against Discord's documented limits, recorded, and answered with realistic payloads.
"""

from __future__ import annotations

import asyncio
import itertools
import json
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any
from unittest.mock import patch

import discord
from discord.webhook.async_ import AsyncWebhookAdapter

from cryboiteen.bot import CryboiteenBot
from cryboiteen.config import AppConfig
from cryboiteen.db import Database

BOT_ID = 500
OWNER = 1
MANAGE_GUILD, ADMIN, VIEW, SEND, EMBED = 1 << 5, 1 << 3, 1 << 10, 1 << 11, 1 << 14
_ids = itertools.count(1_300_000_000_000_000_000)
JOINED = "2024-01-01T00:00:00+00:00"


def user_payload(user_id: int, name: str | None = None, bot: bool = False) -> dict[str, Any]:
    return {
        "id": str(user_id),
        "username": name or f"user{user_id}",
        "discriminator": "0",
        "avatar": None,
        "bot": bot,
    }


def role_payload(role_id: int, name: str, permissions: int = 0, position: int = 1, **extra: Any) -> dict[str, Any]:
    return {
        "id": str(role_id), "name": name, "permissions": str(permissions), "position": position, "color": 0,
        "hoist": False, "managed": False, "mentionable": False, "flags": 0, **extra,
    }  # fmt: skip


def check_message(payload: dict[str, Any]) -> None:
    """Reject what Discord would reject."""
    total = 0
    for embed in payload.get("embeds") or []:
        assert len(embed.get("title") or "") <= 256 and len(embed.get("description") or "") <= 4096
        assert len(embed.get("fields", [])) <= 25
        for item in embed.get("fields", []):
            assert 1 <= len(item["name"]) <= 256 and 1 <= len(item["value"]) <= 1024, item
        total += sum(len(str(embed.get(k) or "")) for k in ("title", "description"))
        total += sum(len(f["name"]) + len(f["value"]) for f in embed.get("fields", []))
    assert total <= 6000
    assert len(payload.get("content") or "") <= 2000
    rows = payload.get("components") or []
    assert len(rows) <= 5
    seen: set[str] = set()
    for row in rows:
        assert 1 <= len(row["components"]) <= 5
        for item in row["components"]:
            if item["type"] == 2:
                assert item.get("label") or item.get("emoji")
                assert len(item.get("label") or "") <= 80
            elif item["type"] == 3:
                assert 1 <= len(item["options"]) <= 25 and item["max_values"] <= len(item["options"])
                assert sum(bool(o.get("default")) for o in item["options"]) <= item["max_values"]
                assert len({o["value"] for o in item["options"]}) == len(item["options"])
                assert all(1 <= len(o["label"]) <= 100 for o in item["options"])
            if item.get("custom_id"):
                assert len(item["custom_id"]) <= 100 and item["custom_id"] not in seen
                seen.add(item["custom_id"])


@dataclass
class Sent:
    """One message as Discord stores it."""

    id: int
    channel_id: int
    payload: dict[str, Any]
    ephemeral: bool = False
    files: list[discord.File] = field(default_factory=list)

    @property
    def text(self) -> str:
        parts = [self.payload.get("content") or ""]
        for embed in self.payload.get("embeds") or []:
            parts += [embed.get("title") or "", embed.get("description") or ""]
            parts += [f"{f['name']}: {f['value']}" for f in embed.get("fields", [])]
            parts.append((embed.get("footer") or {}).get("text", ""))
        return "\n".join(p for p in parts if p)

    @property
    def components(self) -> list[dict[str, Any]]:
        return [c for row in self.payload.get("components") or [] for c in row["components"]]

    def button(self, label: str) -> dict[str, Any]:
        found = [c for c in self.components if c["type"] == 2 and label in (c.get("label") or "")]
        assert found, f"no button {label!r} in {[c.get('label') for c in self.components]}"
        return found[0]

    @property
    def select(self) -> dict[str, Any]:
        return next(c for c in self.components if c["type"] in (3, 5, 6, 8))


class Sim:
    def __init__(self, db: Database, guild_id: int) -> None:
        config = AppConfig(
            _env_file=None, discord_token="x", database_url="postgresql://unused/x", sync_commands=False
        )
        self.bot = CryboiteenBot(config, db=db)
        self.guild_id = guild_id
        self.messages: dict[int, Sent] = {}
        self.requests: list[tuple[str, str, Any]] = []
        self.modal: dict[str, Any] | None = None
        self.replies: list[Sent] = []
        self.fail: dict[str, tuple[int, int]] = {}  # "METHOD /path-part" -> (HTTP status, Discord code)
        self.history: dict[int, list[dict[str, Any]]] = {}
        self.threads: dict[int, dict[str, Any]] = {}  # archived ones, which the bot has to ask for

    async def start(self) -> None:
        state = self.bot._connection
        self.bot.loop = state.loop = asyncio.get_running_loop()
        state.user = discord.ClientUser(state=state, data=user_payload(BOT_ID, "cryboiteen", bot=True))
        state.application_id = BOT_ID
        state._users[BOT_ID] = state.user
        self.bot.http.request = self._request
        self._patches = [
            patch.object(AsyncWebhookAdapter, "request", self._webhook),
            patch.object(self.bot, "wait_until_ready", lambda: asyncio.sleep(0)),
        ]
        for p in self._patches:
            p.start()
        everyone = role_payload(self.guild_id, "@everyone", VIEW | SEND | EMBED, 0)
        roles = [
            everyone,
            role_payload(601, "bot", ADMIN, 50),
            role_payload(602, "admin", ADMIN, 40),
            role_payload(603, "mod", (1 << 1) | (1 << 2) | (1 << 13) | (1 << 40), 30),
            role_payload(610, "synth", 0, 2),
            role_payload(611, "guitar", 0, 3),
            role_payload(612, "staffish", MANAGE_GUILD, 4),
            role_payload(613, "vip", 0, 5),
        ]
        hidden = [{"id": str(self.guild_id), "type": 0, "allow": "0", "deny": str(VIEW)}]
        channels = [self._channel(700, "general"), self._channel(701, "public")]
        channels += [self._channel(710 + i, f"staff{i}", overwrites=hidden) for i in range(4)]
        channels += [self._channel(720, "tickets", kind=4), self._channel(721, "voice", kind=2)]
        members = [self.member_payload(BOT_ID, [601], bot=True), self.member_payload(OWNER, [602])]
        members += [self.member_payload(2, [602]), self.member_payload(3, [603])]
        members += [self.member_payload(i) for i in range(10, 21)]
        guild = discord.Guild(
            state=state,
            data={
                "id": str(self.guild_id), "name": "underground", "owner_id": str(OWNER), "roles": roles,
                "channels": channels, "members": members, "member_count": len(members), "system_channel_id": "700",
            },
        )  # fmt: skip
        state._add_guild(guild)
        await self.bot.load_modules()

    async def stop(self) -> None:
        for name in list(self.bot.extensions):
            await self.bot.unload_extension(name)
        for p in self._patches:
            p.stop()

    @staticmethod
    def _channel(
        channel_id: int, name: str, kind: int = 0, overwrites: Any = (), topic: Any = None, parent: Any = None
    ) -> dict[str, Any]:
        return {
            "id": str(channel_id), "type": kind, "name": name, "position": 0, "permission_overwrites": list(overwrites),
            "nsfw": False, "parent_id": parent, "bitrate": 64000, "user_limit": 0, "topic": topic,
        }  # fmt: skip

    @staticmethod
    def member_payload(user_id: int, roles: list[int] | None = None, bot: bool = False) -> dict[str, Any]:
        return {
            "user": user_payload(user_id, bot=bot), "roles": [str(r) for r in roles or []], "joined_at": JOINED,
            "deaf": False, "mute": False, "flags": 0,
        }  # fmt: skip

    @property
    def guild(self) -> discord.Guild:
        guild = self.bot.get_guild(self.guild_id)
        assert guild
        return guild

    def member(self, user_id: int) -> discord.Member:
        member = self.guild.get_member(user_id)
        assert member, user_id
        return member

    # -- fake HTTP -----------------------------------------------------------------------------------

    def _message_payload(self, sent: Sent) -> dict[str, Any]:
        return {
            "id": str(sent.id), "channel_id": str(sent.channel_id), "author": user_payload(BOT_ID, bot=True),
            "content": sent.payload.get("content") or "", "timestamp": JOINED, "edited_timestamp": None, "tts": False,
            "mention_everyone": False, "mentions": [], "mention_roles": [], "pinned": False, "type": 0,
            "attachments": [
                {"id": str(next(_ids)), "filename": f.filename, "size": 1, "url": f"https://cdn/{f.filename}",
                 "proxy_url": "https://cdn/x"} for f in sent.files
            ],
            "embeds": sent.payload.get("embeds") or [], "components": sent.payload.get("components") or [],
            "flags": 64 if sent.ephemeral else 0,
        }  # fmt: skip

    def _store(self, payload: dict[str, Any], channel_id: int, files: Any = None) -> Sent:
        payload = json.loads(json.dumps(payload))
        check_message(payload)
        assert payload.get("content") or payload.get("embeds") or files, "empty message"
        sent = Sent(next(_ids), channel_id, payload, bool((payload.get("flags") or 0) & 64), list(files or []))
        self.messages[sent.id] = sent
        return sent

    @staticmethod
    def _body(payload: Any, multipart: Any) -> dict[str, Any]:
        if payload is not None:
            return dict(payload)
        for part in multipart or []:
            if part["name"] == "payload_json":
                return dict(json.loads(part["value"]))
        return {}

    async def _request(self, route: Any, *, files: Any = None, form: Any = None, **kwargs: Any) -> Any:
        path = route.url.split("/api/v10")[-1]
        body = self._body(kwargs.get("json"), form)
        body = body or dict(kwargs.get("params") or {})
        self.requests.append((route.method, path, body))
        for pattern, (status, code) in self.fail.items():
            method, part = pattern.split(" ")
            if method == route.method and part in path:
                kinds = {403: discord.Forbidden, 404: discord.NotFound}
                response = type("R", (), {"status": status, "reason": "simulated"})()
                raise kinds.get(status, discord.HTTPException)(response, {"code": code, "message": "simulated"})
        parts = path.split("?")[0].strip("/").split("/")
        if path == "/users/@me/channels":
            return {
                "id": str(int(body["recipient_id"]) + 8000),
                "type": 1,
                "recipients": [user_payload(int(body["recipient_id"]))],
            }
        if parts[0] == "channels" and parts[2:] == ["messages"] and route.method == "POST":
            return self._message_payload(self._store(body, int(parts[1]), files))
        if parts[0] == "channels" and parts[2:] == ["messages"] and route.method == "GET":
            before, after = int(body.get("before") or 1 << 62), int(body.get("after") or 0)
            found = [x for x in self.history.get(int(parts[1]), []) if after < int(x["id"]) < before]
            found.sort(key=lambda x: int(x["id"]), reverse=True)
            limit = int(body.get("limit") or 50)
            assert limit <= 100
            return found[-limit:] if after else found[:limit]
        if parts[0] == "channels" and parts[2:] == ["messages", "bulk-delete"]:
            ids = {int(i) for i in body["messages"]}
            oldest = discord.utils.time_snowflake(discord.utils.utcnow() - timedelta(days=14))
            assert 2 <= len(ids) <= 100 and min(ids) > oldest
            self._writable(int(parts[1]))
            self._forget(int(parts[1]), ids)
            return None
        if parts[0] == "channels" and parts[2:4] == ["threads", "archived"]:
            private = parts[4] == "private"
            below = [t for t in self.threads.values() if t["parent_id"] == parts[1] and (t["type"] == 12) == private]
            return {"threads": below, "members": [], "has_more": False}
        if parts[0] == "channels" and parts[2:] == ["users", "@me", "threads", "archived", "private"]:
            return {"threads": [], "members": [], "has_more": False}  # the bot is in none of them
        if parts[0] == "channels" and len(parts) == 2 and int(parts[1]) in self.threads:
            thread = self.threads[int(parts[1])]
            if route.method == "PATCH":
                thread["thread_metadata"]["archived"] = body["archived"]
            return thread
        if parts[0] == "channels" and len(parts) == 2 and route.method == "GET":
            return self._error_404()
        if parts[0] == "channels" and len(parts) == 2 and route.method == "DELETE":
            if channel := self.guild.get_channel(int(parts[1])):
                self.guild._remove_channel(channel)
            return None
        if parts[0] == "channels" and len(parts) == 4 and parts[2] == "messages" and route.method == "PATCH":
            if int(parts[3]) not in self.messages:
                return self._error_404()
            return self._message_payload(self._edit(int(parts[3]), body))
        if parts[0] == "channels" and len(parts) == 4 and parts[2] == "messages" and route.method == "DELETE":
            self.messages.pop(int(parts[3]), None)
            if int(parts[1]) in self.history:
                self._writable(int(parts[1]))
                if not self._forget(int(parts[1]), {int(parts[3])}):
                    return self._error_404()
            return None
        if parts[0] == "guilds" and parts[2:] == ["channels"] and route.method == "POST":
            assert len(body["name"]) <= 100 and len(body.get("topic") or "") <= 1024
            return self._channel(
                next(_ids),
                body["name"],
                body["type"],
                body.get("permission_overwrites", ()),
                body.get("topic"),
                body.get("parent_id"),
            )
        if parts[0] == "guilds" and parts[2:] == ["roles"] and route.method == "POST":
            data = role_payload(next(_ids), body["name"], int(body.get("permissions") or 0), 1)
            self.guild._add_role(discord.Role(guild=self.guild, state=self.bot._connection, data=data))
            return data
        if parts[0] == "channels" and len(parts) == 2 and route.method == "PATCH":
            channel = self.guild.get_channel(int(parts[1]))
            return self._channel(
                int(parts[1]), body.get("name") or channel.name, 0, body.get("permission_overwrites", ())
            )
        if parts[0] == "users" and len(parts) == 2:
            return user_payload(int(parts[1]))
        if parts[0] == "guilds" and len(parts) == 4 and parts[2] == "members" and route.method == "PATCH":
            return self.member_payload(int(parts[3])) | {
                "communication_disabled_until": body.get("communication_disabled_until")
            }
        if parts[0] == "guilds" and len(parts) == 6 and parts[4] == "roles":
            member, role = self.member(int(parts[3])), int(parts[5])
            if route.method == "PUT":
                member._roles.add(role)
            else:
                member._roles.remove(role)
            return None
        if parts[0] == "guilds" and len(parts) == 2:
            return {"id": parts[1], "name": self.guild.name}
        if parts[0] == "channels" and len(parts) == 4 and parts[2] == "messages" and route.method == "GET":
            if int(parts[3]) not in self.messages:
                return self._error_404()
            return self._message_payload(self.messages[int(parts[3])])
        if parts[0] == "guilds" and parts[2] == "members" and route.method == "GET":
            return self._error_404()
        return None

    def _writable(self, channel_id: int) -> None:
        """Discord refuses to delete messages in archived threads."""
        if channel_id in self.threads and self.threads[channel_id]["thread_metadata"]["archived"]:
            response = type("R", (), {"status": 400, "reason": "simulated"})()
            raise discord.HTTPException(response, {"code": 50083, "message": "Thread is archived"})

    def _forget(self, channel_id: int, ids: set[int]) -> int:
        left = [x for x in self.history[channel_id] if int(x["id"]) not in ids]
        count = len(self.history[channel_id]) - len(left)
        self.history[channel_id] = left
        return count

    @staticmethod
    def _error_404() -> Any:
        raise discord.NotFound(type("R", (), {"status": 404, "reason": "x"})(), {"code": 10007, "message": "x"})

    def _edit(self, message_id: int, body: dict[str, Any]) -> Sent:
        sent = self.messages[message_id]
        sent.payload = {**sent.payload, **json.loads(json.dumps(body))}
        check_message(sent.payload)
        return sent

    async def _webhook(
        self,
        route: Any,
        session: Any,
        *,
        payload: Any = None,
        multipart: Any = None,
        files: Any = None,
        **kwargs: Any,
    ) -> Any:
        body = self._body(payload, multipart)
        path = route.url.split("/api/v10")[-1].split("?")[0]
        if path.endswith("/callback"):
            token = path.split("/")[3]
            assert token not in self._answered, "interaction answered twice"
            self._answered.add(token)
            kind, data = body["type"], body.get("data") or {}
            sent = None
            if kind == 4:
                sent = self._reply(token, data, files)
            elif kind == 9:
                assert len(data["title"]) <= 45 and 1 <= len(data["components"]) <= 5
                for row in data["components"]:
                    if row["type"] == 18:  # a label: one menu, upload or text box, shown here like a plain row
                        assert not row["component"].get("label")
                        row["components"] = [row["component"] | {"label": row["label"]}]
                    text = row["components"][0]
                    assert 1 <= len(text["label"]) <= 45
                    assert text["type"] == 4 or row["type"] == 18, "menus and uploads need a label"
                    if text["type"] == 3:
                        assert 1 <= len(text["options"]) <= 25
                    if text["type"] != 4:
                        continue
                    assert len(text.get("value") or "") <= text["max_length"]
                    assert len(text.get("placeholder") or "") <= 100
                self.modal = data
            elif kind == 5:
                self._deferred[token] = data.get("flags", 0)
            elif kind == 7:
                sent = self._edit(self._source[token], data)
                self.replies.append(sent)
            result: dict[str, Any] = {
                "interaction": {"id": "1", "type": 2, "response_message_id": str(sent.id) if sent else None}
            }
            if sent:
                result["resource"] = {"type": kind, "message": self._message_payload(sent)}
            return result
        token = path.split("/")[3]
        if route.method == "PATCH" and path.endswith("@original"):
            message_id = self._source.get(token) or self._original.get(token)
            if message_id is None:  # the first answer after "thinking"
                body["flags"] = self._deferred.pop(token)
                return self._message_payload(self._reply(token, body, files))
            sent = self._edit(message_id, body)
            self.replies.append(sent)
            return self._message_payload(sent)
        if route.method == "POST":
            body["flags"] = (body.get("flags") or 0) | self._deferred.pop(token, 0)
            return self._message_payload(self._reply(token, body, files))
        return None

    def _reply(self, token: str, data: dict[str, Any], files: Any) -> Sent:
        sent = self._store(data, self._channel_of[token], files)
        self._original.setdefault(token, sent.id)
        self.replies.append(sent)
        return sent

    _parked: set[Any] = set()
    _answered: set[str] = set()
    _deferred: dict[str, int] = {}
    _source: dict[str, int] = {}
    _original: dict[str, int] = {}
    _channel_of: dict[str, int] = {}

    # -- acting as a user ----------------------------------------------------------------------------

    async def _interact(
        self,
        user_id: int,
        kind: int,
        data: dict[str, Any],
        channel: int,
        message: Sent | None = None,
        dm: bool = False,
    ) -> list[Sent]:
        token = f"token{next(_ids)}"
        self._channel_of[token] = channel
        payload: dict[str, Any] = {
            "id": str(next(_ids)), "application_id": str(BOT_ID), "type": kind, "token": token, "version": 1,
            "data": data, "attachment_size_limit": 10_000_000, "app_permissions": str(ADMIN), "locale": "tr",
        }  # fmt: skip
        if dm:
            payload["user"] = user_payload(user_id)
            payload["channel"] = {"id": str(channel), "type": 1, "recipients": [user_payload(user_id)]}
        else:
            member = self.member(user_id)
            roles = [r.id for r in member.roles if not r.is_default()]
            payload["guild_id"] = str(self.guild_id)
            payload["channel"] = {"id": str(channel), "type": 0}
            payload["member"] = self.member_payload(user_id, roles) | {
                "permissions": str(member.guild_permissions.value),
                "communication_disabled_until": None,
            }
        if message:
            self._source[token] = message.id
            payload["message"] = self._message_payload(message)
        self.replies, self.modal = [], None
        before = asyncio.all_tasks() - self._parked  # a click may wake up a command that waits for an answer
        self.bot._connection.parse_interaction_create(payload)
        await self._settle(before)
        return self.replies

    async def _settle(self, before: set[Any], limit: float = 5) -> None:
        """Wait until the handler finished, or is waiting for the user to press something."""
        deadline = asyncio.get_running_loop().time() + limit
        answered_at = None
        while asyncio.get_running_loop().time() < deadline:
            running = {t for t in asyncio.all_tasks() - before if "View.wait" not in repr(t) and not t.done()}
            running = {
                t
                for t in running
                if t.get_name().startswith(("CommandTree", "discord-ui")) or "_run_event" in repr(t.get_coro())
            }
            self._parked = running
            if not running:
                return
            count = len(self.replies) + (self.modal is not None)
            now = asyncio.get_running_loop().time()
            if count and (answered_at is None or answered_at[0] != count):
                answered_at = (count, now)
            if answered_at and now - answered_at[1] > 0.5:
                return  # answered, and still waiting: a confirmation dialog
            await asyncio.sleep(0.005)
        raise AssertionError("the bot did not answer in time")

    async def command(self, user_id: int, name: str, /, *, in_channel_: int = 700, **options: Any) -> list[Sent]:
        """`await sim.command(10, "profile view", member=11)`"""
        root, *rest = name.split()
        command: Any = self.bot.tree.get_command(root)
        path = [command]
        for part in rest:
            command = command.get_command(part)
            path.append(command)
        assert command is not None, name
        types = {p.name: p for p in command.parameters}
        resolved: dict[str, Any] = {}
        entries = []
        for key, value in options.items():
            kind = types[key].type.value
            if kind == 6:
                resolved.setdefault("users", {})[str(value)] = user_payload(value)
                if self.guild.get_member(value):
                    roles = [r.id for r in self.member(value).roles if not r.is_default()]
                    data = self.member_payload(value, roles)
                    data.pop("user")
                    resolved.setdefault("members", {})[str(value)] = data | {"permissions": "0"}
            elif kind == 7:
                target = self.guild.get_channel(value)
                resolved.setdefault("channels", {})[str(value)] = {
                    "id": str(value), "name": target.name, "type": target.type.value, "permissions": "0",
                }  # fmt: skip
            elif kind == 8:
                role = self.guild.get_role(value)
                resolved.setdefault("roles", {})[str(value)] = role_payload(
                    value, role.name, role.permissions.value, role.position
                )
            elif kind == 11:
                resolved.setdefault("attachments", {})[str(value["id"])] = value
                value = value["id"]
            if kind in (6, 7, 8, 11):
                value = str(value)
            entries.append({"name": key, "type": kind, "value": value})
        for part in reversed(path[1:]):
            kind = 2 if hasattr(part, "commands") else 1
            entries = [{"name": part.name, "type": kind, "options": entries}]
        data = {"id": "1", "name": root, "type": 1, "options": entries, "resolved": resolved}
        return await self._interact(user_id, 2, data, in_channel_)

    async def menu(self, user_id: int, name: str, target: int) -> list[Sent]:
        data_member = self.member_payload(target)
        data_member.pop("user")
        data = {
            "id": "1", "name": name, "type": 2, "target_id": str(target),
            "resolved": {"users": {str(target): user_payload(target)}, "members": {str(target): data_member | {"permissions": "0"}}},
        }  # fmt: skip
        return await self._interact(user_id, 2, data, 700)

    async def autocomplete(self, user_id: int, name: str, option: str, value: Any) -> list[Any]:
        command: Any = self.bot.tree
        for part in name.split():
            command = command.get_command(part)
        cog = command.binding
        interaction = type(
            "I",
            (),
            {"guild_id": self.guild_id, "user": self.member(user_id), "client": self.bot, "guild": self.guild},
        )()
        callback = command._params[option].autocomplete
        return (
            await callback(cog, interaction, value)
            if callback.__code__.co_argcount == 3
            else await callback(interaction, value)
        )

    async def click(self, user_id: int, message: Sent, label: str, *, dm: bool = False) -> list[Sent]:
        button = message.button(label)
        assert not button.get("disabled"), f"{label} is disabled"
        data = {"custom_id": button["custom_id"], "component_type": 2}
        return await self._interact(user_id, 3, data, message.channel_id, message, dm)

    async def choose(
        self, user_id: int, message: Sent, *values: Any, kind: int | None = None, index: int = 0
    ) -> list[Sent]:
        menus = [c for c in message.components if c["type"] in ((kind,) if kind else (3, 5, 6, 8))]
        select = menus[index]
        if select["type"] == 3:
            assert {str(v) for v in values} <= {o["value"] for o in select["options"]}
        assert select.get("min_values", 1) <= len(values) <= select.get("max_values", 1)
        data: dict[str, Any] = {
            "custom_id": select["custom_id"], "component_type": select["type"], "values": [str(v) for v in values],
        }  # fmt: skip
        if select["type"] == 8:
            data["resolved"] = {"channels": {
                str(v): {"id": str(v), "name": self.guild.get_channel(v).name, "type": self.guild.get_channel(v).type.value, "permissions": "0"}
                for v in values
            }}  # fmt: skip
        if select["type"] == 6:
            data["resolved"] = {"roles": {
                str(v): role_payload(v, (r := self.guild.get_role(v)).name, r.permissions.value, r.position) for v in values
            }}  # fmt: skip
        return await self._interact(user_id, 3, data, message.channel_id, message)

    async def submit(
        self, user_id: int, *answers: Any, channel: int = 700, message: Sent | None = None, dm: bool = False
    ) -> list[Sent]:
        """Fill in the open form, field by field, and send it."""
        assert self.modal, "no form is open"
        rows, files = [], {}
        for row, answer in itertools.zip_longest(self.modal["components"], answers, fillvalue=""):
            field = row["components"][0]
            assert not (field.get("required", True) and not answer), f"{field['label']} is required"
            filled = {"type": field["type"], "custom_id": field["custom_id"]}
            if field["type"] == 4:
                filled["value"] = answer
            elif field["type"] == 3:
                assert answer in {o["value"] for o in field["options"]}
                filled["values"] = [answer]
            else:
                filled["values"] = [str(answer["id"])] if answer else []
                files |= {str(answer["id"]): answer} if answer else {}
            labelled = {"type": 18, "component": filled}
            rows.append(labelled if row["type"] == 18 else {"type": 1, "components": [filled]})
        data = {"custom_id": self.modal["custom_id"], "components": rows, "resolved": {"attachments": files}}
        return await self._interact(user_id, 5, data, channel, message, dm=dm)

    async def fire(self, event: str, *args: Any) -> None:
        """Deliver a gateway event and wait for the listeners."""
        before = asyncio.all_tasks()
        self.bot.dispatch(event, *args)
        await asyncio.sleep(0)
        if pending := asyncio.all_tasks() - before:
            await asyncio.wait(pending, timeout=5)

    async def join(self, user_id: int) -> discord.Member:
        state = self.bot._connection
        member = discord.Member(data=self.member_payload(user_id), guild=self.guild, state=state)
        self.guild._add_member(member)
        await self.fire("member_join", member)
        return member

    async def leave(self, user_id: int) -> None:
        """Like the gateway: the member is gone from the cache before any listener runs."""
        member = self.guild.get_member(user_id)
        data: Any = {"guild_id": str(self.guild_id), "user": user_payload(user_id)}
        if member:
            self.guild._remove_member(member)
        user = member or discord.User(state=self.bot._connection, data=user_payload(user_id))
        await self.fire("raw_member_remove", discord.RawMemberRemoveEvent(data, user))

    def wrote(self, channel_id: int, user_id: int, age: timedelta, **extra: Any) -> int:
        """Put a message into a channel's history."""
        when = discord.utils.utcnow() - age
        message_id = discord.utils.time_snowflake(when) + next(_ids) % 4096
        self.history.setdefault(channel_id, []).append({
            "id": str(message_id), "channel_id": str(channel_id), "author": user_payload(user_id),
            "content": "gizli cümle", "timestamp": when.isoformat(), "edited_timestamp": None, "tts": False,
            "mention_everyone": False, "mentions": [], "mention_roles": [], "pinned": False, "type": 0,
            "attachments": [], "embeds": [], "components": [], "flags": 0, **extra,
        })  # fmt: skip
        return message_id

    def add_thread(self, thread_id: int, parent_id: int, *, archived: bool, private: bool = False) -> None:
        data: Any = {
            "id": str(thread_id), "guild_id": str(self.guild_id), "parent_id": str(parent_id), "name": "alt başlık",
            "type": 12 if private else 11, "owner_id": "10", "message_count": 1, "member_count": 1,
            "rate_limit_per_user": 0, "flags": 0, "thread_metadata": {
                "archived": archived, "auto_archive_duration": 60, "archive_timestamp": JOINED, "locked": False},
        }  # fmt: skip
        if archived:
            self.threads[thread_id] = data
        else:
            self.guild._add_thread(discord.Thread(guild=self.guild, state=self.bot._connection, data=data))

    # -- looking at the result -----------------------------------------------------------------------

    def in_channel(self, channel_id: int) -> list[Sent]:
        return [s for s in self.messages.values() if s.channel_id == channel_id and not s.ephemeral]

    def dms(self, user_id: int) -> list[Sent]:
        return self.in_channel(user_id + 8000)

    def called(self, method: str, part: str) -> list[Any]:
        return [body for m, path, body in self.requests if m == method and part in path]

    async def deliver(self) -> None:
        await self.bot.notifications.deliver_due(self.bot.send_notification)

    async def configure(self, section: str, **fields: Any) -> None:
        for name, value in fields.items():
            await self.bot.config_service.set_field(self.guild_id, OWNER, section, name, value)
