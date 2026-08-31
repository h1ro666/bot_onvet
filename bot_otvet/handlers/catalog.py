from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import EXPIRY_DAYS
from database import db
from keyboards import (
    get_subjects_keyboard,
    get_classes_keyboard,
    get_variants_keyboard,
    get_answer_card_keyboard
)

async def start_catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Старт каталога ответов: выбор предмета."""
    text = "📚 *Каталог ответов*\n\nВыберите школьный предмет:"
    reply_markup = get_subjects_keyboard(action_prefix="cat_subj")

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def on_subject_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбран предмет -> выбор класса (1-11)."""
    query = update.callback_query
    await query.answer()
    
    parts = query.data.split(":", 1)
    subject = parts[1] if len(parts) > 1 else "Математика"

    text = f"📚 Предмет: *{subject}*\n\nВыберите ваш класс (1–11):"
    reply_markup = get_classes_keyboard(subject, action_prefix="cat_class")
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def on_class_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбран класс -> показ вариантов и доступных ответов."""
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":")
    subject = parts[1]
    class_num = int(parts[2])

    variants = db.get_variants_for_class(subject, class_num)
    
    if not variants:
        # Ответов в этом классе еще нет
        text = (
            f"📂 *{subject} ; {class_num} класс*\n\n"
            f"😔 Для этого класса пока нет опубликованных ответов.\n\n"
            f"💡 Ты можешь быть первым и выложить ответы прямо сейчас!"
        )
        keyboard = [
            [InlineKeyboardButton("➕ Опубликовать первый ответ", callback_data=f"pub_quick:{subject}:{class_num}")],
            [InlineKeyboardButton("🔙 Назад к классам", callback_data=f"cat_subj:{subject}")]
        ]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        return

    total_answers = sum(cnt for _, cnt in variants)
    text = (
        f"📂 *{subject} ; {class_num} класс*\n"
        f"Найдено ответов: *{total_answers}*\n\n"
        f"👇 Выберите нужный вариант или нажмите «Показать ВСЕ ответы»:"
    )
    reply_markup = get_variants_keyboard(subject, class_num, variants, page=1)
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def on_variant_page(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пагинация вариантов."""
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":")
    subject = parts[1]
    class_num = int(parts[2])
    page = int(parts[3])

    variants = db.get_variants_for_class(subject, class_num)
    total_answers = sum(cnt for _, cnt in variants)
    text = (
        f"📂 *{subject} ; {class_num} класс*\n"
        f"Найдено ответов: *{total_answers}*\n\n"
        f"👇 Выберите нужный вариант:"
    )
    reply_markup = get_variants_keyboard(subject, class_num, variants, page=page)
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def show_answers_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показ ответов по выбранному варианту или всех ответов класса."""
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":")
    # cat_show:subject:class_num:variant:page ИЛИ cat_all:subject:class_num
    if parts[0] == "cat_all":
        subject = parts[1]
        class_num = int(parts[2])
        variant = None
        answers = db.get_answers(subject, class_num)
        header_title = f"📂 *{subject} ; {class_num} класс (Все варианты)*"
    else:
        subject = parts[1]
        class_num = int(parts[2])
        variant = parts[3]
        answers = db.get_answers(subject, class_num, variant=variant)
        header_title = f"📂 *{subject} ; {class_num} класс ; {variant}*"

    if not answers:
        await query.edit_message_text(
            f"{header_title}\n\n😔 Ответы не найдены или были удалены по истечении 7 дней.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔙 Назад к вариантам", callback_data=f"cat_class:{subject}:{class_num}")]
            ]),
            parse_mode="Markdown"
        )
        return

    user_id = update.effective_user.id
    now = datetime.now()

    # Сначала удалим или обновим меню
    await query.edit_message_text(
        f"{header_title}\n\nНайдено ответов: *{len(answers)}*. Загружаю карточки...",
        parse_mode="Markdown"
    )

    # Отправляем карточки ответов (до 10 ответов)
    for ans in answers[:10]:
        ans_id = ans.get("id")
        ans_type = ans.get("type", "text")
        text_content = ans.get("text", "")
        photo_id = ans.get("photo_id")
        author = ans.get("author_name", "Аноним")
        created_str = ans.get("created_at", "")
        
        # Расчет оставшихся дней
        created_dt = datetime.fromisoformat(created_str) if created_str else now
        days_left = max(1, EXPIRY_DAYS - int((now - created_dt).total_seconds() / 86400))
        date_formatted = created_dt.strftime("%d.%m.%Y %H:%M")

        likes_count = len(ans.get("likes", []))
        dislikes_count = len(ans.get("dislikes", []))
        user_liked = user_id in ans.get("likes", [])
        user_disliked = user_id in ans.get("dislikes", [])

        # Форматирование подписи, как просил пользователь:
        # Например: "математика; 7 класс; вариант 3"
        footer_signature = f"`{ans.get('subject', '').lower()} ; {ans.get('class_num')} класс ; {ans.get('variant', '').lower()}`"

        card_text = (
            f"📚 *{ans.get('subject')}* | 🏫 *{ans.get('class_num')} класс* | 📄 *{ans.get('variant')}*\n"
            f"📅 Дата: {date_formatted} (⏳ еще {days_left} дн.)\n"
            f"👤 Автор: {author}\n\n"
        )

        if ans_type == "photo" and photo_id:
            if text_content and text_content != "Фото ответа":
                card_text += f"💬 *Комментарий:* {text_content}\n\n"
            card_text += f"📌 Подпись: {footer_signature}"
            
            keyboard = get_answer_card_keyboard(
                ans_id, ans.get('subject'), ans.get('class_num'), ans.get('variant'),
                likes_count, dislikes_count, user_liked, user_disliked
            )
            try:
                await context.bot.send_photo(
                    chat_id=update.effective_chat.id,
                    photo=photo_id,
                    caption=card_text,
                    reply_markup=keyboard,
                    parse_mode="Markdown"
                )
            except Exception as e:
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=f"{card_text}\n\n[Не удалось загрузить фото]",
                    reply_markup=keyboard,
                    parse_mode="Markdown"
                )
        else:
            card_text += f"📝 *Ответы:*\n```\n{text_content}\n```\n"
            card_text += f"📌 Подпись: {footer_signature}"
            keyboard = get_answer_card_keyboard(
                ans_id, ans.get('subject'), ans.get('class_num'), ans.get('variant'),
                likes_count, dislikes_count, user_liked, user_disliked
            )
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=card_text,
                reply_markup=keyboard,
                parse_mode="Markdown"
            )

    # Завершающая кнопка навигации
    final_kb = [
        [InlineKeyboardButton("➕ Опубликовать свой ответ", callback_data=f"pub_quick:{subject}:{class_num}")],
        [InlineKeyboardButton("🔙 Назад к вариантам", callback_data=f"cat_class:{subject}:{class_num}")],
        [InlineKeyboardButton("🏠 В главное меню", callback_data="nav_home")]
    ]
    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text="👆 *Просмотр ответов завершен.* Вы можете оценить их или добавить свой:",
        reply_markup=InlineKeyboardMarkup(final_kb),
        parse_mode="Markdown"
    )

# ================== ЛАЙКИ И ДИЗЛАЙКИ ==================
async def on_vote(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка нажатия лайка / дизлайка."""
    query = update.callback_query
    user_id = update.effective_user.id
    
    parts = query.data.split(":")
    vote_type = parts[1]  # 'like' | 'dislike'
    answer_id = parts[2]

    success, msg, ans = db.vote_answer(answer_id, user_id, vote_type)
    await query.answer(msg, show_alert=False)

    if not success or not ans:
        # Ответ удален за дизлайки или не существует
        try:
            await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❌ Ответ удален", callback_data="none")]
            ]))
        except Exception:
            pass
        return

    # Обновляем клавиатуру под сообщением
    likes_count = len(ans.get("likes", []))
    dislikes_count = len(ans.get("dislikes", []))
    user_liked = user_id in ans.get("likes", [])
    user_disliked = user_id in ans.get("dislikes", [])

    new_markup = get_answer_card_keyboard(
        answer_id, ans.get("subject"), ans.get("class_num"), ans.get("variant"),
        likes_count, dislikes_count, user_liked, user_disliked
    )
    try:
        await query.edit_message_reply_markup(reply_markup=new_markup)
    except Exception:
        pass

# ================== ЖАЛОБЫ (РЕПОРТЫ) ==================
async def on_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка жалобы на спам/рисунок/мусор."""
    query = update.callback_query
    user_id = update.effective_user.id
    
    parts = query.data.split(":")
    answer_id = parts[1]

    success, msg = db.report_answer(answer_id, user_id, reason="Спам / рисунок вместо ответа")
    await query.answer(msg, show_alert=True)
