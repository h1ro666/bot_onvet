import re
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database import db
from validator import validate_text_answer, validate_photo_metadata
from keyboards import (
    get_subjects_keyboard,
    get_classes_keyboard,
    get_publish_variant_keyboard,
    get_main_reply_keyboard
)
from config import ADMIN_IDS

def parse_signature_text(text: str):
    """
    Парсит строку формата:
    'Математика ; 7 класс ; Вариант 3'
    'Биология ; 8 класс'
    'Физика ; 9 ; 2'
    """
    # 1. Предмет ; Класс ; Вариант N
    m = re.search(r'([^;]+)\s*;\s*(\d+)\s*(?:класс[а-я]*)?\s*;\s*(?:вариант\s*)?([^\n;]+)', text, re.IGNORECASE)
    if m:
        return m.group(1).strip(), int(m.group(2)), m.group(3).strip()
    
    # 2. Предмет ; Класс
    m = re.search(r'([^;]+)\s*;\s*(\d+)\s*(?:класс[а-я]*)?', text, re.IGNORECASE)
    if m:
        return m.group(1).strip(), int(m.group(2)), "Без варианта"

    return None, None, None

async def start_publish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Старт публикации: выбор предмета."""
    user = update.effective_user
    if db.is_user_banned(user.id):
        await update.message.reply_text("🚫 Ваш аккаунт заблокирован за нарушение правил (спам/некорректный контент).")
        return

    context.user_data["pub_state"] = "choose_subject"
    
    text = (
        "📝 *Публикация ответов*\n\n"
        "Шаг 1️⃣ из 4️⃣: **Выберите предмет** из списка или напишите подпись сообщением.\n\n"
        "💡 *Пример быстрой подписи:*\n"
        "`Математика ; 7 класс ; Вариант 3`\n"
        "`Биология ; 8 класс`"
    )
    reply_markup = get_subjects_keyboard(action_prefix="pub_subj")

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def on_quick_publish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Быстрый переход к публикации из каталога конкретного предмета и класса."""
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":")
    subject = parts[1]
    class_num = int(parts[2])

    context.user_data["pub_subject"] = subject
    context.user_data["pub_class"] = class_num
    context.user_data["pub_state"] = "choose_variant"

    text = (
        f"📝 Публикация для: *{subject} ; {class_num} класс*\n\n"
        f"Шаг 3️⃣ из 4️⃣: **Выберите или укажите вариант:**"
    )
    reply_markup = get_publish_variant_keyboard(subject, class_num)
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def on_pub_subject_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбран предмет -> выбор класса."""
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":", 1)
    subject = parts[1]
    context.user_data["pub_subject"] = subject
    context.user_data["pub_state"] = "choose_class"

    text = (
        f"📚 Предмет: *{subject}*\n\n"
        f"Шаг 2️⃣ из 4️⃣: **Выберите класс (1–11):**"
    )
    reply_markup = get_classes_keyboard(subject, action_prefix="pub_class")
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def on_pub_class_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбран класс -> выбор варианта."""
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":")
    subject = parts[1]
    class_num = int(parts[2])

    context.user_data["pub_subject"] = subject
    context.user_data["pub_class"] = class_num
    context.user_data["pub_state"] = "choose_variant"

    text = (
        f"📚 Предмет: *{subject}*\n"
        f"🏫 Класс: *{class_num} класс*\n\n"
        f"Шаг 3️⃣ из 4️⃣: **Выберите вариант работы:**"
    )
    reply_markup = get_publish_variant_keyboard(subject, class_num)
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def on_pub_variant_selected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбран вариант -> ожидание ответов (текст или фото)."""
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":")
    subject = parts[1]
    class_num = int(parts[2])
    variant = parts[3]

    context.user_data["pub_subject"] = subject
    context.user_data["pub_class"] = class_num
    context.user_data["pub_variant"] = variant
    context.user_data["pub_state"] = "awaiting_content"

    text = (
        f"✅ *Параметры работы зафиксированы:*\n"
        f"📚 Предмет: *{subject}*\n"
        f"🏫 Класс: *{class_num} класс*\n"
        f"📄 Вариант: *{variant}*\n"
        f"📌 Подпись: `{subject.lower()} ; {class_num} класс ; {variant.lower()}`\n\n"
        f"Шаг 4️⃣ из 4️⃣: **Отправьте ответы!**\n\n"
        f"✍️ **Вариант А (Текст):** Напишите ответы прямо сюда, например:\n"
        f"`1) а; 2) в; 3) 42; 4) г; 5) б`\n\n"
        f"📸 **Вариант Б (Фото):** Отправьте фотографию с решениями/ответами (можно с подписью).\n\n"
        f"❌ Для отмены нажмите кнопку ниже:"
    )
    keyboard = [[InlineKeyboardButton("❌ Отменить публикацию", callback_data="pub_cancel")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def on_pub_custom_variant(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ввод своего варианта вручную."""
    query = update.callback_query
    await query.answer()

    parts = query.data.split(":")
    subject = parts[1]
    class_num = int(parts[2])

    context.user_data["pub_subject"] = subject
    context.user_data["pub_class"] = class_num
    context.user_data["pub_state"] = "awaiting_custom_variant"

    text = (
        f"✏️ *Ввод своего варианта*\n\n"
        f"Напишите название варианта или проверочной работы сообщением в чат.\n\n"
        f"Примеры: `Вариант 5`, `ВПР Вариант 2`, `Контрольная работа №3`, `Итоговый тест`"
    )
    keyboard = [[InlineKeyboardButton("🔙 Назад к вариантам", callback_data=f"pub_class:{subject}:{class_num}")]]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def on_pub_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена публикации."""
    context.user_data.pop("pub_state", None)
    context.user_data.pop("pub_subject", None)
    context.user_data.pop("pub_class", None)
    context.user_data.pop("pub_variant", None)

    if update.callback_query:
        await update.callback_query.answer("Публикация отменена.")
        await update.callback_query.edit_message_text(
            "❌ Публикация отменена. Вы можете начать заново в любое время через меню.",
            parse_mode="Markdown"
        )
    else:
        await update.message.reply_text("❌ Публикация отменена.")

async def handle_publish_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """
    Обработка текста во время публикации.
    Возвращает True, если сообщение обработано мастером публикации.
    """
    state = context.user_data.get("pub_state")
    if not state:
        # Проверяем, не написал ли пользователь сразу быструю подпись типа "Математика ; 7 класс ; Вариант 3"
        raw_text = update.message.text or ""
        subj, cl_num, var = parse_signature_text(raw_text)
        if subj and cl_num and 1 <= cl_num <= 11:
            context.user_data["pub_subject"] = subj
            context.user_data["pub_class"] = cl_num
            context.user_data["pub_variant"] = var or "Без варианта"
            context.user_data["pub_state"] = "awaiting_content"
            
            sig = f"{subj.lower()} ; {cl_num} класс ; {(var or 'без варианта').lower()}"
            await update.message.reply_text(
                f"✅ *Подпись распознана:*\n"
                f"📚 Предмет: *{subj}*\n"
                f"🏫 Класс: *{cl_num} класс*\n"
                f"📄 Вариант: *{var or 'Без варианта'}*\n"
                f"📌 Подпись: `{sig}`\n\n"
                f"Теперь **отправьте текст ответов** (например: `1) а; 2) в; 3) 42; 4) г`) **или фотографию** с решением!\n\n"
                f"❌ Для отмены отправьте /cancel",
                parse_mode="Markdown"
            )
            return True
        return False

    if state == "awaiting_custom_variant":
        variant_text = update.message.text.strip()
        if len(variant_text) > 50:
            await update.message.reply_text("❌ Название варианта слишком длинное (максимум 50 символов). Попробуйте короче:")
            return True

        subject = context.user_data.get("pub_subject", "Математика")
        class_num = context.user_data.get("pub_class", 1)
        
        context.user_data["pub_variant"] = variant_text
        context.user_data["pub_state"] = "awaiting_content"

        sig = f"{subject.lower()} ; {class_num} класс ; {variant_text.lower()}"
        await update.message.reply_text(
            f"✅ *Вариант принят:* *{variant_text}*\n"
            f"📌 Подпись: `{sig}`\n\n"
            f"Теперь **отправьте текст ответов** (например: `1) а; 2) в; 3) 42; 4) г`) **или фотографию** с решением!\n\n"
            f"❌ Для отмены отправьте /cancel",
            parse_mode="Markdown"
        )
        return True

    if state == "awaiting_content":
        user_text = update.message.text.strip()
        
        # Валидация текста ответа (фильтр спама/мусора)
        is_valid, err_msg = validate_text_answer(user_text)
        if not is_valid:
            await update.message.reply_text(err_msg, parse_mode="Markdown")
            return True

        subject = context.user_data.get("pub_subject", "Математика")
        class_num = context.user_data.get("pub_class", 1)
        variant = context.user_data.get("pub_variant", "Без варианта")
        user = update.effective_user

        # Сохранение в базу
        ans = db.add_answer(
            subject=subject,
            class_num=class_num,
            variant=variant,
            answer_type="text",
            text=user_text,
            photo_id=None,
            author_id=user.id,
            author_name=user.full_name or user.first_name or "Аноним"
        )

        # Очищаем состояние публикации
        context.user_data.pop("pub_state", None)
        context.user_data.pop("pub_subject", None)
        context.user_data.pop("pub_class", None)
        context.user_data.pop("pub_variant", None)

        sig = f"{subject.lower()} ; {class_num} класс ; {variant.lower()}"
        await update.message.reply_text(
            f"🎉 *Ответ успешно опубликован!*\n\n"
            f"📚 Предмет: *{subject}*\n"
            f"🏫 Класс: *{class_num} класс*\n"
            f"📄 Вариант: *{variant}*\n"
            f"📌 Подпись: `{sig}`\n"
            f"⏳ Срок хранения: *7 дней*\n\n"
            f"Теперь все ученики смогут найти и оценить твой ответ! Спасибо за помощь сообществу! ❤️",
            reply_markup=get_main_reply_keyboard(is_admin=user.id in ADMIN_IDS),
            parse_mode="Markdown"
        )
        return True

    return False

async def handle_publish_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Обработка отправки фотографии с ответом."""
    state = context.user_data.get("pub_state")
    if state != "awaiting_content":
        await update.message.reply_text(
            "📸 Чтобы опубликовать фото с ответами, сначала выберите предмет и класс через кнопку «📝 Выложить ответ» или напишите подпись:\n"
            "`Математика ; 7 класс ; Вариант 1`",
            parse_mode="Markdown"
        )
        return True

    photos = update.message.photo
    if not photos:
        return False

    # Берем фото лучшего качества (последнее в списке)
    photo = photos[-1]
    
    # Валидация метаданных фото
    is_valid, err_msg = validate_photo_metadata(photo.width, photo.height, photo.file_size)
    if not is_valid:
        await update.message.reply_text(err_msg, parse_mode="Markdown")
        return True

    caption = update.message.caption or "Фото с ответами"
    subject = context.user_data.get("pub_subject", "Математика")
    class_num = context.user_data.get("pub_class", 1)
    variant = context.user_data.get("pub_variant", "Без варианта")
    user = update.effective_user

    # Сохраняем в базу данных
    ans = db.add_answer(
        subject=subject,
        class_num=class_num,
        variant=variant,
        answer_type="photo",
        text=caption,
        photo_id=photo.file_id,
        author_id=user.id,
        author_name=user.full_name or user.first_name or "Аноним"
    )

    # Сбрасываем состояние
    context.user_data.pop("pub_state", None)
    context.user_data.pop("pub_subject", None)
    context.user_data.pop("pub_class", None)
    context.user_data.pop("pub_variant", None)

    sig = f"{subject.lower()} ; {class_num} класс ; {variant.lower()}"
    await update.message.reply_text(
        f"🎉 *Фото-ответ успешно опубликован!*\n\n"
        f"📚 Предмет: *{subject}*\n"
        f"🏫 Класс: *{class_num} класс*\n"
        f"📄 Вариант: *{variant}*\n"
        f"📌 Подпись: `{sig}`\n"
        f"⏳ Срок хранения: *7 дней*\n\n"
        f"Фото проверено и доступно для всех пользователей! Спасибо! 📸✨",
        reply_markup=get_main_reply_keyboard(is_admin=user.id in ADMIN_IDS),
        parse_mode="Markdown"
    )
    return True
