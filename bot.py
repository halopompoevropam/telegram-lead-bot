"""
Демонстрационный Telegram-бот для приёма заявок.

Стек: Python 3.10+, aiogram 3.x (FSM, роутеры, inline-кнопки).
Установка зависимостей:  pip install "aiogram>=3.7,<4"
Запуск:                  python bot.py
"""

import asyncio
import html
import logging

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

# ---------------------------------------------------------------------------
# НАСТРОЙКИ
# Подставьте свои значения перед запуском:
#   BOT_TOKEN — токен, полученный у @BotFather
#   ADMIN_ID  — числовой Telegram ID администратора (узнать можно у @userinfobot).
#               Администратор должен хотя бы раз нажать /start у бота,
#               иначе Telegram не разрешит боту писать ему первым.
# ---------------------------------------------------------------------------
BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"
ADMIN_ID = 123456789  # <-- замените на свой Telegram ID

# Ограничения длины ответов (защита от слишком длинных сообщений)
MAX_ANSWER_LENGTH = 500

router = Router()


# ---------------------------------------------------------------------------
# FSM: шаги заполнения заявки
# ---------------------------------------------------------------------------
class RequestForm(StatesGroup):
    name = State()  # Шаг 1: имя
    task = State()  # Шаг 2: задача или услуга
    budget = State()  # Шаг 3: бюджет или сроки
    contact = State()  # Шаг 4: контакт для связи


