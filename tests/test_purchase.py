import asyncio
from unittest.mock import AsyncMock, MagicMock

import discord
import httpx
import pytest

from commands import exchange
from commands.product_commands import ProductSystem
from repository import product_repository
from conftest import Interaction, button, text_of

PRODUCT = "프로필_아이콘"


@pytest.fixture
def rpc(monkeypatch):
    """buy_product RPC. 동시에 실행된 최대 개수를 peak에 남긴다."""
    state = MagicMock(running=0, peak=0, result="ABCD-1234")

    async def execute():
        state.running += 1
        state.peak = max(state.peak, state.running)
        await asyncio.sleep(0)
        state.running -= 1
        if isinstance(state.result, Exception):
            raise state.result
        return MagicMock(data=state.result)

    monkeypatch.setattr(product_repository, "supabase", MagicMock(rpc=lambda *_a: MagicMock(execute=execute)))
    monkeypatch.setattr(product_repository, "fetch_point", AsyncMock(return_value=900))
    return state


async def test_purchases_run_one_at_a_time(rpc):
    await asyncio.gather(
        *(product_repository.buy_product(i, PRODUCT) for i in range(5)),
        product_repository.extract_coupon_code(9, PRODUCT),
    )
    assert rpc.peak == 1


async def test_coupon_shown_when_balance_lookup_fails(rpc, member, monkeypatch):
    monkeypatch.setattr(product_repository, "fetch_point", AsyncMock(side_effect=httpx.ReadTimeout("t")))
    result = await product_repository.buy_product(1, PRODUCT)
    view, purchased = await exchange.purchase_result_view(member, PRODUCT, result)
    assert purchased
    assert "ABCD-1234" in text_of(view)
    assert "잔여 포인트" not in text_of(view)


async def test_timeout_asks_to_check_history_first(rpc, interaction, member):
    rpc.result = httpx.ReadTimeout("t")
    await exchange._handle_buy_confirm(interaction, member, PRODUCT)
    assert "구매 내역을 확인한 뒤" in interaction.last


@pytest.mark.parametrize("status", list(exchange._BUY_ERRORS))
async def test_rejected_purchase(member, status):
    view, purchased = await exchange.purchase_result_view(member, PRODUCT, [status, 10])
    assert not purchased
    assert text_of(view) == exchange._BUY_ERRORS[status]
    assert "/포인트" not in text_of(view)


async def test_already_bought_shows_existing_coupon(member, monkeypatch):
    monkeypatch.setattr(exchange, "fetch_user_coupon", AsyncMock(return_value="OLD-CODE"))
    view, purchased = await exchange.purchase_result_view(member, PRODUCT, [exchange._ALREADY_BOUGHT, 10])
    assert not purchased
    assert "OLD-CODE" in text_of(view)


async def test_unknown_result_is_not_logged(member, caplog):
    await exchange.purchase_result_view(member, PRODUCT, ["SECRET CODE 1", 10])
    assert "예상치 못한 RPC 결과" in caplog.text
    assert "SECRET" not in caplog.text


async def test_confirm_disabled_when_points_are_short(member):
    view = exchange._make_buy_confirm_view(member, [[PRODUCT, 100, None]], PRODUCT, 99, {PRODUCT: 1})
    assert button(view, "구매").disabled


async def test_extract_timeout_asks_to_check_history(rpc, interaction, monkeypatch):
    monkeypatch.setattr("commands.product_commands.fetch_product", AsyncMock(return_value=[[PRODUCT, 100, None]]))
    rpc.result = httpx.ReadTimeout("t")
    await ProductSystem.extract_coupon_code_cmd.callback(MagicMock(), interaction, PRODUCT)
    assert "/구매이력" in interaction.last
    assert "다시 시도" not in interaction.last


async def test_buy_from_dashboard(rpc, interaction, member, monkeypatch):
    monkeypatch.setattr(exchange, "fetch_point", AsyncMock(return_value=1000))
    monkeypatch.setattr(exchange, "fetch_products_with_stock", AsyncMock(
        return_value=([[PRODUCT, 100, None], ["품절 상품", 100, None]], {PRODUCT: 3, "품절 상품": 0})))
    await exchange._handle_buy_start(interaction)
    select = next(i for i in interaction.sent[-1].walk_children() if isinstance(i, discord.ui.Select))
    assert [o.value for o in select.options] == [PRODUCT]

    select._values = [PRODUCT]
    pick = Interaction(member)
    await select.callback(pick)
    assert "구매 후 900P" in pick.last

    back = Interaction(member)
    await button(pick.sent[-1], "다른 상품").callback(back)
    assert back.last.startswith("## 상품 구매")

    confirm = Interaction(member)
    await button(pick.sent[-1], "구매").callback(confirm)
    assert "ABCD-1234" in confirm.last


@pytest.mark.parametrize("stock, text", [
    ({PRODUCT: 3}, "구매 후 900P"), ({PRODUCT: 0}, "재고가 없습니다."), (None, "상품을 찾을 수 없습니다."),
])
async def test_buy_command_confirms_first(rpc, interaction, monkeypatch, stock, text):
    products = [] if stock is None else [[PRODUCT, 100, None]]
    monkeypatch.setattr(exchange, "fetch_point", AsyncMock(return_value=1000))
    monkeypatch.setattr(exchange, "fetch_products_with_stock", AsyncMock(return_value=(products, stock or {})))
    monkeypatch.setattr(exchange, "fetch_user_coupon", AsyncMock(return_value=None))
    await ProductSystem.buy_product_cmd.callback(MagicMock(), interaction, PRODUCT)
    assert text in interaction.last
    assert rpc.peak == 0


async def test_buy_command_shows_coupon_of_sold_out_product(rpc, interaction, monkeypatch):
    monkeypatch.setattr(exchange, "fetch_point", AsyncMock(return_value=0))
    monkeypatch.setattr(exchange, "fetch_products_with_stock", AsyncMock(return_value=([[PRODUCT, 100, None]], {PRODUCT: 0})))
    monkeypatch.setattr(exchange, "fetch_user_coupon", AsyncMock(return_value="OLD-CODE"))
    await ProductSystem.buy_product_cmd.callback(MagicMock(), interaction, PRODUCT)
    assert "OLD-CODE" in interaction.last
    assert rpc.peak == 0


async def test_purchase_history_lists_rows(interaction, monkeypatch):
    monkeypatch.setattr(exchange, "get_log", AsyncMock(return_value=([["아이콘_1", "CODE"]], 1)))
    await exchange._handle_my_purchases(interaction)
    assert interaction.last == "## 구매 내역\n1. **아이콘\\_1** `CODE`"
