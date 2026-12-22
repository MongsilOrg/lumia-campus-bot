from unittest.mock import AsyncMock, MagicMock

import discord
import httpx
import pytest

from commands import point_commands, product_commands, user_commands
from commands.log_commands import LogSystem
from commands.nick_change_commands import NickChangeSystem
from commands.point_commands import PointSystem
from commands.product_commands import ProductSystem
from commands.user_commands import UserSystem

COG = MagicMock()
CHANGES = [
    (PointSystem.add_point_cmd, "plus_point"),
    (PointSystem.remove_point_cmd, "minus_point"),
    (PointSystem.update_point_cmd, "update_point"),
]


@pytest.fixture(autouse=True)
def current_point(monkeypatch):
    monkeypatch.setattr(point_commands, "fetch_point", AsyncMock(return_value=50))


@pytest.mark.parametrize("command, func", CHANGES)
async def test_point_timeout_asks_to_check(interaction, member, monkeypatch, command, func):
    monkeypatch.setattr(point_commands, func, AsyncMock(side_effect=httpx.ReadTimeout("t")))
    await command.callback(COG, interaction, member, 10)
    assert "/포인트_조회로 반영 여부를" in interaction.last
    assert "다시 시도" not in interaction.last


@pytest.mark.parametrize("command, func", CHANGES)
async def test_point_send_failure_is_not_reported_as_change_failure(interaction, member, monkeypatch, command, func):
    monkeypatch.setattr(point_commands, func, AsyncMock(return_value=60))
    interaction.followup.send.side_effect = discord.HTTPException(MagicMock(status=500, reason=""), "")
    with pytest.raises(discord.HTTPException):
        await command.callback(COG, interaction, member, 10)
    assert interaction.followup.send.await_count == 1


@pytest.mark.parametrize("command, func", CHANGES[:2])
async def test_point_unregistered_user(interaction, member, monkeypatch, command, func):
    monkeypatch.setattr(point_commands, func, AsyncMock(return_value=None))
    await command.callback(COG, interaction, member, 10)
    assert "등록되지 않은 유저" in interaction.last
    assert "None" not in interaction.last


async def test_point_shortage(interaction, member, monkeypatch):
    monkeypatch.setattr(point_commands, "minus_point", AsyncMock(side_effect=Exception("{'code': '23514'}")))
    await PointSystem.remove_point_cmd.callback(COG, interaction, member, 10)
    assert "포인트가 부족합니다" in interaction.last


async def test_member_name_is_escaped(interaction, member, monkeypatch):
    monkeypatch.setattr(point_commands, "plus_point", AsyncMock(return_value=60))
    await PointSystem.add_point_cmd.callback(COG, interaction, member, 10)
    assert r"홍\*길동" in interaction.last


async def test_user_changes_are_logged(interaction, member, monkeypatch, caplog):
    caplog.set_level("INFO")
    monkeypatch.setattr(user_commands, "add_user", AsyncMock(return_value=3))
    monkeypatch.setattr(user_commands, "delete_user", AsyncMock(return_value=["홍길동", 70]))
    await UserSystem.add_user_cmd.callback(COG, interaction, member, None, 5)
    await UserSystem.delete_user_cmd.callback(COG, interaction, member)
    assert "[유저 등록] user=1 point=5P by=1" in caplog.text
    assert "[유저 삭제] user=1 잔여=70P by=1" in caplog.text


@pytest.mark.parametrize("name", ["", "  ", "가" * 101])
async def test_product_name_length(interaction, monkeypatch, name):
    add = AsyncMock()
    monkeypatch.setattr(product_commands, "add_product", add)
    await ProductSystem.add_product_cmd.callback(COG, interaction, name, 100, None)
    assert "100자 이하" in interaction.last
    add.assert_not_awaited()


async def test_product_limit(interaction, monkeypatch):
    add = AsyncMock()
    monkeypatch.setattr(product_commands, "add_product", add)
    full = [[str(i), 1, None] for i in range(product_commands.MAX_PRODUCTS)]
    monkeypatch.setattr(product_commands, "fetch_product", AsyncMock(return_value=full))
    await ProductSystem.add_product_cmd.callback(COG, interaction, "새 상품", 100, None)
    assert "까지 등록할 수 있습니다" in interaction.last
    add.assert_not_awaited()


def test_only_two_commands_are_open_to_members():
    cogs = (PointSystem, ProductSystem, UserSystem, LogSystem, NickChangeSystem)
    cmds = [c for cog in cogs for c in cog.__cog_app_commands__]
    open_cmds = {c.name for c in cmds if not (c.default_permissions and c.default_permissions.administrator)}
    assert open_cmds == {"포인트", "상품_구매"}
