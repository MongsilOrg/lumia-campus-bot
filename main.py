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
from discord.ext import commands, tasks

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


def main() -> None:
    cfg = get_config()

    intents = discord.Intents.default()
    intents.members = True

    bot = commands.Bot(command_prefix="!", intents=intents)

    # Supabase 무료 프로젝트는 일주일간 DB 요청이 적으면 일시정지됨
    @tasks.loop(hours=4)
    async def keep_supabase_awake():
        try:
            client = await init_supabase()
            await client.table("products").select("product_name").limit(1).execute()
        except Exception:
            log.warning("Supabase 일시정지 방지 조회 실패", exc_info=True)

    @bot.tree.error
    async def on_app_command_error(interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
        name = interaction.command.qualified_name if interaction.command else "?"
        log.error("[명령] /%s 처리 실패: user=%s", name, interaction.user.id, exc_info=error)
        await send_error(interaction)

    @bot.event
    async def on_ready():
        log.info("봇 로그인: %s (ID: %s)", bot.user, bot.user.id)

        if not getattr(bot, "_setup_done", False):
            try:
                await init_supabase()
                for ext in (
                    "commands.exchange",
                    "commands.point_commands",
                    "commands.user_commands",
                    "commands.log_commands",
                    "commands.product_commands",
                    "commands.nick_change_commands",
                ):
                    if ext not in bot.extensions:
                        await bot.load_extension(ext)
                guild = discord.Object(id=cfg.GUILD_ID)
                bot.tree.copy_global_to(guild=guild)
                await bot.tree.sync(guild=guild)
            except Exception:
                log.exception("초기 설정 실패, 다음 on_ready에서 다시 시도")
                return
            bot._setup_done = True
            log.info("슬래시 커맨드 동기화 완료")

        if not keep_supabase_awake.is_running():
            keep_supabase_awake.start()

    bot.run(cfg.BOT_TOKEN, log_handler=None)


if __name__ == "__main__":
    main()
