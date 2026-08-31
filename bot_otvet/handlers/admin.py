import asyncio
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import ADMIN_IDS, EXPIRY_DAYS
from database import db
from keyboards import get_admin_keyboard, get_main_reply_keyboard

def is_admin(user_id: int) -> bool:
    """Проверка, является ли пользователь администратором."""
    if not ADMIN_IDS:
        # Если список пуст, разрешаем первому вызвавшему /admin стать админом или выводим подсказку
        return True
    return user_id in ADMIN_IDS

async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Открытие админ-панели."""
    user = update.effective_user
    if not user:
        return

    # Автоматическое добавление в админы, если ADMIN_IDS пуст
    if not ADMIN_IDS and user.id not in ADMIN_IDS:
        ADMIN_IDS.append(user.id)

    if not is_admin(user.id):
        await update.message.reply_text("⛔ Доступ запрещен. Вы не являетесь администратором.")
        return

    text = (
        "👑 *Панель администратора*\n\n"
        "Управляйте базой ответов, модерируйте жалобы на спам и рисунки, запускайте рассылку и просматривайте подробную статистику."
    )
    await update.message.reply_text(
        text,
        reply_markup=get_admin_keyboard(),
        parse_mode="Markdown"
    )

async def on_admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подробная статистика для админа."""
    query = update.callback_query
    await query.answer()

    stats = db.get_statistics()
    
    text = (
        "📊 *Подробная статистика системы:*\n\n"
        f"👥 Всего пользователей: *{stats['total_users']}*\n"
        f"🆕 Новых за последние 24ч: *{stats['new_users_24h']}*\n"
        f"📚 Активных ответов (за 7 дн): *{stats['total_active_answers']}*\n"
        f"📈 Всего публикаций (all-time): *{stats['total_published_all_time']}*\n"
        f"🚫 Заблокировано пользователей: *{stats['banned_users_count']}*\n"
        f"⚠️ Ответов с жалобами: *{stats['reported_answers_count']}*\n\n"
        "📚 *Распределение по предметам:*\n"
    )

    for subj, cnt in sorted(stats["subject_stats"].items(), key=lambda x: x[1], reverse=True):
        text += f"• {subj}: *{cnt}*\n"
    if not stats["subject_stats"]:
        text += "_Нет активных ответов_\n"

    text += "\n🏫 *Распределение по классам:*\n"
    for cl, cnt in stats["class_stats"].items():
        if cnt > 0:
            text += f"• {cl} класс: *{cnt}* отв.\n"

    keyboard = [[InlineKeyboardButton("🔙 Назад в меню админа", callback_data="adm_main")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def on_admin_reports(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Модерация жалоб (рисунки/спам)."""
    query = update.callback_query
    await query.answer()

    reported = db.get_reported_answers()
    if not reported:
        await query.edit_message_text(
            "✅ *Жалоб нет!*\n\nВсе опубликованные ответы проверены и чисты.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад в меню админа", callback_data="adm_main")]
            ]),
            parse_mode="Markdown"
        )
        return

    await query.edit_message_text(
        f"🛡️ *Очередь модерации:* Найдено *{len(reported)}* ответов с жалобами.\nЗагружаю карточки нарушений...",
        parse_mode="Markdown"
    )

    # Отправляем карточки с жалобами
    for ans in reported[:5]:
        ans_id = ans.get("id")
        subj = ans.get("subject")
        cl = ans.get("class_num")
        var = ans.get("variant")
        ans_type = ans.get("type")
        content = ans.get("text", "")
        photo_id = ans.get("photo_id")
        author_id = ans.get("author_id")
        author_name = ans.get("author_name")
        reports = ans.get("reports", [])

        reasons = ", ".join([r.get("reason", "Жалоба") for r in reports])

        msg_text = (
            f"⚠️ *Жалоба на ответ ({len(reports)} шт.):*\n"
            f"📌 `{subj.lower()} ; {cl} класс ; {var.lower()}`\n"
            f"👤 Автор: {author_name} (ID: `{author_id}`)\n"
            f"🚩 Причины: _{reasons}_\n\n"
        )

        mod_keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("❌ Удалить ответ", callback_data=f"adm_del_ans:{ans_id}"),
                InlineKeyboardButton("🚫 Забанить автора", callback_data=f"adm_ban_author:{ans_id}:{author_id}")
            ],
            [
                InlineKeyboardButton("✅ Одобрить (снять жалобы)", callback_data=f"adm_approve_ans:{ans_id}")
            ]
        ])

        if ans_type == "photo" and photo_id:
            msg_text += f"📸 Фото с подписью: {content}"
            try:
                await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=photo_id,
                    caption=msg_text,
                    reply_markup=mod_keyboard,
                    parse_mode="Markdown"
                )
            except Exception:
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=f"{msg_text}\n[Фото недоступно]",
                    reply_markup=mod_keyboard,
                    parse_mode="Markdown"
                )
        else:
            msg_text += f"📝 Текст ответа:\n```\n{content}\n```"
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=msg_text,
                reply_markup=mod_keyboard,
                parse_mode="Markdown"
            )

    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text="👇 Действия администратора:",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Главное меню админа", callback_data="adm_main")]
        ]),
        parse_mode="Markdown"
    )

async def on_admin_mod_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка действий модерации: удалить, забанить, одобрить."""
    query = update.callback_query
    await query.answer()

    data = query.data
    if data.startswith("adm_del_ans:"):
        ans_id = data.split(":")[1]
        db.delete_answer(ans_id)
        await query.edit_message_caption(caption="❌ Ответ удален модератором.") if query.message.photo else await query.edit_message_text("❌ Ответ удален модератором.")
    
    elif data.startswith("adm_ban_author:"):
        parts = data.split(":")
        ans_id = parts[1]
        author_id = int(parts[2])
        db.delete_answer(ans_id)
        db.ban_user(author_id, reason="Спам / рисунки вместо ответов")
        res_text = f"🚫 Пользователь `{author_id}` заблокирован, а его ответ удален."
        await query.edit_message_caption(caption=res_text, parse_mode="Markdown") if query.message.photo else await query.edit_message_text(res_text, parse_mode="Markdown")

    elif data.startswith("adm_approve_ans:"):
        ans_id = data.split(":")[1]
        db.clear_reports_for_answer(ans_id)
        res_text = "✅ Жалобы отклонены. Ответ оставлен в каталоге."
        await query.edit_message_caption(caption=res_text) if query.message.photo else await query.edit_message_text(res_text)

async def on_admin_cleanup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ручная принудительная очистка устаревших ответов."""
    query = update.callback_query
    await query.answer()

    count = db.clean_expired_answers()
    await query.edit_message_text(
        f"🧹 *Очистка завершена!*\n\nУдалено устаревших ответов (> {EXPIRY_DAYS} дней или 7+ дизлайков): *{count}*",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Назад в меню админа", callback_data="adm_main")]
        ]),
        parse_mode="Markdown"
    )

async def on_admin_broadcast_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запрос текста для рассылки."""
    query = update.callback_query
    await query.answer()

    context.user_data["admin_state"] = "awaiting_broadcast_text"
    text = (
        "📢 *Рассылка сообщений всем пользователям*\n\n"
        "Отправьте текст сообщения, который вы хотите разослать.\n\n"
        "❌ Для отмены отправьте /cancel"
    )
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Отмена", callback_data="adm_main")]
        ]),
        parse_mode="Markdown"
    )

