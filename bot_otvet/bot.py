import asyncio
import logging
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes
)

from config import BOT_TOKEN, ADMIN_IDS, EXPIRY_DAYS
from database import db
from keyboards import (
    get_main_reply_keyboard,
    get_subjects_keyboard,
    get_classes_keyboard,
    get_admin_keyboard
)

# Импорт хэндлеров
from handlers.common import cmd_start, cmd_help, show_profile, show_public_stats
from handlers.catalog import (
    start_catalog,
    on_subject_selected,
    on_class_selected,
    on_variant_page,
    show_answers_list,
    on_vote,
    on_report
)
from handlers.publish import (
    start_publish,
    on_quick_publish,
    on_pub_subject_selected,
    on_pub_class_selected,
    on_pub_variant_selected,
    on_pub_custom_variant,
    on_pub_cancel,
    handle_publish_text,
    handle_publish_photo
)
from handlers.admin import (
    cmd_admin,
    on_admin_stats,
    on_admin_reports,
    on_admin_mod_action,
    on_admin_cleanup,
    on_admin_broadcast_prompt,
    on_admin_ban_menu,
    on_admin_subjects_menu,
    handle_admin_text
)

# Настройка логирования
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ================== ОБРАБОТЧИК ПОИСКА ==================
async def start_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Запуск режима поиска ответов по слову."""
    context.user_data["state"] = "searching"
    text = (
        "🔍 *Поиск ответов по ключевому слову*\n\n"
        "Введите предмет, тему, класс или текст задания/ответа.\n\n"
        "Например: `Биология 8 класс`, `квадратные уравнения`, `Вариант 2`, `Химия`"
    )
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(text, parse_mode="Markdown")
    else:
        await update.message.reply_text(text, parse_mode="Markdown")

async def perform_search(update: Update, context: ContextTypes.DEFAULT_TYPE, query_text: str):
    """Выполнение поиска и вывод результатов."""
    results = db.search_answers(query_text)
    if not results:
        await update.message.reply_text(
            f"😔 По запросу «*{query_text}*» ничего не найдено.\n\n"
            f"Попробуйте изменить запрос или найдите нужный предмет через «📚 Смотреть ответы».",
            parse_mode="Markdown"
        )
        return

    msg = f"🔍 *Результаты поиска по «{query_text}» ({len(results)} шт.):*\n\n"
    for i, ans in enumerate(results[:8], 1):
        subj = ans.get("subject")
        cl = ans.get("class_num")
        var = ans.get("variant")
        text_preview = (ans.get("text") or "Фото-ответ")[:60]
        likes = len(ans.get("likes", []))
        msg += f"{i}. 📚 *{subj} {cl} кл.* ({var})\n📝 _{text_preview}..._ (👍 {likes})\n\n"

    keyboard = [
        [InlineKeyboardButton("📚 Открыть каталог", callback_data="nav_back_subjects")],
        [InlineKeyboardButton("🔍 Искать снова", callback_data="start_search")]
    ]
    await update.message.reply_text(msg, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# ================== КОМАНДА ОТМЕНЫ ==================
async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Сброс всех активных состояний."""
    context.user_data.clear()
    is_adm = update.effective_user.id in ADMIN_IDS if update.effective_user else False
    await update.message.reply_text(
        "✅ Действие отменено. Главное меню:",
        reply_markup=get_main_reply_keyboard(is_admin=is_adm)
    )

# ================== МАРШРУТИЗАЦИЯ ТЕКСТОВЫХ СООБЩЕНИЙ ==================
async def on_text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Главный диспетчер текстовых сообщений."""
    user = update.effective_user
    if not user:
        return

    # Проверка на бан
    if db.is_user_banned(user.id):
        await update.message.reply_text("🚫 Ваш аккаунт заблокирован за нарушение правил.")
        return

    text = update.message.text.strip()

    # 1. Обработка кнопок ReplyKeyboard
    if text == "📚 Смотреть ответы":
        context.user_data.pop("state", None)
        await start_catalog(update, context)
        return
    elif text == "📝 Выложить ответ":
        context.user_data.pop("state", None)
        await start_publish(update, context)
        return
    elif text == "🔍 Поиск ответа":
        await start_search(update, context)
        return
    elif text == "📊 Статистика":
        context.user_data.pop("state", None)
        await show_public_stats(update, context)
        return
    elif text == "👤 Мой профиль":
        context.user_data.pop("state", None)
        await show_profile(update, context)
        return
    elif text == "ℹ️ О боте":
        context.user_data.pop("state", None)
        await cmd_help(update, context)
        return
    elif text == "⚙️ Админ-панель":
        context.user_data.pop("state", None)
        await cmd_admin(update, context)
        return

    # 2. Проверка состояния админа
    if await handle_admin_text(update, context):
        return

    # 3. Проверка режима поиска
    if context.user_data.get("state") == "searching":
        context.user_data.pop("state", None)
        await perform_search(update, context, text)
        return

    # 4. Проверка мастера публикации
    if await handle_publish_text(update, context):
        return

    # Если ничего не подошло
    is_adm = user.id in ADMIN_IDS
    await update.message.reply_text(
        "❓ Пожалуйста, воспользуйтесь кнопками меню или напишите подпись для публикации ответа, например:\n"
        "`Математика ; 7 класс ; Вариант 3`",
        reply_markup=get_main_reply_keyboard(is_admin=is_adm),
        parse_mode="Markdown"
    )

# ================== ОБРАБОТЧИК ФОТО ==================
async def on_photo_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Главный диспетчер фото-сообщений."""
    user = update.effective_user
    if not user:
        return

    if db.is_user_banned(user.id):
        await update.message.reply_text("🚫 Ваш аккаунт заблокирован за нарушение правил.")
        return

    await handle_publish_photo(update, context)

