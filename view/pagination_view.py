from functools import partial

import discord
from discord.utils import escape_markdown

from repository.log_repository import PAGE_SIZE, get_log, get_product_log
from utils.views import ExpiringLayoutView


class PaginationView(ExpiringLayoutView):
    """목록 화면. fetch(page=)는 그 페이지의 행과 전체 건수를, line은 행 하나의 표시 문구를 반환"""

    def __init__(self, heading, fetch, line, rows, count, page=1):
        super().__init__(timeout=60)
        self.heading = heading
        self.fetch = fetch
        self.line = line
        self.page = page

        total_pages = max(1, (count + PAGE_SIZE - 1) // PAGE_SIZE)
        start = (page - 1) * PAGE_SIZE + 1
        lines = "\n".join(f"{i}. {line(row)}" for i, row in enumerate(rows, start=start))
        container = discord.ui.Container(accent_colour=discord.Colour.blurple())
        container.add_item(discord.ui.TextDisplay(
            f"## {heading}\n{lines}" + (f"\n-# {page} / {total_pages}" if total_pages > 1 else "")
        ))
        self.add_item(container)
        if total_pages == 1:
            return

        async def on_prev(interaction: discord.Interaction):
            await self._update(interaction, self.page - 1)

        async def on_next(interaction: discord.Interaction):
            await self._update(interaction, self.page + 1)

        prev_btn = discord.ui.Button(label="이전", style=discord.ButtonStyle.secondary, disabled=page <= 1)
        next_btn = discord.ui.Button(label="다음", style=discord.ButtonStyle.secondary, disabled=page >= total_pages)
        prev_btn.callback = on_prev
        next_btn.callback = on_next
        container.add_item(discord.ui.ActionRow(prev_btn, next_btn))

    async def _update(self, interaction: discord.Interaction, page: int):
        await interaction.response.defer()
        rows, count = await self.fetch(page=page)
        # 연달아 누른 다른 클릭이 이미 화면을 바꿈
        if self.is_finished():
            return
        new_view = PaginationView(self.heading, self.fetch, self.line, rows, count, page)
        new_view.message = self.message
        self.stop()
        await interaction.edit_original_response(view=new_view)


def purchases_view(user_id, owner_name, rows, count) -> PaginationView:
    return PaginationView(
        f"{escape_markdown(owner_name)}님의 구매 내역" if owner_name else "구매 내역",
        partial(get_log, user_id),
        lambda row: f"**{escape_markdown(row[0])}** `{row[1]}`",
        rows, count,
    )


def buyers_view(product_name, rows, count) -> PaginationView:
    return PaginationView(
        f"{escape_markdown(product_name)} 구매자 목록",
        partial(get_product_log, product_name),
        lambda row: escape_markdown(row[0]),
        rows, count,
    )
