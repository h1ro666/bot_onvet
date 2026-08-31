import re
from typing import Tuple, Optional

# Запрещенные ссылки и спам-паттерны
SPAM_URL_PATTERN = re.compile(
    r'(https?://[^\s]+|t\.me/[^\s]+|telegram\.me/[^\s]+|vk\.com/[^\s]+|@[a-zA-Z0-9_]{4,})',
    re.IGNORECASE
)

# Паттерны для распознавания структуры ответов контрольных:
# Примеры:
# 1) а; 2) б
# 1. А 2. В 3. Г
# №1: 15; №2: 40
# 1 - в, 2 - г
# 1а 2б 3в 4г
# Задание 1: ответ...
ANSWER_STRUCTURE_PATTERNS = [
    r'\b\d+\s*[\)\.\:\-\–]\s*[а-яa-z0-9\-\+\=\/\,\.\s]{1,}', # 1) а или 1. б или 1- 42
    r'№\s*\d+',                                              # №1, № 2
    r'задани[ея]\s*\d+',                                     # задание 1
    r'задач[аеи]\s*\d+',                                     # задача 1
    r'вопрос\s*\d+',                                         # вопрос 1
    r'\b[1-9]\s*[а-яa-z]\b',                                 # 1а, 2б, 3в
    r'\b[а-яa-z]\s*[\)\.\-]\s*\d+',                          # а) 12, б) 34
    r'[\d\w]+\s*=\s*[\d\w]+',                                # x = 5, a = 12
]

# Проверка на бессмысленный повтор одинаковых символов (например "аааааааа", "11111111111111")
REPEATED_CHARS_PATTERN = re.compile(r'(.)\1{6,}')

# Список грубых нецензурных слов / спама для фильтрации
BAD_WORDS = [
    "хуй", "пизд", "ебат", "ебан", "бляд", "сука", "мудак", "пидор", "говно", "залуп", "чмо"
]

def validate_text_answer(text: str) -> Tuple[bool, str]:
    """
    Проверяет текст ответа на корректность, осмысленность и отсутствие спама.
    Возвращает (is_valid, error_or_warning_message).
    """
    if not text or not text.strip():
        return False, "❌ Текст ответа не может быть пустым."

    text_cleaned = text.strip()

    # Проверка длины
    if len(text_cleaned) < 2:
        return False, "❌ Текст ответа слишком короткий. Напишите полноценные ответы."

    if len(text_cleaned) > 4000:
        return False, "❌ Текст ответа слишком длинный (максимум 4000 символов)."

    # Проверка на спам-ссылки и рекламу сторонних каналов
    if SPAM_URL_PATTERN.search(text_cleaned):
        return False, "❌ Запрещено отправлять рекламные ссылки и контакты других каналов."

    # Проверка на флуд повторяющимися символами
    if REPEATED_CHARS_PATTERN.search(text_cleaned):
        return False, "❌ Текст содержит повторяющийся бессмысленный набор символов."

    # Проверка на нецензурную лексику
    lower_text = text_cleaned.lower()
    for bad_word in BAD_WORDS:
        if bad_word in lower_text:
            return False, "❌ Нецензурная лексика запрещена в ответах. Пожалуйста, соблюдайте приличия."

    # Проверка на структуру ответов контрольной/проверочной
    # Если текст длинный (> 30 символов) и содержит буквы и цифры - принимаем как развернутый ответ
    has_answer_structure = False
    for pat in ANSWER_STRUCTURE_PATTERNS:
        if re.search(pat, lower_text, re.IGNORECASE):
            has_answer_structure = True
            break

    # Дополнительная эвристика: наличие цифр и букв или знаков препинания
    has_digits = any(c.isdigit() for c in text_cleaned)
    has_letters = any(c.isalpha() for c in text_cleaned)

    if not has_answer_structure:
        # Если нет явного "1) а", но есть достаточный развернутый текст с цифрами/словами
        if len(text_cleaned) >= 8 and (has_digits or has_letters):
            has_answer_structure = True

    if not has_answer_structure:
        return False, (
            "⚠️ Пожалуйста, оформите ответ понятно!\n\n"
            "Пример правильного формата:\n"
            "`1) а; 2) в; 3) 42; 4) г`\n"
            "или `№1 - 12, №2 - 4.5, №3 - в`"
        )

    return True, ""


def validate_photo_metadata(width: int, height: int, file_size: Optional[int] = None) -> Tuple[bool, str]:
    """
    Проверяет параметры фотографии перед публикацией.
    """
    # Минимальное разрешение (защита от мелких аватар / иконок-смайликов)
    if width < 120 or height < 120:
        return False, "❌ Разрешение фото слишком маленькое. Фотография с ответами должна быть четкой и читаемой."

    # Проверка на экстремальные пропорции (например, тонкая полоска 1x500)
    aspect_ratio = width / max(height, 1)
    if aspect_ratio > 10.0 or aspect_ratio < 0.1:
        return False, "❌ Некорректный формат изображения."

    return True, ""