async def on_admin_ban_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Меню управления банами."""
    query = update.callback_query
    await query.answer()

    context.user_data["admin_state"] = "awaiting_ban_id"
    banned_list = db.data.get("banned_users", [])
    
    text = (
        "🚫 *Управление блокировками*\n\n"
        f"Заблокировано пользователей: *{len(banned_list)}*\n\n"
        "Отправьте Telegram ID пользователя для бана или разбана.\n\n"
        "Формат:\n"
        "`+ 12345678` — заблокировать\n"
        "`- 12345678` — разблокировать"
    )
    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Назад в меню админа", callback_data="adm_main")]
        ]),
        parse_mode="Markdown"
    )

async def on_admin_subjects_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Меню управления предметами."""
    query = update.callback_query
    await query.answer()

    subjects = db.get_subjects()
    text = "📚 *Список предметов в боте:*\n\n"
    for i, s in enumerate(subjects, 1):
        text += f"{i}. {s}\n"

    text += (
        "\nЧтобы **добавить предмет**, отправьте:\n`+ Название` (например `+ Астрономия`)\n\n"
        "Чтобы **удалить предмет**, отправьте:\n`- Название` (например `- ОБЖ`)"
    )
    context.user_data["admin_state"] = "awaiting_subject_action"

    await query.edit_message_text(
        text,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🔙 Назад в меню админа", callback_data="adm_main")]
        ]),
        parse_mode="Markdown"
    )