# ================== ГЛАВНЫЙ ДИСПЕТЧЕР CALLBACK QUERY ==================
async def on_callback_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Маршрутизатор всех инлайн-кнопок."""
    query = update.callback_query
    data = query.data
    user = update.effective_user

    if db.is_user_banned(user.id):
        await query.answer("🚫 Ваш аккаунт заблокирован.", show_alert=True)
        return

    # Каталог
    if data == "cat_catalog" or data == "nav_back_subjects":
        await start_catalog(update, context)
    elif data.startswith("cat_subj:"):
        await on_subject_selected(update, context)
    elif data.startswith("cat_class:"):
        await on_class_selected(update, context)
    elif data.startswith("cat_vpage:"):
        await on_variant_page(update, context)
    elif data.startswith("cat_show:") or data.startswith("cat_all:"):
        await show_answers_list(update, context)
    
    # Голосование и жалобы
    elif data.startswith("vote:"):
        await on_vote(update, context)
    elif data.startswith("report:"):
        await on_report(update, context)

    # Публикация
    elif data == "pub_start":
        await start_publish(update, context)
    elif data.startswith("pub_quick:"):
        await on_quick_publish(update, context)
    elif data.startswith("pub_subj:"):
        await on_pub_subject_selected(update, context)
    elif data.startswith("pub_class:"):
        await on_pub_class_selected(update, context)
    elif data.startswith("pub_var:"):
        await on_pub_variant_selected(update, context)
    elif data.startswith("pub_var_custom:"):
        await on_pub_custom_variant(update, context)
    elif data == "pub_cancel":
        await on_pub_cancel(update, context)

    # Поиск
    elif data == "start_search":
        await start_search(update, context)

    # Админка
    elif data == "adm_main":
        await cmd_admin(update, context)
    elif data == "adm_stats":
        await on_admin_stats(update, context)
    elif data == "adm_reports":
        await on_admin_reports(update, context)
    elif (data.startswith("adm_del_ans:") or
          data.startswith("adm_ban_author:") or
          data.startswith("adm_approve_ans:")):
        await on_admin_mod_action(update, context)
    elif data == "adm_cleanup":
        await on_admin_cleanup(update, context)
    elif data == "adm_broadcast":
        await on_admin_broadcast_prompt(update, context)
    elif data == "adm_ban_menu":
        await on_admin_ban_menu(update, context)
    elif data == "adm_subjects":
        await on_admin_subjects_menu(update, context)
    elif data == "adm_close":
        await query.answer()
        await query.edit_message_text("❌ Админ-панель закрыта.")

    # Навигация Домой
    elif data == "nav_home":
        await query.answer()
        is_adm = user.id in ADMIN_IDS
        await query.message.reply_text(
            "🏠 Вы вернулись в главное меню:",
            reply_markup=get_main_reply_keyboard(is_admin=is_adm)
        )
    else:
        await query.answer()

# ================== ФОНОВАЯ ОЧИСТКА ОТВЕТОВ СТАРШЕ 7 ДНЕЙ ==================
async def clean_expired_answers_job(context: ContextTypes.DEFAULT_TYPE):
    """Фоновая задача, запускаемая каждые 15 минут для очистки ответов старше 7 дней."""
    try:
        deleted = db.clean_expired_answers()
        if deleted > 0:
            logger.info(f"[Автоочистка] Удалено {deleted} устаревших ответов (> {EXPIRY_DAYS} дней).")
    except Exception as e:
        logger.error(f"Ошибка в фоновой автоочистке: {e}")

# ================== ТОЧКА ВХОДА ==================
def main():
    """Запуск бота."""
    print("🚀 Инициализация Telegram-бота...")
    
    # Создаем экземпляр приложения
    app = Application.builder().token(BOT_TOKEN).build()

    # Регистрация команд
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CommandHandler("publish", start_publish))
    app.add_handler(CommandHandler("catalog", start_catalog))
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    app.add_handler(CommandHandler("done", cmd_cancel))

    # Регистрация обработчиков CallbackQuery
    app.add_handler(CallbackQueryHandler(on_callback_query))

    # Регистрация обработчиков сообщений
    app.add_handler(MessageHandler(filters.PHOTO, on_photo_message))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text_message))

    # Настройка периодической автоочистки каждые 15 минут (900 секунд)
    if app.job_queue:
        app.job_queue.run_repeating(clean_expired_answers_job, interval=900, first=10)
        print("⏰ Фоновая автоочистка ответов старше 7 дней активирована (каждые 15 мин).")
    else:
        print("⚠️ JobQueue не активна, очистка будет производиться при каждом запросе к БД.")

    stats = db.get_statistics()
    print("=" * 50)
    print("✅ БОТ УСПЕШНО ЗАПУЩЕН И ГОТОВ К РАБОТЕ!")
    print(f"👥 Пользователей в базе: {stats['total_users']}")
    print(f"📚 Активных ответов: {stats['total_active_answers']}")
    print(f"⏳ Срок хранения ответов: {EXPIRY_DAYS} дней")
    print(f"🛡️ Модерация и фильтр спама: ВКЛЮЧЕНЫ")
    print(f"⚙️ Админ-панель: /admin")
    print("=" * 50)

    # Запуск Polling
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
