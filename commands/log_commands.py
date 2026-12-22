import discord
from discord import app_commands
from discord.ext import commands
from discord.utils import escape_markdown
from repository.log_repository import get_log, get_product_log
from view.pagination_view import buyers_view, purchases_view
from utils.views import info_view
from commands.exchange import product_name_autocomplete
class LogSystem(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="구매이력", description="내 구매 내역을 확인합니다.")
    @app_commands.default_permissions(administrator=True)
    async def get_log_cmd(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        result, total_count = await get_log(interaction.user.id)
        if not result:
            await interaction.followup.send(
                view=info_view("구매 내역이 없습니다."), ephemeral=True
            )
            return
        pview = purchases_view(interaction.user.id, interaction.user.display_name, result, total_count)
        pview.message = await interaction.followup.send(view=pview, ephemeral=True)

    @app_commands.command(name="구매이력_조회", description="다른 유저의 구매 내역을 확인합니다.")
    @app_commands.describe(member="대상 유저")
    @app_commands.default_permissions(administrator=True)
    async def get_user_log_cmd(self, interaction: discord.Interaction, member: discord.Member):
        await interaction.response.defer(ephemeral=True)
        result, total_count = await get_log(member.id)
        if not result:
            await interaction.followup.send(
                view=info_view(f"**{escape_markdown(member.display_name)}**님의 구매 내역이 없습니다."),
                ephemeral=True,
            )
            return
        pview = purchases_view(member.id, member.display_name, result, total_count)
        pview.message = await interaction.followup.send(view=pview, ephemeral=True)

    @app_commands.command(name="상품별_이력조회", description="상품별 구매 내역을 확인합니다.")
    @app_commands.describe(name="조회할 상품")
    @app_commands.autocomplete(name=product_name_autocomplete)
    @app_commands.default_permissions(administrator=True)
    async def get_product_log_cmd(self, interaction: discord.Interaction, name: str):
        await interaction.response.defer(ephemeral=True)
        result, total_count = await get_product_log(name)
        if not result:
            await interaction.followup.send(
                view=info_view(f"**{escape_markdown(name)}**의 구매 내역이 없습니다."),
                ephemeral=True,
            )
            return
        pview = buyers_view(name, result, total_count)
        pview.message = await interaction.followup.send(view=pview, ephemeral=True)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(LogSystem(bot))
