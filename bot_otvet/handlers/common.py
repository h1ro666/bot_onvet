import os
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import ADMIN_IDS, EXPIRY_DAYS
from database import db
from keyboards import get_main_reply_keyboard, get_subjects_keyboard

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start."""
    user = update.effective_user
    if not user:
        return

    # Регистрируем пользователя
    db.get_or_create_user(
        user_id=user.id,
        full_name=user.full_name or user.first_name or "Пользователь",
        username=user.username
    )

    is_admin = user.id in ADMIN_IDS

    welcome_text = (
        f"👋 Привет, *{user.first_name}*!\n\n"
        f"🎓 Добро пожаловать в бота с ответами для контрольных и проверочных работ!\n\n"
        f"Здесь ты можешь:\n"
        f"🔍 **Смотреть ответы**: выбери предмет → класс (1–11) → вариант\n"
        f"📝 **Выкладывать ответы**: текстом (`1) а; 2) в`) или фото с решением\n"
        f"👍 **Оценивать ответы**: лайкай полезные ответы и дизлайкай неверные\n"
        f"⏳ **Срок хранения**: ответы хранятся *{EXPIRY_DAYS} дней*, после чего автоматически удаляются\n"
        f"🛡️ **Модерация**: бот защищен от спама и пустых рисунков\n\n"
        f"👇 Выбери действие на кнопках ниже:"
    )

    await update.message.reply_text(
        welcome_text,
        reply_markup=get_main_reply_keyboard(is_admin=is_admin),
        parse_mode="Markdown"
    )

async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик помощи."""
    help_text = (
        "📖 *Как пользоваться ботом:*\n\n"
        "1️⃣ **Поиск ответов:**\n"
        "Нажми «📚 Смотреть ответы», выбери предмет, свой класс (1-11) и номер варианта.\n\n"
        "2️⃣ **Публикация ответов:**\n"
        "Нажми «📝 Выложить ответ», укажи предмет, класс, вариант и пришли текст ответов (например: `1) а; 2) в; 3) 45; 4) г`) либо четкую фотографию заданий с ответами.\n\n"
        "3️⃣ **Оценки и жалобы:**\n"
        "Под каждым ответом есть кнопки 👍 Лайк и 👎 Дизлайк. Если кто-то прислал рисунок/спам вместо ответов — нажми «⚠️ Пожаловаться», и модераторы немедленно удалят его.\n\n"
        "4️⃣ **Автоочистка:**\n"
        "Все ответы автоматически удаляются ровно через 7 дней после публикации, поэтому база всегда актуальна!"
    )
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(help_text, parse_mode="Markdown")
    else:
        await update.message.reply_text(help_text, parse_mode="Markdown")

async def show_profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отображение профиля пользователя."""
    user = update.effective_user
    if not user:
        return

    user_info = db.get_or_create_user(user.id, user.full_name or "Пользователь", user.username)
    user_answers = [a for a in db.data.get("answers", []) if str(a.get("author_id")) == str(user.id)]

    profile_text = (
        f"👤 *Твой профиль*\n\n"
        f"🆔 ID: `{user.id}`\n"
        f"👤 Имя: *{user_info.get('name', 'Пользователь')}*\n"
        f"📝 Опубликовано ответов: *{len(user_answers)}*\n"
        f"👍 Получено лайков: *{user_info.get('likes_received', 0)}*\n"
        f"👎 Получено дизлайков: *{user_info.get('dislikes_received', 0)}*\n"
    )

    if user_answers:
        profile_text += "\n📚 *Твои активные публикации:*\n"
        for i, a in enumerate(user_answers[:5], 1):
            profile_text += f"{i}. {a.get('subject')} {a.get('class_num')} кл. ({a.get('variant')}) — 👍 {len(a.get('likes', []))}\n"

    await update.message.reply_text(profile_text, parse_mode="Markdown")

async def show_public_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Публичная статистика базы знаний."""
    stats = db.get_statistics()
    
    msg = (
        "📊 *Статистика базы ответов:*\n\n"
        f"👥 Всего пользователей: *{stats['total_users']}*\n"
        f"🆕 Новых за 24 часа: *{stats['new_users_24h']}*\n"
        f"📚 Активных ответов (за 7 дней): *{stats['total_active_answers']}*\n"
        f"📈 Всего опубликовано за все время: *{stats['total_published_all_time']}*\n\n"
        "🔥 *Популярные предметы:*\n"
    )

    sorted_subjects = sorted(stats["subject_stats"].items(), key=lambda x: x[1], reverse=True)
    if sorted_subjects:
        for subj, count in sorted_subjects[:6]:
            msg += f"• {subj}: *{count}* ответов\n"
    else:
        msg += "_Пока нет ответов. Стань первым!_\n"

    msg += "\n🏫 *Ответы по классам:*\n"
    active_classes = [f"{cl} кл: {cnt}" for cl, cnt in stats["class_stats"].items() if cnt > 0]
    if active_classes:
        msg += " • ".join(active_classes) + "\n"
    else:
        msg += "_Пока пусто_\n"

    if stats["top_users"]:
        msg += "\n👑 *Топ помощников:*\n"
        for i, u in enumerate(stats["top_users"][:5], 1):
            msg += f"{i}. {u.get('name', 'Аноним')} — *{u.get('total_answers', 0)}* отв. (👍 {u.get('likes_received', 0)})\n"

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(msg, parse_mode="Markdown")
    else:
        await update.message.reply_text(msg, parse_mode="Markdown")
