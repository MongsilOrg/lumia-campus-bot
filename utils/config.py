from __future__ import annotations

import os
from dataclasses import dataclass
from functools import cache


@dataclass(frozen=True)
class BotConfig:
    BOT_TOKEN: str
    GUILD_ID: int
    DASHBOARD_CHANNEL_ID: int


def _require(key: str) -> str:
    val = os.getenv(key)
    if not val:
        raise RuntimeError(f"환경변수 {key}가 설정되지 않았습니다.")
    return val


@cache
def get_config() -> BotConfig:
    return BotConfig(
        BOT_TOKEN=_require("BOT_TOKEN"),
        GUILD_ID=int(_require("GUILD_ID")),
        DASHBOARD_CHANNEL_ID=int(_require("DASHBOARD_CHANNEL_ID")),
    )
