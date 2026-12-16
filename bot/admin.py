from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from core import config as cfg
from core.config import settings
from services import ai as ai_svc
from services.prices import td_pool

router = Router()

CB = "rfs"


class AdminStates(StatesGroup):
    td_key = State()
    ds_key = State()


def is_admin(user_id: int) -> bool:
    admins = settings.admin_ids
    return bool(admins) and user_id in admins


def admin_kb():
    b = InlineKeyboardBuilder()
    b.button(text="➕ Tambah Twelve Data Key", callback_data=f"{CB}:adm:addtd")
    b.button(text="➕ Tambah DeepSeek Key", callback_data=f"{CB}:adm:addds")
    b.button(text="📊 Status Key", callback_data=f"{CB}:adm:status")
    b.button(text="🏠 Menu", callback_data=f"{CB}:menu")
    b.adjust(1)
    return b.as_markup()


@router.message(Command("admin"))
async def cmd_admin(msg: Message, state: FSMContext) -> None:
    if not is_admin(msg.from_user.id):
        await msg.answer("⛔ Khusus admin.")
        return
    await state.clear()
    await msg.answer("🛠 <b>Admin Panel</b>", reply_markup=admin_kb())


@router.callback_query(F.data == "rfs:adm:addtd")
async def cb_addtd(cb: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("⛔", show_alert=True)
        return
    await state.set_state(AdminStates.td_key)
    await cb.message.answer("Kirim Twelve Data API key (boleh banyak dipisah koma / baris baru).")
    await cb.answer()


@router.callback_query(F.data == "rfs:adm:addds")
async def cb_addds(cb: CallbackQuery, state: FSMContext) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("⛔", show_alert=True)
        return
    await state.set_state(AdminStates.ds_key)
    await cb.message.answer("Kirim DeepSeek API key (boleh banyak dipisah koma / baris baru).")
    await cb.answer()


def _parse_keys(text: str) -> list[str]:
    parts: list[str] = []
    for chunk in text.replace("\n", ",").split(","):
        k = chunk.strip()
        if k:
            parts.append(k)
    return parts


@router.message(AdminStates.td_key)
async def msg_td_key(msg: Message, state: FSMContext) -> None:
    await state.clear()
    keys = _parse_keys(msg.text or "")
    if not keys:
        await msg.answer("⚠️ Tidak ada key valid.")
        return
    existing = list(cfg.current_raw().get("twelvedata", {}).get("api_keys", []))
    merged = existing + [k for k in keys if k not in existing]
    cfg.update_key_section("twelvedata", "api_keys", merged)
    await td_pool.set_keys(merged)
    try:
        await msg.delete()
    except Exception:
        pass
    await msg.answer(f"✅ {len(keys)} Twelve Data key ditambahkan. Total: {len(merged)}.")


@router.message(AdminStates.ds_key)
async def msg_ds_key(msg: Message, state: FSMContext) -> None:
    await state.clear()
    keys = _parse_keys(msg.text or "")
    if not keys:
        await msg.answer("⚠️ Tidak ada key valid.")
        return
    existing = list(cfg.current_raw().get("deepseek", {}).get("api_keys", []))
    merged = existing + [k for k in keys if k not in existing]
    cfg.update_key_section("deepseek", "api_keys", merged)
    await ai_svc.ai_pool.set_keys(merged)
    try:
        await msg.delete()
    except Exception:
        pass
    await msg.answer(f"✅ {len(keys)} DeepSeek key ditambahkan. Total: {len(merged)}.")


@router.callback_query(F.data == "rfs:adm:status")
async def cb_status(cb: CallbackQuery) -> None:
    if not is_admin(cb.from_user.id):
        await cb.answer("⛔", show_alert=True)
        return
    td = td_pool.stats()
    ds = ai_svc.ai_pool.stats()

    def fmt(rows):
        if not rows:
            return "  (kosong)"
        return "\n".join(
            f"  {'🟢' if r['available'] else '🔴'} {r['key']} · calls {r['calls']} · err {r['errors']}"
            for r in rows
        )

    text = (
        f"📊 <b>Status Key</b>\n\n"
        f"<b>Twelve Data</b> ({td_pool.size})\n{fmt(td)}\n\n"
        f"<b>DeepSeek</b> ({ai_svc.ai_pool.size})\n{fmt(ds)}"
    )
    await cb.message.edit_text(text, reply_markup=admin_kb())
    await cb.answer()