async def handle_admin_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Обработка текстовых команд и ввода в админке."""
    state = context.user_data.get("admin_state")
    if not state:
        return False

    user_id = update.effective_user.id
    if not is_admin(user_id):
        return False

    text = update.message.text.strip()

    if state == "awaiting_broadcast_text":
        context.user_data.pop("admin_state", None)
        all_users = list(db.data.get("users", {}).keys())
        total = len(all_users)
        success_count = 0
        fail_count = 0

        status_msg = await update.message.reply_text(f"🚀 Начинаю рассылку для {total} пользователей...")

        for uid in all_users:
            try:
                await context.bot.send_message(
                    chat_id=int(uid),
                    text=f"📢 *Оповещение от администрации:*\n\n{text}",
                    parse_mode="Markdown"
                )
                success_count += 1
                await asyncio.sleep(0.05)  # Защита от лимитов Telegram
            except Exception:
                fail_count += 1

        await status_msg.edit_text(
            f"✅ *Рассылка завершена!*\n\n"
            f"📨 Успешно доставлено: *{success_count}*\n"
            f"❌ Не доставлено (бот заблокирован): *{fail_count}*",
            parse_mode="Markdown"
        )
        return True

    elif state == "awaiting_ban_id":
        context.user_data.pop("admin_state", None)
        parts = text.split()
        if len(parts) >= 2 and parts[1].isdigit():
            action = parts[0]
            target_id = int(parts[1])
            if action == "+":
                db.ban_user(target_id, reason="Заблокирован администратором")
                await update.message.reply_text(f"🚫 Пользователь `{target_id}` заблокирован.")
            elif action == "-":
                db.unban_user(target_id)
                await update.message.reply_text(f"✅ Пользователь `{target_id}` разблокирован.")
            else:
                await update.message.reply_text("❌ Неверный формат команды (+ ID или - ID).")
        elif text.isdigit():
            target_id = int(text)
            db.ban_user(target_id, reason="Заблокирован администратором")
            await update.message.reply_text(f"🚫 Пользователь `{target_id}` заблокирован.")
        else:
            await update.message.reply_text("❌ Укажите корректный числовой ID.")
        return True

    elif state == "awaiting_subject_action":
        context.user_data.pop("admin_state", None)
        if text.startswith("+"):
            subj_name = text[1:].strip()
            if db.add_subject(subj_name):
                await update.message.reply_text(f"✅ Предмет «{subj_name}» успешно добавлен в каталог!")
            else:
                await update.message.reply_text(f"⚠️ Предмет «{subj_name}» уже существует.")
        elif text.startswith("-"):
            subj_name = text[1:].strip()
            if db.remove_subject(subj_name):
                await update.message.reply_text(f"🗑️ Предмет «{subj_name}» удален из каталога.")
            else:
                await update.message.reply_text(f"⚠️ Предмет «{subj_name}» не найден.")
        else:
            await update.message.reply_text("❌ Используйте `+ Название` или `- Название`.")
        return True

    return False
