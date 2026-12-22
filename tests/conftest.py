import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

# .env가 있어도 시험 오류를 Sentry로 보내지 않음
os.environ["SENTRY_DSN"] = ""

import service.superbase

# repository 모듈이 import 시점에 가져가는 클라이언트 대신 사용
service.superbase.supabase = MagicMock()


def text_of(view) -> str:
    return "\n".join(i.content for i in view.walk_children() if isinstance(i, discord.ui.TextDisplay))


def button(view, label):
    return next(i for i in view.walk_children() if isinstance(i, discord.ui.Button) and i.label == label)


class Interaction:
    """응답과 후속 메시지에 실린 View를 sent에 순서대로 모으는 가짜 Interaction"""

    def __init__(self, user):
        self.user = user
        self.sent = []
        self.command = None
        self.client = MagicMock(get_cog=MagicMock(return_value=None))
        self._done = False
        self.response = SimpleNamespace(
            is_done=lambda: self._done,
            defer=AsyncMock(side_effect=self._defer),
            send_message=AsyncMock(side_effect=self._respond),
            edit_message=AsyncMock(side_effect=self._respond),
        )
        self.followup = SimpleNamespace(send=AsyncMock(side_effect=self._send))
        self.edit_original_response = AsyncMock(side_effect=self._send)

    async def _defer(self, **_kwargs):
        self._done = True

    async def _respond(self, *, view, **_kwargs):
        self._done = True
        self.sent.append(view)

    async def _send(self, *, view, **_kwargs):
        self.sent.append(view)
        return MagicMock(edit=AsyncMock())

    @property
    def last(self) -> str:
        return text_of(self.sent[-1])


@pytest.fixture
def member():
    m = MagicMock(spec=discord.Member)
    m.id = 1
    m.nick = "홍*길동"
    m.display_name = "홍*길동"
    role = MagicMock()
    role.name = "재학생"
    m.roles = [role]
    return m


@pytest.fixture
def interaction(member):
    return Interaction(member)
