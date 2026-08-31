from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from typing import List, Tuple, Optional
from database import db

def get_main_reply_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    """Главная клавиатура внизу экрана."""
    keyboard = [
        [KeyboardButton("📚 Смотреть ответы"), KeyboardButton("📝 Выложить ответ")],
        [KeyboardButton("🔍 Поиск ответа"), KeyboardButton("📊 Статистика")],
        [KeyboardButton("👤 Мой профиль"), KeyboardButton("ℹ️ О боте")]
    ]
    if is_admin:
        keyboard.append([KeyboardButton("⚙️ Админ-панель")])
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

def get_subjects_keyboard(action_prefix: str = "cat_subj") -> InlineKeyboardMarkup:
    """Клавиатура со списком предметов."""
    subjects = db.get_subjects()
    keyboard = []
    row = []
    for subj in subjects:
        row.append(InlineKeyboardButton(subj, callback_data=f"{action_prefix}:{subj}"))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    
    # Кнопка отмены / назад
    keyboard.append([InlineKeyboardButton("🔙 Главное меню", callback_data="nav_home")])
    return InlineKeyboardMarkup(keyboard)

def get_classes_keyboard(subject: str, action_prefix: str = "cat_class") -> InlineKeyboardMarkup:
    """Клавиатура выбора класса от 1 до 11."""
    keyboard = []
    row = []
    for cl in range(1, 12):
        row.append(InlineKeyboardButton(f"{cl} кл", callback_data=f"{action_prefix}:{subject}:{cl}"))
        if len(row) == 4:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    
    keyboard.append([InlineKeyboardButton("🔙 Назад к предметам", callback_data="nav_back_subjects")])
    return InlineKeyboardMarkup(keyboard)

def get_variants_keyboard(
    subject: str,
    class_num: int,
    variants: List[Tuple[str, int]],
    page: int = 1,
    per_page: int = 8
) -> InlineKeyboardMarkup:
    """Клавиатура со списком доступных вариантов для выбранного класса."""
    keyboard = []
    
    # Кнопка «Показать все варианты сразу» если ответов немного
    if variants:
        keyboard.append([InlineKeyboardButton("📖 Показать ВСЕ ответы для класса", callback_data=f"cat_all:{subject}:{class_num}")])
        
        # Пагинация вариантов
        total_pages = max(1, (len(variants) + per_page - 1) // per_page)
        start_idx = (page - 1) * per_page
        end_idx = start_idx + per_page
        current_variants = variants[start_idx:end_idx]

        for v_name, count in current_variants:
            btn_text = f"📄 {v_name} ({count} отв.)"
            keyboard.append([InlineKeyboardButton(btn_text, callback_data=f"cat_show:{subject}:{class_num}:{v_name}:0")])

        # Кнопки пагинации
        nav_row = []
        if page > 1:
            nav_row.append(InlineKeyboardButton("⬅️ Назад", callback_data=f"cat_vpage:{subject}:{class_num}:{page-1}"))
        if page < total_pages:
            nav_row.append(InlineKeyboardButton("Вперед ➡️", callback_data=f"cat_vpage:{subject}:{class_num}:{page+1}"))
        if nav_row:
            keyboard.append(nav_row)

    # Кнопка добавить свой ответ в этот класс
    keyboard.append([InlineKeyboardButton("➕ Добавить ответ в этот класс", callback_data=f"pub_quick:{subject}:{class_num}")])
    keyboard.append([InlineKeyboardButton(f"🔙 Назад к классам", callback_data=f"cat_subj:{subject}")])
    return InlineKeyboardMarkup(keyboard)

def get_answer_card_keyboard(
    answer_id: str,
    subject: str,
    class_num: int,
    variant: str,
    likes_count: int,
    dislikes_count: int,
    user_liked: bool = False,
    user_disliked: bool = False
) -> InlineKeyboardMarkup:
    """Клавиатура карточки ответа (лайк, дизлайк, пожаловаться)."""
    like_label = f"👍 {likes_count}" if not user_liked else f"💚 👍 {likes_count}"
    dislike_label = f"👎 {dislikes_count}" if not user_disliked else f"💔 👎 {dislikes_count}"

    keyboard = [
        [
            InlineKeyboardButton(like_label, callback_data=f"vote:like:{answer_id}"),
            InlineKeyboardButton(dislike_label, callback_data=f"vote:dislike:{answer_id}"),
            InlineKeyboardButton("⚠️ Пожаловаться", callback_data=f"report:{answer_id}")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_publish_variant_keyboard(subject: str, class_num: int) -> InlineKeyboardMarkup:
    """Клавиатура выбора варианта при публикации."""
    keyboard = [
        [
            InlineKeyboardButton("Вариант 1", callback_data=f"pub_var:{subject}:{class_num}:Вариант 1"),
            InlineKeyboardButton("Вариант 2", callback_data=f"pub_var:{subject}:{class_num}:Вариант 2")
        ],
        [
            InlineKeyboardButton("Вариант 3", callback_data=f"pub_var:{subject}:{class_num}:Вариант 3"),
            InlineKeyboardButton("Вариант 4", callback_data=f"pub_var:{subject}:{class_num}:Вариант 4")
        ],
        [
            InlineKeyboardButton("📄 Без варианта (общий)", callback_data=f"pub_var:{subject}:{class_num}:Без варианта")
        ],
        [
            InlineKeyboardButton("✏️ Ввести свой вариант вручную", callback_data=f"pub_var_custom:{subject}:{class_num}")
        ],
        [
            InlineKeyboardButton("🔙 Назад к классам", callback_data=f"pub_subj:{subject}")
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_admin_keyboard() -> InlineKeyboardMarkup:
    """Главное меню админ-панели."""
    keyboard = [
        [InlineKeyboardButton("📊 Полная статистика", callback_data="adm_stats")],
        [InlineKeyboardButton("🛡️ Жалобы на модерацию", callback_data="adm_reports")],
        [InlineKeyboardButton("📢 Рассылка пользователям", callback_data="adm_broadcast")],
        [InlineKeyboardButton("🚫 Бан / Разбан пользователя", callback_data="adm_ban_menu")],
        [InlineKeyboardButton("📚 Управление предметами", callback_data="adm_subjects")],
        [InlineKeyboardButton("🧹 Принудительная очистка (>7 дн)", callback_data="adm_cleanup")],
        [InlineKeyboardButton("❌ Закрыть админ-панель", callback_data="adm_close")]
    ]
    return InlineKeyboardMarkup(keyboard)