# ---------------------------------------------------------------------------
# Клавиатуры
# ---------------------------------------------------------------------------
def new_request_keyboard() -> InlineKeyboardMarkup:
    """Кнопка «Оставить еще одну заявку» под сводкой."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📝 Оставить еще одну заявку", callback_data="new_request"
                )
            ]
        ]
    )


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------
def esc(text: str) -> str:
    """Экранируем пользовательский текст, чтобы он не ломал HTML-разметку."""
    return html.escape(text.strip())


def build_summary(data: dict) -> str:
    """Сводка заявки для пользователя."""
    return (
        "✅ <b>Ваша заявка принята!</b>\n\n"
        f"👤 <b>Имя:</b> {esc(data['name'])}\n"
        f"🛠 <b>Задача / услуга:</b> {esc(data['task'])}\n"
        f"💰 <b>Бюджет / сроки:</b> {esc(data['budget'])}\n"
        f"📞 <b>Контакт:</b> {esc(data['contact'])}\n\n"
        "Мы свяжемся с вами в ближайшее время. Спасибо!"
    )


def build_admin_message(data: dict, message: Message) -> str:
    """Оформленное сообщение с заявкой для администратора."""
    user = message.from_user
    username = f"@{user.username}" if user.username else "нет username"
    # Ссылка на профиль работает даже если у пользователя нет username
    profile_link = f'<a href="tg://user?id={user.id}">{esc(user.full_name)}</a>'
    return (
        "🔔 <b>Новая заявка!</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"👤 <b>Имя:</b> {esc(data['name'])}\n"
        f"🛠 <b>Задача / услуга:</b> {esc(data['task'])}\n"
        f"💰 <b>Бюджет / сроки:</b> {esc(data['budget'])}\n"
        f"📞 <b>Контакт:</b> {esc(data['contact'])}\n"
        "━━━━━━━━━━━━━━━\n"
        f"🆔 <b>Telegram:</b> {profile_link} ({esc(username)}), ID <code>{user.id}</code>"
    )


async def start_form(bot: Bot, chat_id: int, state: FSMContext) -> None:
    """Сбрасывает старые данные и задаёт первый вопрос."""
    await state.clear()
    await state.set_state(RequestForm.name)
    await bot.send_message(chat_id, "1/4 — Как к вам обращаться?")


# ---------------------------------------------------------------------------
# Команды /start и /cancel
# ---------------------------------------------------------------------------
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, bot: Bot) -> None:
    """Приветствие и запуск анкеты."""
    await message.answer(
        f"Здравствуйте, {esc(message.from_user.first_name)}! 👋\n\n"
        "Я бот для приёма заявок. Задам 4 коротких вопроса — "
        "это займёт не больше минуты.\n"
        "Отменить заполнение можно в любой момент командой /cancel."
    )
    await start_form(bot, message.chat.id, state)


@router.message(Command("cancel"), StateFilter("*"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    """Отмена заполнения на любом шаге."""
    if await state.get_state() is None:
        await message.answer(
            "Сейчас нет активной заявки, которую можно отменить. Чтобы начать, нажмите /start."
        )
        return
    await state.clear()
    await message.answer(
        "❌ Заполнение заявки отменено. Введённые данные удалены.\n"
        "Чтобы начать заново, отправьте /start."
    )


# ---------------------------------------------------------------------------
# Шаги анкеты (каждый обработчик принимает только текст)
# ---------------------------------------------------------------------------
@router.message(RequestForm.name, F.text)
async def process_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not 2 <= len(name) <= 64:
        await message.answer("Пожалуйста, укажите имя длиной от 2 до 64 символов.")
        return
    await state.update_data(name=name)
    await state.set_state(RequestForm.task)
    await message.answer(
        "2/4 — Какая задача или услуга вам нужна? Опишите в нескольких словах."
    )


@router.message(RequestForm.task, F.text)
async def process_task(message: Message, state: FSMContext) -> None:
    task = message.text.strip()
    if not 3 <= len(task) <= MAX_ANSWER_LENGTH:
        await message.answer(
            f"Опишите задачу, пожалуйста, текстом от 3 до {MAX_ANSWER_LENGTH} символов."
        )
        return
    await state.update_data(task=task)
    await state.set_state(RequestForm.budget)
    await message.answer("3/4 — Каков примерный бюджет или желаемые сроки?")


@router.message(RequestForm.budget, F.text)
async def process_budget(message: Message, state: FSMContext) -> None:
    budget = message.text.strip()
    if not 2 <= len(budget) <= MAX_ANSWER_LENGTH:
        await message.answer(
            f"Укажите бюджет или сроки текстом от 2 до {MAX_ANSWER_LENGTH} символов."
        )
        return
    await state.update_data(budget=budget)
    await state.set_state(RequestForm.contact)
    await message.answer("4/4 — Оставьте контакт для связи: телефон или @username.")


@router.message(RequestForm.contact, F.text)
async def process_contact(message: Message, state: FSMContext, bot: Bot) -> None:
    contact = message.text.strip()
    if not 5 <= len(contact) <= 100:
        await message.answer("Укажите телефон или @username (от 5 до 100 символов).")
        return
    await state.update_data(contact=contact)
    data = await state.get_data()
    await state.clear()  # заявка собрана — завершаем FSM

    # 1) Сводка для пользователя с кнопкой «Оставить еще одну заявку»
    await message.answer(build_summary(data), reply_markup=new_request_keyboard())

    # 2) Оформленное сообщение администратору
    try:
        await bot.send_message(ADMIN_ID, build_admin_message(data, message))
    except TelegramAPIError as error:
        # Не показываем пользователю технические детали, но пишем ошибку в лог
        logging.error("Не удалось отправить заявку администратору: %s", error)
        await message.answer(
            "⚠️ Заявка сохранена, но уведомление администратору доставить не удалось. "
            "Попробуйте позже или свяжитесь с нами напрямую."
        )


# ---------------------------------------------------------------------------
# Нетекстовые сообщения во время заполнения (фото, стикеры, голосовые и т.д.)
# ---------------------------------------------------------------------------
@router.message(StateFilter(RequestForm))
async def process_not_text(message: Message) -> None:
    await message.answer("Пожалуйста, ответьте текстом. Для отмены отправьте /cancel.")


# ---------------------------------------------------------------------------
# Кнопка «Оставить еще одну заявку»
# ---------------------------------------------------------------------------
@router.callback_query(F.data == "new_request")
async def on_new_request(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()  # убираем «часики» на кнопке
    await start_form(bot, callback.from_user.id, state)


# ---------------------------------------------------------------------------
# Любые другие сообщения вне анкеты
# ---------------------------------------------------------------------------
@router.message(StateFilter(None))
async def fallback(message: Message) -> None:
    await message.answer("Чтобы оставить заявку, отправьте команду /start.")


# ---------------------------------------------------------------------------
# Точка входа
# ---------------------------------------------------------------------------
async def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        raise SystemExit(
            "Укажите токен бота в переменной BOT_TOKEN (см. начало файла bot.py)."
        )

    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()  # по умолчанию состояния хранятся в памяти (MemoryStorage)
    dp.include_router(router)

    logging.info("Бот запущен")
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("Бот остановлен")
