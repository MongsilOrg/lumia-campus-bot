import logging

import discord

log = logging.getLogger("lumia-campus-bot.views")


def view(text: str, colour: discord.Colour) -> discord.ui.LayoutView:
    v = discord.ui.LayoutView()
    container = discord.ui.Container(accent_colour=colour)
    container.add_item(discord.ui.TextDisplay(text))
    v.add_item(container)
    return v


def error_view(text: str) -> discord.ui.LayoutView:
    return view(text, discord.Colour.red())


def success_view(text: str) -> discord.ui.LayoutView:
    return view(text, discord.Colour.green())


def warn_view(text: str) -> discord.ui.LayoutView:
    return view(text, discord.Colour.yellow())


def info_view(text: str) -> discord.ui.LayoutView:
    return view(text, discord.Colour.blue())


def loading_view(text: str) -> discord.ui.LayoutView:
    return view(text, discord.Colour.light_grey())


async def send_error(interaction: discord.Interaction, error: Exception) -> None:
    if isinstance(getattr(error, "original", error), discord.HTTPException):
        # 처리는 끝나고 결과 전송만 실패했을 수 있음
        text = "결과를 표시하지 못했습니다.\n요청이 처리됐는지 확인한 뒤 다시 시도해주세요."
    else:
        text = "처리 중 오류가 발생했습니다.\n다시 시도해주세요."
    v = error_view(text)
    try:
        if interaction.response.is_done():
            await interaction.followup.send(view=v, ephemeral=True)
        else:
            await interaction.response.send_message(view=v, ephemeral=True)
    except discord.HTTPException:
        pass


class SafeLayoutView(discord.ui.LayoutView):
    """버튼이나 선택 메뉴 처리 중 예외가 나면 누른 사람에게 알리는 LayoutView."""

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        name = getattr(item, "label", None) or getattr(item, "placeholder", None) or type(item).__name__
        log.error("[화면] %s 처리 실패: user=%s", name, interaction.user.id, exc_info=error)
        await send_error(interaction, error)


class ExpiringLayoutView(SafeLayoutView):
    """시간이 지나면 버튼을 비활성화하는 LayoutView. 보낸 뒤 message 지정 필요."""

    message: discord.Message | discord.WebhookMessage | None = None

    async def on_timeout(self) -> None:
        for item in self.walk_children():
            if hasattr(item, "disabled"):
                item.disabled = True
        if self.message is None:
            return
        try:
            await self.message.edit(view=self)
        except discord.HTTPException:
            pass


def pt(value) -> str:
    """포인트를 3,000P처럼 자릿점을 넣어 표시"""
    return f"{value:,}P" if isinstance(value, int) else f"{value}P"
