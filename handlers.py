"""
handlers.py — обработчики команд и кнопок.
"""

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
import database as db
import config

INTERVALS = config.INTERVALS


# ── /start ────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 Привет! Я помогу тебе запоминать информацию по *методу Эббингауза*.\n\n"
        "Как это работает:\n"
        "• Добавляешь карточку (вопрос → ответ)\n"
        "• Я напоминаю повторить её через: Сразу → 20 минут → 1 час → 8 часов → 1, 3, 7, 14, 30 дней\n"
        "• Знаешь — переходишь к следующему интервалу\n"
        "• Не знаешь — сброс на начало\n\n"
        "Напиши /help чтобы увидеть все команды."
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ── /help ─────────────────────────────────────────────────

async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (
        "*Команды:*\n\n"
        "`/add Вопрос — Ответ` — добавить карточку\n"
        "`/review` — повторить карточки на сегодня\n"
        "`/list` — список всех карточек\n"
        "`/stats` — статистика\n"
        "`/delete ID` — удалить карточку\n\n"
        "*Пример добавления:*\n"
        "`/add Столица Франции — Париж`\n\n"
        "Можно также просто написать: `Вопрос — Ответ`"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ── /add ──────────────────────────────────────────────────

async def cmd_add(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = " ".join(ctx.args).strip() if ctx.args else ""
    await _add_card_from_text(update, user_id, text)


async def handle_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Позволяет добавить карточку просто написав 'Вопрос — Ответ'."""
    user_id = update.effective_user.id
    text = update.message.text.strip()
    if "—" in text or " - " in text:
        await _add_card_from_text(update, user_id, text)
    else:
        await update.message.reply_text(
            "Не понял команду. Напиши /help для справки.\n"
            "Чтобы добавить карточку: `Вопрос — Ответ`",
            parse_mode="Markdown"
        )


async def _add_card_from_text(update: Update, user_id: int, text: str):
    # Разделитель: тире с пробелами или длинное тире
    for sep in [" — ", "—", " - "]:
        if sep in text:
            parts = text.split(sep, 1)
            front, back = parts[0].strip(), parts[1].strip()
            if front and back:
                card_id = db.add_card(user_id, front, back)
                await update.message.reply_text(
                    f"✅ Карточка #{card_id} добавлена!\n\n"
                    f"*{front}*\n_{back}_\n\n"
                    f"Первое повторение через 20 минут."),
                    
                
                return

    await update.message.reply_text(
        "⚠️ Неверный формат. Используй:\n`/add Вопрос — Ответ`",
        parse_mode="Markdown"
    )


# ── /review ───────────────────────────────────────────────

async def cmd_review(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    due = db.get_due_reviews(user_id)

    if not due:
        await update.message.reply_text(
            "🎉 На сегодня карточек нет! Возвращайся позже."
        )
        return

    await update.message.reply_text(
        f"📚 На сегодня *{len(due)}* карточек. Начинаем!",
        parse_mode="Markdown"
    )
    # Показываем первую карточку
    await _show_card(update.message.chat_id, due[0], ctx)


async def _show_card(chat_id, row, ctx):
    review_id = row["review_id"]
    card_id = row["card_id"]
    num = row["review_number"]
    stage = f"{num + 1}/{len(INTERVALS)}"

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("👁 Показать ответ", callback_data=f"show:{review_id}:{card_id}:{num}")]
    ])

    await ctx.bot.send_message(
        chat_id=chat_id,
        text=f"🔄 Повторение {stage}\n\n❓ *{row['front']}*",
        parse_mode="Markdown",
        reply_markup=keyboard
    )


async def callback_review(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data.startswith("show:"):
        _, review_id, card_id, num = data.split(":")
        review_id, card_id, num = int(review_id), int(card_id), int(num)

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ Знаю", callback_data=f"know:1:{review_id}:{card_id}"),
                InlineKeyboardButton("❌ Не знаю", callback_data=f"know:0:{review_id}:{card_id}"),
            ]
        ])

        # Получаем ответ из БД
        due = db.get_due_reviews(update.effective_user.id)
        back = next((r["back"] for r in due if r["review_id"] == review_id), "...")

        await query.edit_message_text(
            text=f"❓ *{query.message.text.split('❓')[1].strip()}*\n\n💡 Ответ: _{back}_",
            parse_mode="Markdown",
            reply_markup=keyboard
        )

    elif data.startswith("know:"):
        _, knew, review_id, card_id = data.split(":")
        knew_it = knew == "1"
        review_id, card_id = int(review_id), int(card_id)

        db.complete_review(review_id, card_id, knew_it)

        if knew_it:
            # Узнаём следующий интервал
            due_after = db.get_due_reviews(update.effective_user.id)
            # Находим только что обновлённую карточку
            import sqlite3, config as cfg
            conn = sqlite3.connect(cfg.DB_PATH)
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT review_number FROM reviews WHERE card_id = ? AND completed_at IS NULL",
                (card_id,)
            ).fetchone()
            conn.close()

            if row:
                next_days = INTERVALS[row["review_number"]]
                msg = f"✅ Отлично! Следующее повторение через *{next_days} дн.*"
            else:
                msg = "🏆 Карточка полностью выучена!"
        else:
            msg = f"❌ Не беда! Повторим через *{INTERVALS[0]} день* снова."

        await query.edit_message_text(msg, parse_mode="Markdown")

        # Показываем следующую карточку на сегодня
        remaining = db.get_due_reviews(update.effective_user.id)
        if remaining:
            await _show_card(query.message.chat_id, remaining[0], ctx)
        else:
            await ctx.bot.send_message(
                chat_id=query.message.chat_id,
                text="🎉 Все карточки на сегодня пройдены! Молодец!"
            )


# ── /list ─────────────────────────────────────────────────

async def cmd_list(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    cards = db.get_user_cards(user_id)

    if not cards:
        await update.message.reply_text("У тебя пока нет активных карточек.")
        return

    lines = [f"📋 *Твои карточки ({len(cards)}):*\n"]
    for c in cards[:20]:  # показываем максимум 20
        lines.append(f"`#{c['id']}` {c['front']} — {c['back']}")

    if len(cards) > 20:
        lines.append(f"\n_...и ещё {len(cards) - 20} карточек_")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


# ── /stats ────────────────────────────────────────────────

async def cmd_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    s = db.get_stats(user_id)

    text = (
        "📊 *Твоя статистика:*\n\n"
        f"📝 Всего карточек: *{s['total']}*\n"
        f"🟢 Активных: *{s['active']}*\n"
        f"🏆 Выучено: *{s['done']}*\n"
        f"📅 На сегодня: *{s['due_today']}*\n"
        f"🔁 Всего повторений: *{s['total_reviews']}*"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ── /delete ───────────────────────────────────────────────

async def cmd_delete(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not ctx.args:
        await update.message.reply_text("Укажи ID карточки: `/delete 5`", parse_mode="Markdown")
        return

    try:
        card_id = int(ctx.args[0])
    except ValueError:
        await update.message.reply_text("ID должен быть числом.")
        return

    if db.delete_card(card_id, user_id):
        await update.message.reply_text(f"🗑 Карточка #{card_id} удалена.")
    else:
        await update.message.reply_text("Карточка не найдена или не принадлежит тебе.")


# ── Планировщик ───────────────────────────────────────────

async def send_daily_reminders(bot):
    """Вызывается каждый день в заданное время."""
    users = db.get_all_due_today()
    for row in users:
        user_id = row["user_id"]
        due = db.get_due_reviews(user_id)
        try:
            await bot.send_message(
                chat_id=user_id,
                text=(
                    f"⏰ Время повторять!\n\n"
                    f"📚 Сегодня *{len(due)}* карточек ждут тебя.\n"
                    f"Напиши /review чтобы начать."
                ),
                parse_mode="Markdown"
            )
        except Exception as e:
            pass  # пользователь мог заблокировать бота
async def send_due_reminders(bot):
    users = db.get_all_due_now()
    for row in users:
        user_id = row["user_id"]
        due = db.get_due_reviews(user_id)
        try:
            await bot.send_message(
                chat_id=user_id,
                text=f"Время повторять! {len(due)} карточек ждут.\nНапиши /review")
        except Exception:
            pass
