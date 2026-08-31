import unittest
import os
import json
from datetime import datetime, timedelta
from database import Database
from validator import validate_text_answer, validate_photo_metadata
from handlers.publish import parse_signature_text

class TestBotCore(unittest.TestCase):
    def setUp(self):
        self.test_db_file = "test_answers.json"
        if os.path.exists(self.test_db_file):
            os.remove(self.test_db_file)
        self.db = Database(self.test_db_file)

    def tearDown(self):
        if os.path.exists(self.test_db_file):
            os.remove(self.test_db_file)
        if os.path.exists(f"{self.test_db_file}.tmp"):
            os.remove(f"{self.test_db_file}.tmp")

    def test_signature_parsing(self):
        # Проверка парсера подписи
        s, c, v = parse_signature_text("Математика ; 7 класс ; Вариант 3")
        self.assertEqual(s, "Математика")
        self.assertEqual(c, 7)
        self.assertEqual(v, "3")

        s, c, v = parse_signature_text("Биология ; 8 класс")
        self.assertEqual(s, "Биология")
        self.assertEqual(c, 8)
        self.assertEqual(v, "Без варианта")

        s, c, v = parse_signature_text("Русский язык ; 11 ; Вариант 2")
        self.assertEqual(s, "Русский язык")
        self.assertEqual(c, 11)
        self.assertEqual(v, "2")

    def test_text_validator(self):
        # Корректные ответы
        valid, _ = validate_text_answer("1) а; 2) в; 3) 42; 4) г")
        self.assertTrue(valid)

        valid, _ = validate_text_answer("№1: 15 см, №2: ответ Б, №3: 100")
        self.assertTrue(valid)

        valid, _ = validate_text_answer("1 - а\n2 - б\n3 - в\n4 - г")
        self.assertTrue(valid)

        # Некорректные / спам
        valid, msg = validate_text_answer("")
        self.assertFalse(valid)

        valid, msg = validate_text_answer("https://t.me/spambot заходи сюда")
        self.assertFalse(valid)

        valid, msg = validate_text_answer("аааааааааааааааа")
        self.assertFalse(valid)

    def test_photo_validator(self):
        # Валидные размеры
        valid, _ = validate_photo_metadata(800, 600)
        self.assertTrue(valid)

        # Слишком мелкая картинка
        valid, msg = validate_photo_metadata(50, 50)
        self.assertFalse(valid)

    def test_add_and_retrieve_answer(self):
        ans = self.db.add_answer(
            subject="Математика",
            class_num=7,
            variant="Вариант 3",
            answer_type="text",
            text="1) а; 2) в",
            photo_id=None,
            author_id=1234567,
            author_name="Алексей"
        )
        self.assertIsNotNone(ans["id"])
        self.assertEqual(ans["subject"], "Математика")
        self.assertEqual(ans["class_num"], 7)

        # Получение вариантов
        variants = self.db.get_variants_for_class("Математика", 7)
        self.assertEqual(len(variants), 1)
        self.assertEqual(variants[0][0], "Вариант 3")
        self.assertEqual(variants[0][1], 1)

        # Получение ответов
        answers = self.db.get_answers("Математика", 7, "Вариант 3")
        self.assertEqual(len(answers), 1)
        self.assertEqual(answers[0]["text"], "1) а; 2) в")

    def test_voting_and_dislike_threshold(self):
        ans = self.db.add_answer(
            subject="Физика",
            class_num=9,
            variant="Вариант 1",
            answer_type="text",
            text="1) 10 м/с; 2) 50 Дж",
            photo_id=None,
            author_id=100,
            author_name="Иван"
        )
        ans_id = ans["id"]

        # Лайк
        ok, msg, updated_ans = self.db.vote_answer(ans_id, 201, "like")
        self.assertTrue(ok)
        self.assertEqual(len(updated_ans["likes"]), 1)

        # 7 дизлайков подряд -> автоудаление
        for i in range(1, 8):
            ok, msg, updated_ans = self.db.vote_answer(ans_id, 1000 + i, "dislike")
        
        # Ответ должен быть удален
        found = self.db.get_answer_by_id(ans_id)
        self.assertIsNone(found)

    def test_expiry_cleanup_7_days(self):
        # Создаем старый ответ (8 дней назад)
        old_ans = self.db.add_answer(
            subject="Химия",
            class_num=8,
            variant="Вариант 1",
            answer_type="text",
            text="1) H2O; 2) NaCl",
            photo_id=None,
            author_id=300,
            author_name="Ольга"
        )
        # Свежий ответ
        new_ans = self.db.add_answer(
            subject="Химия",
            class_num=8,
            variant="Вариант 2",
            answer_type="text",
            text="1) CO2; 2) H2SO4",
            photo_id=None,
            author_id=301,
            author_name="Дмитрий"
        )

        # Имитируем, что первый ответ был создан 8 дней назад
        eight_days_ago = (datetime.now() - timedelta(days=8)).isoformat()
        for a in self.db.data["answers"]:
            if a["id"] == old_ans["id"]:
                a["created_at"] = eight_days_ago

        deleted = self.db.clean_expired_answers()
        self.assertEqual(deleted, 1)

        # Проверяем, что остался только свежий ответ
        remaining = self.db.get_answers("Химия", 8)
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0]["id"], new_ans["id"])

if __name__ == "__main__":
    unittest.main()
