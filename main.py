from __future__ import annotations

import sentry_sdk, os
from dotenv import load_dotenv

# utils.config 를 import 하기 전이라 여기서 .env 를 읽어야 DSN 이 빈 문자열로 설정되지 않음
load_dotenv()


def _sentry_before_send(event, hint):
    """일시적 네트워크 에러는 Sentry로 보내지 않는다."""
    exc_info = hint.get("exc_info")
    if exc_info:
        name = getattr(exc_info[0], "__name__", "")
        msg = str(exc_info[1])
        if name in ("TimeoutError", "ConnectTimeoutError", "ReadTimeout", "ConnectionError", "ClientConnectorError", "ClientOSError", "ServerDisconnectedError", "WSServerHandshakeError", "ConnectionClosed", "ConnectionResetError"):
            return None
        for _t in ("Connection timeout", "Cannot connect to host", "Temporary failure in name resolution", "네트워크 오류", "연결 중 오류"):
            if _t in msg:
                return None
    return event


# 지역 변수에 쿠폰 코드와 이메일이 들어 있어 보내지 않음
sentry_sdk.init(dsn=os.getenv("SENTRY_DSN", ""), traces_sample_rate=0.1, before_send=_sentry_before_send, include_local_variables=False)

import logging
from service.superbase import init_supabase
import discord
from discord.ext import commands

from utils.config import get_config
from utils.views import send_error

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("lumia-campus-bot")

# 음성 기능을 쓰지 않아 PyNaCl, davey 미설치 경고를 끔
discord.VoiceClient.warn_nacl = False
discord.VoiceClient.warn_dave = False


EXTENSIONS = (
    "commands.exchange",
    "commands.point_commands",
    "commands.user_commands",
    "commands.log_commands",
    "commands.product_commands",
    "commands.nick_change_commands",
)


class LumiaBot(commands.Bot):
    def __init__(self, guild_id: int) -> None:
        super().__init__(
            command_prefix=commands.when_mentioned,
            help_command=None,
            intents=discord.Intents(guilds=True),
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self._guild = discord.Object(id=guild_id)
        self.tree.error(on_app_command_error)

    async def setup_hook(self) -> None:
        # repository 모듈이 import 시점에 클라이언트를 가져가므로 확장보다 먼저 실행
        await init_supabase()
        for ext in EXTENSIONS:
            await self.load_extension(ext)
        self.tree.copy_global_to(guild=self._guild)
        try:
            await self.tree.sync(guild=self._guild)
        except discord.HTTPException:
            # 전에 동기화한 명령은 Discord에 남아 있어 봇은 계속 실행
            log.exception("슬래시 커맨드 동기화 실패")
        else:
            log.info("슬래시 커맨드 동기화 완료")

    async def on_ready(self) -> None:
        log.info("봇 로그인: %s (ID: %s)", self.user, self.user.id)


async def on_app_command_error(interaction: discord.Interaction, error: discord.app_commands.AppCommandError) -> None:
    name = interaction.command.qualified_name if interaction.command else "?"
    log.error("[명령] /%s 처리 실패: user=%s", name, interaction.user.id, exc_info=error)
    if isinstance(getattr(error, "original", None), discord.HTTPException):
        # 처리는 끝나고 결과 전송만 실패했을 수 있음
        await send_error(interaction, "결과를 표시하지 못했습니다.\n요청이 처리됐는지 확인한 뒤 다시 시도해주세요.")
    else:
        await send_error(interaction)


def main() -> None:
    cfg = get_config()
    LumiaBot(cfg.GUILD_ID).run(cfg.BOT_TOKEN, log_handler=None)


if __name__ == "__main__":
    main()
