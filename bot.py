import asyncio
import logging
import random
import json
import os
from datetime import datetime, timedelta
from typing import List

from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from telethon import TelegramClient, errors
from telethon.sessions import StringSession

import aiosqlite

logging.basicConfig(level=logging.INFO)

# ===== КОНФИГ =====
TOKEN = "8879180931:AAFg-Y4D-SGItq4kvEKOosP_yMK8xMfrF3w"
API_ID = 23240710
API_HASH = "82e7937e024576912272fd27ada8a786"
ADMIN = 7849560608
CHANNEL = "@legitrassilka"

# ===== ПРОКСИ =====
PROXY = ('socks5', '202.62.42.92', 1080)  # SOCKS5 прокси

# ===== БОТ =====
bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# ===== СОСТОЯНИЯ =====
class State(StatesGroup):
    phone = State()
    code = State()
    password = State()
    groups = State()
    msg = State()
    confirm = State()

# ===== БАЗА =====
async def db():
    return aiosqlite.connect("bot.db")

async def init_db():
    async with await db() as conn:
        await conn.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INT PRIMARY KEY, pro BOOL, expires TEXT)""")
        await conn.execute("""CREATE TABLE IF NOT EXISTS accounts (
            id INT PRIMARY KEY AUTOINCREMENT, user_id INT, phone TEXT,
            session TEXT, active BOOL DEFAULT 1, sent INT DEFAULT 0)""")
        await conn.execute("""CREATE TABLE IF NOT EXISTS groups (
            id INT PRIMARY KEY AUTOINCREMENT, user_id INT, acc_id INT,
            group_id TEXT, title TEXT)""")
        await conn.execute("""CREATE TABLE IF NOT EXISTS stats (
            id INT PRIMARY KEY AUTOINCREMENT, user_id INT, acc_id INT,
            group_id TEXT, ok BOOL, error TEXT, time DATETIME DEFAULT CURRENT_TIMESTAMP)""")
        await conn.commit()

# ===== ПОМОЩНИКИ =====
async def get_accs(user_id):
    async with await db() as conn:
        cur = await conn.execute("SELECT * FROM accounts WHERE user_id=? AND active=1", (user_id,))
        return [dict(row) for row in await cur.fetchall()]

async def get_groups(user_id):
    async with await db() as conn:
        cur = await conn.execute("SELECT * FROM groups WHERE user_id=?", (user_id,))
        return [dict(row) for row in await cur.fetchall()]

async def is_pro(user_id):
    async with await db() as conn:
        cur = await conn.execute("SELECT pro, expires FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        if not row: return False
        if row[1] and datetime.fromisoformat(row[1]) < datetime.now(): return False
        return bool(row[0])

async def limit(user_id):
    return 10 if await is_pro(user_id) else 1

def save_session(phone, session):
    try:
        with open("sessions.json") as f: data = json.load(f)
    except:
        data = {}
    data[phone] = session
    with open("sessions.json", "w") as f: json.dump(data, f)

def client(session=None):
    if session:
        return TelegramClient(StringSession(session), API_ID, API_HASH, proxy=PROXY)
    return TelegramClient(StringSession(), API_ID, API_HASH, proxy=PROXY)

async def check_sub(user_id):
    try:
        m = await bot.get_chat_member(CHANNEL, user_id)
        return m.status in ["member", "administrator", "creator"]
    except:
        return False

# ===== КЛАВИАТУРЫ =====
def main_kb():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="📤 Рассылка", callback_data="mail"))
    b.row(InlineKeyboardButton(text="📱 Аккаунты", callback_data="accs"))
    b.row(InlineKeyboardButton(text="📋 Группы", callback_data="groups"))
    b.row(InlineKeyboardButton(text="⭐ PRO", callback_data="pro"))
    return b.as_markup()

def back_kb():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🔙 Назад", callback_data="menu"))
    return b.as_markup()

def sub_kb():
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="📢 Подписаться", url=f"https://t.me/{CHANNEL.replace('@','')}"))
    b.row(InlineKeyboardButton(text="✅ Проверить", callback_data="check"))
    return b.as_markup()

async def need_sub(event):
    if not await check_sub(event.from_user.id):
        msg = event.message if hasattr(event, 'message') else event
        await msg.edit_text(f"❌ Подпишитесь на {CHANNEL}", reply_markup=sub_kb())
        return False
    return True

# ===== КОМАНДЫ =====
@dp.message(Command("start"))
async def start(msg: Message, state: FSMContext):
    await state.clear()
    async with await db() as conn:
        await conn.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (msg.from_user.id,))
        await conn.commit()
    if not await check_sub(msg.from_user.id):
        await msg.answer(f"❌ Подпишитесь на {CHANNEL}", reply_markup=sub_kb())
        return
    await msg.answer("👋 Привет!", reply_markup=main_kb())

@dp.callback_query(F.data == "check")
async def check(call: types.CallbackQuery):
    if await check_sub(call.from_user.id):
        await call.message.edit_text("✅ Готово!", reply_markup=main_kb())
        await call.answer()
    else:
        await call.answer("❌ Подпишитесь!", True)

@dp.message(Command("givepro"))
async def givepro(msg: Message):
    if msg.from_user.id != ADMIN:
        await msg.answer("❌ Нет доступа")
        return
    try:
        uid = int(msg.text.split()[1])
        async with await db() as conn:
            await conn.execute("UPDATE users SET pro=1, expires=? WHERE user_id=?",
                             ((datetime.now() + timedelta(days=30)).isoformat(), uid))
            await conn.commit()
        await msg.answer(f"✅ PRO выдан {uid}")
        await bot.send_message(uid, "🎉 У вас PRO на 30 дней!")
    except:
        await msg.answer("❌ /givepro ID")

@dp.callback_query(F.data == "menu")
async def menu(call: types.CallbackQuery, state: FSMContext):
    await state.clear()
    if not await need_sub(call): return
    await call.message.edit_text("👋 Выберите:", reply_markup=main_kb())
    await call.answer()

# ===== АККАУНТЫ =====
@dp.callback_query(F.data == "accs")
async def accs(call: types.CallbackQuery):
    if not await need_sub(call): return
    accs = await get_accs(call.from_user.id)
    lim = await limit(call.from_user.id)
    text = f"📱 Аккаунты ({len(accs)}/{lim})\n\n" + ("\n".join([f"📞 {a['phone']} (сегодня: {a['sent']})" for a in accs]) or "Нет аккаунтов")
    b = InlineKeyboardBuilder()
    if len(accs) < lim:
        b.row(InlineKeyboardButton(text="➕ Добавить", callback_data="add"))
    if accs:
        b.row(InlineKeyboardButton(text="❌ Удалить", callback_data="del"))
    b.row(InlineKeyboardButton(text="🔙 Назад", callback_data="menu"))
    await call.message.edit_text(text, reply_markup=b.as_markup())
    await call.answer()

@dp.callback_query(F.data == "add")
async def add(call: types.CallbackQuery, state: FSMContext):
    if not await need_sub(call): return
    if len(await get_accs(call.from_user.id)) >= await limit(call.from_user.id):
        await call.answer("❌ Лимит!", True)
        return
    await call.message.edit_text("📞 Номер (+79001234567):", reply_markup=back_kb())
    await state.set_state(State.phone)
    await call.answer()

@dp.message(State.phone)
async def phone(msg: Message, state: FSMContext):
    phone = msg.text.strip()
    if not phone.startswith('+') or not phone[1:].isdigit():
        await msg.answer("❌ Неверно")
        return
    await state.update_data(phone=phone)
    try:
        cl = client()
        await cl.connect()
        await cl.send_code_request(phone)
        await state.update_data(client=cl)
        await msg.answer("📨 Введите код:", reply_markup=back_kb())
        await state.set_state(State.code)
    except Exception as e:
        await msg.answer(f"❌ {str(e)}", reply_markup=back_kb())
        await state.clear()

@dp.message(State.code)
async def code(msg: Message, state: FSMContext):
    data = await state.get_data()
    cl = data.get('client')
    phone = data.get('phone')
    if not cl:
        await msg.answer("❌ Ошибка", reply_markup=back_kb())
        await state.clear()
        return
    try:
        await cl.sign_in(phone, msg.text.strip())
        session = cl.session.save()
        await cl.disconnect()
        async with await db() as conn:
            await conn.execute("INSERT INTO accounts (user_id, phone, session) VALUES (?, ?, ?)",
                             (msg.from_user.id, phone, session))
            await conn.commit()
        save_session(phone, session)
        await msg.answer(f"✅ {phone} добавлен!", reply_markup=main_kb())
        await state.clear()
    except errors.SessionPasswordNeededError:
        await msg.answer("🔐 Пароль 2FA:", reply_markup=back_kb())
        await state.set_state(State.password)
    except Exception as e:
        await msg.answer(f"❌ {str(e)}", reply_markup=back_kb())
        await state.clear()

@dp.message(State.password)
async def password(msg: Message, state: FSMContext):
    data = await state.get_data()
    cl = data.get('client')
    phone = data.get('phone')
    if not cl:
        await msg.answer("❌ Ошибка", reply_markup=back_kb())
        await state.clear()
        return
    try:
        await cl.sign_in(password=msg.text.strip())
        session = cl.session.save()
        await cl.disconnect()
        async with await db() as conn:
            await conn.execute("INSERT INTO accounts (user_id, phone, session) VALUES (?, ?, ?)",
                             (msg.from_user.id, phone, session))
            await conn.commit()
        save_session(phone, session)
        await msg.answer(f"✅ {phone} добавлен!", reply_markup=main_kb())
        await state.clear()
    except Exception as e:
        await msg.answer(f"❌ {str(e)}", reply_markup=back_kb())
        await state.clear()

@dp.callback_query(F.data == "del")
async def del_acc(call: types.CallbackQuery):
    if not await need_sub(call): return
    accs = await get_accs(call.from_user.id)
    if not accs:
        await call.answer("❌ Нет аккаунтов", True)
        return
    b = InlineKeyboardBuilder()
    for a in accs:
        b.row(InlineKeyboardButton(text=f"❌ {a['phone']}", callback_data=f"del_{a['id']}"))
    b.row(InlineKeyboardButton(text="🔙 Назад", callback_data="accs"))
    await call.message.edit_text("Выберите:", reply_markup=b.as_markup())
    await call.answer()

@dp.callback_query(F.data.startswith("del_"))
async def del_confirm(call: types.CallbackQuery):
    aid = int(call.data.split("_")[1])
    async with await db() as conn:
        await conn.execute("UPDATE accounts SET active=0 WHERE id=?", (aid,))
        await conn.commit()
    await call.answer("✅ Удален", True)
    await accs(call)

# ===== ГРУППЫ =====
@dp.callback_query(F.data == "groups")
async def groups(call: types.CallbackQuery):
    if not await need_sub(call): return
    groups = await get_groups(call.from_user.id)
    if not groups:
        await call.message.edit_text("📋 Нет групп", reply_markup=main_kb())
        await call.answer()
        return
    text = f"📋 Группы ({len(groups)}):\n\n" + "\n".join([f"• {g['title']}" for g in groups[:20]])
    if len(groups) > 20: text += f"\n... и еще {len(groups)-20}"
    await call.message.edit_text(text, reply_markup=main_kb())
    await call.answer()

# ===== РАССЫЛКА =====
@dp.callback_query(F.data == "mail")
async def mail(call: types.CallbackQuery, state: FSMContext):
    if not await need_sub(call): return
    if not await get_accs(call.from_user.id):
        await call.answer("❌ Добавьте аккаунт", True)
        return
    
    await call.message.edit_text("🔄 Обновление групп...")
    accs = await get_accs(call.from_user.id)
    total = 0
    for a in accs:
        try:
            cl = client(a['session'])
            await cl.connect()
            dialogs = await cl.get_dialogs()
            async with await db() as conn:
                for d in dialogs:
                    if d.is_group or d.is_channel:
                        await conn.execute("INSERT OR REPLACE INTO groups (user_id, acc_id, group_id, title) VALUES (?, ?, ?, ?)",
                                         (call.from_user.id, a['id'], str(d.id), d.title or "Без названия"))
                        total += 1
                await conn.commit()
            await cl.disconnect()
        except Exception as e:
            logging.error(e)
    
    groups = await get_groups(call.from_user.id)
    if not groups:
        await call.message.edit_text("❌ Группы не найдены", reply_markup=main_kb())
        await call.answer()
        return
    
    await state.update_data(selected=[])
    b = InlineKeyboardBuilder()
    for g in groups:
        b.row(InlineKeyboardButton(text=f"⬜ {g['title']}", callback_data=f"sel_{g['id']}"))
    b.row(InlineKeyboardButton(text="✅ Готово", callback_data="done"))
    b.row(InlineKeyboardButton(text="🔙 Назад", callback_data="menu"))
    await call.message.edit_text(f"✅ Обновлено {total} групп\n\nВыберите группы:", reply_markup=b.as_markup())
    await state.set_state(State.groups)
    await call.answer()

@dp.callback_query(F.data.startswith("sel_"), State.groups)
async def sel(call: types.CallbackQuery, state: FSMContext):
    gid = int(call.data.split("_")[1])
    data = await state.get_data()
    sel = data.get('selected', [])
    sel = [g for g in sel if g != gid] if gid in sel else sel + [gid]
    await state.update_data(selected=sel)
    groups = await get_groups(call.from_user.id)
    b = InlineKeyboardBuilder()
    for g in groups:
        check = "✅" if g['id'] in sel else "⬜"
        b.row(InlineKeyboardButton(text=f"{check} {g['title']}", callback_data=f"sel_{g['id']}"))
    b.row(InlineKeyboardButton(text="✅ Готово", callback_data="done"))
    b.row(InlineKeyboardButton(text="🔙 Назад", callback_data="menu"))
    await call.message.edit_text(f"Выбрано: {len(sel)}", reply_markup=b.as_markup())
    await call.answer()

@dp.callback_query(F.data == "done", State.groups)
async def done(call: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data.get('selected'):
        await call.answer("❌ Выберите группы", True)
        return
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="🟢 Обычный", callback_data="mode_norm"))
    b.row(InlineKeyboardButton(text="🛡️ Безопасный", callback_data="mode_safe"))
    b.row(InlineKeyboardButton(text="🔙 Назад", callback_data="menu"))
    await call.message.edit_text("Выберите режим:", reply_markup=b.as_markup())
    await state.set_state(State.msg)
    await call.answer()

@dp.callback_query(F.data.startswith("mode_"), State.msg)
async def mode(call: types.CallbackQuery, state: FSMContext):
    await state.update_data(mode=call.data.split("_")[1])
    await call.message.edit_text("✏️ Введите текст:", reply_markup=back_kb())
    await state.set_state(State.confirm)
    await call.answer()

@dp.message(State.confirm)
async def text(msg: Message, state: FSMContext):
    await state.update_data(text=msg.text)
    data = await state.get_data()
    text = data.get('text', '')
    if not await is_pro(msg.from_user.id):
        text += "\n\n~~~~~~~~~~~~~~~~~~~~~~~\n🔥Free рассылка @legitrasilkabot"
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="✅ Отправить", callback_data="send"))
    b.row(InlineKeyboardButton(text="❌ Отмена", callback_data="menu"))
    await msg.answer(f"📝 Предпросмотр:\n\n{text[:300]}...\n\nГрупп: {len(data.get('selected', []))}\n{'🔒 FREE' if not await is_pro(msg.from_user.id) else '⭐ PRO'}",
                    reply_markup=b.as_markup())

@dp.callback_query(F.data == "send")
async def send(call: types.CallbackQuery, state: FSMContext):
    if not await need_sub(call): return
    await call.message.edit_text("🔄 Отправка...")
    data = await state.get_data()
    selected = data.get('selected', [])
    text = data.get('text', '')
    mode = data.get('mode', 'norm')
    if not await is_pro(call.from_user.id):
        text += "\n\n~~~~~~~~~~~~~~~~~~~~~~~\n🔥Free рассылка @legitrassilkabot"
    
    accs = await get_accs(call.from_user.id)
    groups = await get_groups(call.from_user.id)
    sel_groups = [g for g in groups if g['id'] in selected]
    delays = (20, 45) if mode == "norm" else (60, 120)
    ok = err = 0
    total = len(sel_groups) * len(accs)
    
    for a in accs:
        try:
            cl = client(a['session'])
            await cl.connect()
            for g in sel_groups:
                try:
                    entity = await cl.get_entity(int(g['group_id']))
                    await cl.send_message(entity, text)
                    ok += 1
                    async with await db() as conn:
                        await conn.execute("UPDATE accounts SET sent = sent + 1 WHERE id = ?", (a['id'],))
                        await conn.execute("INSERT INTO stats (user_id, acc_id, group_id, ok) VALUES (?, ?, ?, ?)",
                                         (call.from_user.id, a['id'], g['group_id'], 1))
                        await conn.commit()
                    await call.message.edit_text(f"📤 {ok+err}/{total}\n✅ {ok}\n❌ {err}")
                    await asyncio.sleep(random.randint(delays[0], delays[1]))
                except Exception as e:
                    err += 1
                    async with await db() as conn:
                        await conn.execute("INSERT INTO stats (user_id, acc_id, group_id, ok, error) VALUES (?, ?, ?, ?, ?)",
                                         (call.from_user.id, a['id'], g['group_id'], 0, str(e)[:200]))
                        await conn.commit()
            await cl.disconnect()
        except Exception as e:
            logging.error(e)
    
    await call.message.edit_text(f"✅ Готово!\n\nВсего: {total}\n✅ {ok}\n❌ {err}", reply_markup=main_kb())
    await state.clear()

# ===== PRO =====
@dp.callback_query(F.data == "pro")
async def pro(call: types.CallbackQuery):
    if not await need_sub(call): return
    if await is_pro(call.from_user.id):
        await call.message.edit_text("⭐ У вас PRO!\n\n• До 10 аккаунтов\n• Без водяного знака", reply_markup=main_kb())
    else:
        b = InlineKeyboardBuilder()
        b.row(InlineKeyboardButton(text="⭐ Купить PRO", callback_data="buy"))
        b.row(InlineKeyboardButton(text="🔙 Назад", callback_data="menu"))
        await call.message.edit_text("⭐ PRO подписка\n\nЦена: 100 Stars\n\nПереведите 100 Stars @bygtanI", reply_markup=b.as_markup())
    await call.answer()

@dp.callback_query(F.data == "buy")
async def buy(call: types.CallbackQuery):
    if await is_pro(call.from_user.id):
        await call.answer("⭐ У вас уже есть PRO!", True)
        return
    b = InlineKeyboardBuilder()
    b.row(InlineKeyboardButton(text="✅ Отправил", callback_data="gift"))
    b.row(InlineKeyboardButton(text="🔙 Назад", callback_data="menu"))
    await call.message.edit_text("Отправьте 100 Stars @bygtanI", reply_markup=b.as_markup())
    await call.answer()

@dp.callback_query(F.data == "gift")
async def gift(call: types.CallbackQuery):
    await bot.send_message(ADMIN, f"🔔 {call.from_user.id} отправил Stars!\n/givepro {call.from_user.id}")
    await call.message.edit_text("✅ Ожидайте", reply_markup=main_kb())
    await call.answer()

# ===== ЗАПУСК =====
async def main():
    await init_db()
    logging.info("Bot started")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())