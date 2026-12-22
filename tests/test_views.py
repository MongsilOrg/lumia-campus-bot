import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import discord
import httpx
import pytest

import main
from commands import exchange
from commands.product_commands import MAX_PRODUCTS
from conftest import button, text_of
from utils.views import ExpiringLayoutView
from view import pagination_view
from view.pagination_view import buyers_view, purchases_view


@pytest.fixture
def manager(monkeypatch):
    monkeypatch.setattr(exchange, "get_config", lambda: MagicMock(DASHBOARD_CHANNEL_ID=1))
    fetch = AsyncMock(return_value=([["아이콘", 100, None]], {"아이콘": 3}))
    monkeypatch.setattr(exchange, "fetch_products_with_stock", fetch)
    bot = MagicMock()
    bot.get_channel.return_value = MagicMock(spec=discord.TextChannel)
    m = exchange._DashboardManager(bot)
    m._post = AsyncMock()
    m.fetch = fetch
    return m


async def test_page_moves_from_shown_page(interaction, monkeypatch):
    get_log = AsyncMock(return_value=([["아이콘", "CODE"]], 60))
    monkeypatch.setattr(pagination_view, "get_log", get_log)
    view = purchases_view(1, "이름", [["아이콘", "CODE"]], 60)
    await button(view, "다음").callback(interaction)
    interaction.response.defer.assert_awaited_once()
    assert get_log.await_args.kwargs["page"] == 2
    assert "페이지 2 / 3" in interaction.last


async def test_double_click_moves_one_page(interaction, monkeypatch):
    async def get_log(*_args, **_kwargs):
        await asyncio.sleep(0)
        return [["아이콘", "CODE"]], 60

    monkeypatch.setattr(pagination_view, "get_log", get_log)
    item = button(purchases_view(1, "이름", [["아이콘", "CODE"]], 60), "다음")
    await asyncio.gather(item.callback(interaction), item.callback(interaction))
    assert len(interaction.sent) == 1


async def test_failed_page_move_keeps_page(interaction, monkeypatch):
    monkeypatch.setattr(pagination_view, "get_product_log", AsyncMock(side_effect=httpx.ReadTimeout("t")))
    view = buyers_view("아이콘", [["이름"]], 60)
    item = button(view, "다음")
    for _ in range(2):
        with pytest.raises(httpx.ReadTimeout):
            await item.callback(interaction)
    assert pagination_view.get_product_log.await_args.kwargs["page"] == 2
    assert not view.is_finished()


@pytest.mark.parametrize("make", [exchange.DashboardView, ExpiringLayoutView])
async def test_view_error_is_shown(interaction, make):
    await make().on_error(interaction, RuntimeError("x"), discord.ui.Button(label="구매하기"))
    assert "처리 중 오류가 발생했습니다" in interaction.last


async def test_dashboard_fits_component_limit():
    products = [[f"상품_{i}", 100, "https://example.com/i.png"] for i in range(MAX_PRODUCTS)]
    view = exchange.DashboardView(products, {"상품_0": 1})
    assert view.total_children_count <= 40
    assert r"상품\_0" in text_of(view)
    assert view.is_persistent()
    assert button(view, "상품 구매")


async def test_watch_edits_only_when_stock_changes(manager):
    await manager.watch_products.coro(manager)
    await manager.watch_products.coro(manager)
    assert manager._post.await_count == 1
    manager.fetch.return_value = ([["아이콘", 100, None]], {"아이콘": 2})
    await manager.watch_products.coro(manager)
    assert manager._post.await_count == 2


async def test_watch_retries_failed_edit(manager, caplog):
    manager._post.side_effect = [discord.DiscordException("x"), discord.DiscordException("x"), None]
    for _ in range(4):
        await manager.watch_products.coro(manager)
    assert manager._post.await_count == 3
    assert [r.levelname for r in caplog.records if "갱신 실패" in r.message] == ["ERROR", "WARNING"]


async def test_watch_reports_outage_once(manager, caplog):
    manager.fetch.side_effect = httpx.ConnectError("t")
    for _ in range(6):
        await manager.watch_products.coro(manager)
    errors = [r for r in caplog.records if r.levelname == "ERROR"]
    assert len(errors) == 1
    # 예외가 붙으면 Sentry 필터가 일시적 네트워크 오류로 보고 버림
    assert not errors[0].exc_info
    manager.fetch.side_effect = None
    await manager.watch_products.coro(manager)
    assert manager._failures == 0


async def test_missing_dashboard_message_is_recreated(tmp_path, monkeypatch):
    path = tmp_path / "dashboard_message.json"
    path.write_text('{"message_id": 5}')
    monkeypatch.setattr(exchange, "_DASHBOARD_ID_PATH", path)

    async def history(**_kwargs):
        return
        yield

    channel = MagicMock(history=history, send=AsyncMock(return_value=MagicMock(id=7)))
    channel.get_partial_message.return_value.edit = AsyncMock(
        side_effect=discord.NotFound(MagicMock(status=404, reason=""), "")
    )
    await exchange._DashboardManager(MagicMock())._post(channel, exchange.DashboardView())
    assert json.loads(path.read_text()) == {"message_id": 7}


async def test_bot_setup(monkeypatch):
    bot = main.LumiaBot(1)
    monkeypatch.setattr(main, "init_supabase", AsyncMock())
    bot.tree.sync = AsyncMock(side_effect=discord.HTTPException(MagicMock(status=500, reason=""), ""))
    await bot.setup_hook()
    assert len(bot.tree.get_commands(guild=discord.Object(1))) == 16
    assert [type(v).__name__ for v in bot.persistent_views] == ["DashboardView"]
    assert bot.help_command is None
    assert bot.allowed_mentions.to_dict() == discord.AllowedMentions.none().to_dict()


async def test_send_failure_message(interaction):
    error = discord.HTTPException(MagicMock(status=500, reason=""), "")
    await main.on_app_command_error(interaction, discord.app_commands.CommandInvokeError(MagicMock(), error))
    await ExpiringLayoutView().on_error(interaction, error, discord.ui.Button(label="구매하기"))
    assert ["요청이 처리됐는지 확인한 뒤" in text_of(v) for v in interaction.sent] == [True, True]
