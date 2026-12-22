import logging

import discord
from discord import app_commands
from discord.ext import commands
from discord.utils import escape_markdown
from repository.point_repository import fetch_point, minus_point, plus_point, update_point
from commands.exchange import _handle_point_check
from utils.views import error_view, success_view, warn_view, info_view, pt

log = logging.getLogger("lumia-campus-bot.points")


def _not_registered_view(name: str) -> discord.ui.LayoutView:
    return error_view(f"등록되지 않은 유저입니다: **{name}**\n/유저_정보등록으로 먼저 등록해주세요.")


def _unconfirmed_view(name: str, action: str) -> discord.ui.LayoutView:
    # 응답을 못 받아도 DB에는 반영됐을 수 있어 바로 다시 시도하라고 안내하지 않음
    return error_view(
        f"**{name}**님의 포인트 {action} 결과를 확인하지 못했습니다.\n"
        "/포인트_조회로 반영 여부를 확인해주세요."
    )


class PointSystem(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="포인트", description="내 포인트를 확인합니다.")
    async def get_point_cmd(self, interaction: discord.Interaction):
        await _handle_point_check(interaction)

    @app_commands.command(name="포인트_조회", description="다른 유저의 포인트를 확인합니다.")
    @app_commands.describe(member="대상 유저")
    @app_commands.default_permissions(administrator=True)
    async def get_user_point_cmd(self, interaction: discord.Interaction, member: discord.Member):
        await interaction.response.defer(ephemeral=True)
        name = escape_markdown(member.display_name)
        result = await fetch_point(member.id)
        if result is None:
            await interaction.followup.send(view=_not_registered_view(name), ephemeral=True)
            return
        await interaction.followup.send(
            view=info_view(
                f"## 포인트 조회\n\n"
                f"**{name}**님의 보유 포인트\n"
                f"# {pt(result)}"
            ),
            ephemeral=True,
        )

    @app_commands.command(name="포인트_추가", description="포인트를 추가합니다.")
    @app_commands.describe(member="대상 유저", points="추가할 포인트")
    @app_commands.default_permissions(administrator=True)
    async def add_point_cmd(self, interaction: discord.Interaction, member: discord.Member, points: int):
        await interaction.response.defer(ephemeral=True)
        if points <= 0:
            await interaction.followup.send(
                view=warn_view("추가할 포인트는 1 이상이어야 합니다."), ephemeral=True
            )
            return
        name = escape_markdown(member.display_name)
        try:
            result = await plus_point(member.id, points)
        except Exception:
            log.exception("[포인트 추가] 실패: user=%s amount=%s by=%s", member.id, points, interaction.user.id)
            await interaction.followup.send(view=_unconfirmed_view(name, "추가"), ephemeral=True)
            return
        if result is None:
            await interaction.followup.send(view=_not_registered_view(name), ephemeral=True)
            return
        log.info("[포인트 추가] user=%s amount=%s 잔여=%sP by=%s", member.id, points, result, interaction.user.id)
        await interaction.followup.send(
            view=success_view(
                f"**{name}**님에게 **{pt(points)}**를 추가했습니다.\n"
                f"현재 포인트: **{pt(result)}**"
            ),
            ephemeral=True,
        )

    @app_commands.command(name="포인트_감소", description="포인트를 차감합니다.")
    @app_commands.describe(member="대상 유저", points="차감할 포인트")
    @app_commands.default_permissions(administrator=True)
    async def remove_point_cmd(self, interaction: discord.Interaction, member: discord.Member, points: int):
        await interaction.response.defer(ephemeral=True)
        if points <= 0:
            await interaction.followup.send(
                view=warn_view("차감할 포인트는 1 이상이어야 합니다."), ephemeral=True
            )
            return
        name = escape_markdown(member.display_name)
        try:
            result = await minus_point(member.id, points)
        except Exception as e:
            if "23514" in str(e):
                log.warning("[포인트 차감] 잔액 부족: user=%s amount=%s", member.id, points)
                error = warn_view(f"**{name}**님의 포인트가 부족합니다.\n/포인트_조회로 보유 포인트를 확인해주세요.")
            else:
                log.exception("[포인트 차감] 실패: user=%s amount=%s by=%s", member.id, points, interaction.user.id)
                error = _unconfirmed_view(name, "차감")
            await interaction.followup.send(view=error, ephemeral=True)
            return
        if result is None:
            await interaction.followup.send(view=_not_registered_view(name), ephemeral=True)
            return
        log.info("[포인트 차감] user=%s amount=%s 잔여=%sP by=%s", member.id, points, result, interaction.user.id)
        await interaction.followup.send(
            view=success_view(
                f"**{name}**님의 포인트에서 **{pt(points)}**를 차감했습니다.\n"
                f"현재 포인트: **{pt(result)}**"
            ),
            ephemeral=True,
        )

    @app_commands.command(name="포인트_업데이트", description="포인트를 입력한 값으로 변경합니다.")
    @app_commands.describe(member="대상 유저", points="변경 후 포인트")
    @app_commands.default_permissions(administrator=True)
    async def update_point_cmd(self, interaction: discord.Interaction, member: discord.Member, points: int):
        await interaction.response.defer(ephemeral=True)
        if points < 0:
            await interaction.followup.send(
                view=warn_view("포인트는 0 이상이어야 합니다."), ephemeral=True
            )
            return
        name = escape_markdown(member.display_name)
        try:
            prev = await fetch_point(member.id)
            result = None if prev is None else await update_point(member.id, points)
        except Exception:
            log.exception("[포인트 변경] 실패: user=%s new=%s by=%s", member.id, points, interaction.user.id)
            await interaction.followup.send(view=_unconfirmed_view(name, "변경"), ephemeral=True)
            return
        if prev is None:
            await interaction.followup.send(view=_not_registered_view(name), ephemeral=True)
            return
        if result is None:
            log.error("[포인트 변경] 결과 없음: user=%s new=%s by=%s", member.id, points, interaction.user.id)
            await interaction.followup.send(view=_unconfirmed_view(name, "변경"), ephemeral=True)
            return
        log.info("[포인트 변경] user=%s prev=%sP new=%sP by=%s", member.id, prev, points, interaction.user.id)
        await interaction.followup.send(
            view=success_view(
                f"**{name}**님의 포인트를 변경했습니다.\n"
                f"이전 **{pt(prev)}**, 현재 **{pt(points)}**"
            ),
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(PointSystem(bot))
