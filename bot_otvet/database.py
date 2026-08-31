import os
import json
import uuid
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from config import DATA_FILE, EXPIRY_DAYS, DISLIKE_THRESHOLD, REPORT_THRESHOLD, DEFAULT_SUBJECTS

logger = logging.getLogger(__name__)

class Database:
    def __init__(self, file_path: str = DATA_FILE):
        self.file_path = file_path
        self.data: Dict[str, Any] = {
            "users": {},
            "answers": [],
            "subjects": list(DEFAULT_SUBJECTS),
            "banned_users": [],
            "stats": {
                "total_published_all_time": 0
            }
        }
        self.load()

    def load(self):
        """Загрузка данных из JSON файла."""
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                    if content:
                        loaded = json.loads(content)
                        # Убедимся в наличии всех базовых ключей
                        self.data["users"] = loaded.get("users", {})
                        self.data["answers"] = loaded.get("answers", [])
                        self.data["subjects"] = loaded.get("subjects", list(DEFAULT_SUBJECTS))
                        self.data["banned_users"] = loaded.get("banned_users", [])
                        self.data["stats"] = loaded.get("stats", {"total_published_all_time": 0})
            except Exception as e:
                logger.error(f"Ошибка загрузки базы данных: {e}")
        else:
            self.save()
        
        # Сразу очищаем просроченные ответы при старте
        self.clean_expired_answers()

    def save(self):
        """Атомарное сохранение базы данных."""
        temp_file = f"{self.file_path}.tmp"
        try:
            with open(temp_file, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            if os.path.exists(self.file_path):
                os.replace(temp_file, self.file_path)
            else:
                os.rename(temp_file, self.file_path)
        except Exception as e:
            logger.error(f"Ошибка сохранения базы данных: {e}")
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except Exception:
                    pass

    # ================== РАБОТА С ПОЛЬЗОВАТЕЛЯМИ ==================
    def get_or_create_user(self, user_id: int, full_name: str, username: Optional[str] = None) -> Dict[str, Any]:
        uid = str(user_id)
        now_str = datetime.now().isoformat()
        if uid not in self.data["users"]:
            self.data["users"][uid] = {
                "id": user_id,
                "name": full_name,
                "username": username or "",
                "created_at": now_str,
                "total_answers": 0,
                "likes_received": 0,
                "dislikes_received": 0,
                "is_banned": False
            }
            self.save()
        else:
            # Обновляем имя/юзернейм если изменились
            self.data["users"][uid]["name"] = full_name
            if username is not None:
                self.data["users"][uid]["username"] = username
        return self.data["users"][uid]

    def is_user_banned(self, user_id: int) -> bool:
        uid = str(user_id)
        if user_id in self.data.get("banned_users", []) or uid in [str(x) for x in self.data.get("banned_users", [])]:
            return True
        user = self.data["users"].get(uid)
        return bool(user and user.get("is_banned"))

    def ban_user(self, user_id: int, reason: str = "") -> bool:
        uid = str(user_id)
        if user_id not in self.data["banned_users"]:
            self.data["banned_users"].append(user_id)
        if uid in self.data["users"]:
            self.data["users"][uid]["is_banned"] = True
            self.data["users"][uid]["ban_reason"] = reason
        self.save()
        return True

    def unban_user(self, user_id: int) -> bool:
        uid = str(user_id)
        self.data["banned_users"] = [x for x in self.data["banned_users"] if str(x) != uid]
        if uid in self.data["users"]:
            self.data["users"][uid]["is_banned"] = False
        self.save()
        return True

    # ================== РАБОТА С ПРЕДМЕТАМИ ==================
    def get_subjects(self) -> List[str]:
        return self.data.get("subjects", list(DEFAULT_SUBJECTS))

    def add_subject(self, subject: str) -> bool:
        subject = subject.strip()
        if not subject:
            return False
        if subject not in self.data["subjects"]:
            self.data["subjects"].append(subject)
            self.save()
            return True
        return False

    def remove_subject(self, subject: str) -> bool:
        if subject in self.data["subjects"]:
            self.data["subjects"].remove(subject)
            self.save()
            return True
        return False

    # ================== РАБОТА С ОТВЕТАМИ ==================
    def clean_expired_answers(self) -> int:
        """Удаляет ответы старше EXPIRY_DAYS (7 дней) или превысившие лимит дизлайков."""
        now = datetime.now()
        deleted_count = 0
        valid_answers = []

        for ans in self.data.get("answers", []):
            try:
                created_at = datetime.fromisoformat(ans.get("created_at", now.isoformat()))
                age_days = (now - created_at).total_seconds() / 86400.0
                dislikes_count = len(ans.get("dislikes", []))
                
                # Удаляем если старше 7 дней или 7+ дизлайков
                if age_days >= EXPIRY_DAYS or dislikes_count >= DISLIKE_THRESHOLD:
                    deleted_count += 1
                    continue
                valid_answers.append(ans)
            except Exception as e:
                logger.error(f"Ошибка при проверке срока ответа: {e}")
                valid_answers.append(ans)

        if deleted_count > 0 or len(valid_answers) != len(self.data.get("answers", [])):
            self.data["answers"] = valid_answers
            self.save()
            logger.info(f"Очищено {deleted_count} устаревших/задизлайканных ответов.")
        return deleted_count

    def add_answer(
        self,
        subject: str,
        class_num: int,
        variant: str,
        answer_type: str,
        text: str,
        photo_id: Optional[str],
        author_id: int,
        author_name: str
    ) -> Dict[str, Any]:
        """Добавление нового ответа."""
        self.clean_expired_answers()
        answer_id = f"ans_{int(datetime.now().timestamp())}_{uuid.uuid4().hex[:6]}"
        
        answer_obj = {
            "id": answer_id,
            "subject": subject.strip(),
            "class_num": int(class_num),
            "variant": variant.strip() if variant.strip() else "Без варианта",
            "type": answer_type,  # 'text' | 'photo'
            "text": text.strip(),
            "photo_id": photo_id,
            "author_id": author_id,
            "author_name": author_name,
            "created_at": datetime.now().isoformat(),
            "likes": [],
            "dislikes": [],
            "reports": [],
            "is_hidden": False
        }

        self.data["answers"].insert(0, answer_obj)
        self.data["stats"]["total_published_all_time"] = self.data["stats"].get("total_published_all_time", 0) + 1
        
        # Обновляем статистику пользователя
        uid = str(author_id)
        if uid in self.data["users"]:
            self.data["users"][uid]["total_answers"] = self.data["users"][uid].get("total_answers", 0) + 1
        
        self.save()
        return answer_obj

    def get_answer_by_id(self, answer_id: str) -> Optional[Dict[str, Any]]:
        for ans in self.data.get("answers", []):
            if ans.get("id") == answer_id:
                return ans
        return None

    def delete_answer(self, answer_id: str) -> bool:
        initial_len = len(self.data["answers"])
        self.data["answers"] = [ans for ans in self.data["answers"] if ans.get("id") != answer_id]
        if len(self.data["answers"]) < initial_len:
            self.save()
            return True
        return False

    def get_variants_for_class(self, subject: str, class_num: int) -> List[Tuple[str, int]]:
        """Возвращает список вариантов и количество ответов в них для заданного предмета и класса."""
        self.clean_expired_answers()
        variants_dict: Dict[str, int] = {}
        
        for ans in self.data.get("answers", []):
            if ans.get("is_hidden"):
                continue
            if ans.get("subject", "").lower() == subject.lower() and int(ans.get("class_num", 0)) == int(class_num):
                v = ans.get("variant", "Без варианта")
                variants_dict[v] = variants_dict.get(v, 0) + 1
        
        # Сортируем: варианты с номерами (Вариант 1, Вариант 2), затем остальные
        def sort_key(v_name: str):
            digits = "".join(filter(str.isdigit, v_name))
            if digits:
                return (0, int(digits), v_name)
            if v_name.lower() == "без варианта" or v_name.lower() == "общий":
                return (2, 0, v_name)
            return (1, 0, v_name)

        sorted_variants = sorted(variants_dict.items(), key=lambda item: sort_key(item[0]))
        return sorted_variants

    def get_answers(
        self,
        subject: str,
        class_num: int,
        variant: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Получение списка ответов с фильтрацией."""
        self.clean_expired_answers()
        results = []
        for ans in self.data.get("answers", []):
            if ans.get("is_hidden"):
                continue
            if ans.get("subject", "").lower() != subject.lower():
                continue
            if int(ans.get("class_num", 0)) != int(class_num):
                continue
            if variant is not None and ans.get("variant", "").lower() != variant.lower():
                continue
            results.append(ans)
        return results

    def search_answers(self, query: str) -> List[Dict[str, Any]]:
        """Поиск ответов по ключевому слову."""
        self.clean_expired_answers()
        query = query.lower().strip()
        if not query:
            return []
        
        results = []
        for ans in self.data.get("answers", []):
            if ans.get("is_hidden"):
                continue
            # Ищем в тексте, предмете, варианте, авторе
            combined = f"{ans.get('subject', '')} {ans.get('class_num', '')} {ans.get('variant', '')} {ans.get('text', '')} {ans.get('author_name', '')}".lower()
            if query in combined:
                results.append(ans)
        return results

    # ================== ЛАЙКИ, ДИЗЛАЙКИ, ЖАЛОБЫ ==================
    def vote_answer(self, answer_id: str, user_id: int, vote_type: str) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Голосование за ответ: 'like' или 'dislike'.
        Возвращает (success, message, answer_data).
        """
        ans = self.get_answer_by_id(answer_id)
        if not ans:
            return False, "Ответ не найден или уже удален.", {}

        uid = int(user_id)
        likes: List[int] = ans.setdefault("likes", [])
        dislikes: List[int] = ans.setdefault("dislikes", [])
        author_uid = str(ans.get("author_id", ""))

        # Проверяем текущий голос
        if vote_type == "like":
            if uid in likes:
                likes.remove(uid)
                msg = "Вы убрали свой лайк."
            else:
                likes.append(uid)
                if uid in dislikes:
                    dislikes.remove(uid)
                msg = "Спасибо за лайк! 👍"
        elif vote_type == "dislike":
            if uid in dislikes:
                dislikes.remove(uid)
                msg = "Вы убрали свой дизлайк."
            else:
                dislikes.append(uid)
                if uid in likes:
                    likes.remove(uid)
                msg = "Вы поставили дизлайк. 👎"
        else:
            return False, "Неверный тип голоса.", ans

        # Обновляем статистику автора
        if author_uid in self.data["users"]:
            # Пересчитываем суммарные лайки/дизлайки автора
            total_likes = 0
            total_dislikes = 0
            for a in self.data.get("answers", []):
                if str(a.get("author_id")) == author_uid:
                    total_likes += len(a.get("likes", []))
                    total_dislikes += len(a.get("dislikes", []))
            self.data["users"][author_uid]["likes_received"] = total_likes
            self.data["users"][author_uid]["dislikes_received"] = total_dislikes

        # Проверка порога дизлайков для автоудаления
        if len(dislikes) >= DISLIKE_THRESHOLD:
            self.delete_answer(answer_id)
            return True, f"Ответ набрал {len(dislikes)} дизлайков и был удален.", {}

        self.save()
        return True, msg, ans

    def report_answer(self, answer_id: str, user_id: int, reason: str = "Спам / рисунок") -> Tuple[bool, str]:
        """Отправка жалобы на ответ."""
        ans = self.get_answer_by_id(answer_id)
        if not ans:
            return False, "Ответ не найден."

        reports = ans.setdefault("reports", [])
        # Проверяем, не жаловался ли уже этот пользователь
        for rep in reports:
            if rep.get("user_id") == user_id:
                return False, "Вы уже отправили жалобу на этот ответ."

        reports.append({
            "user_id": user_id,
            "reason": reason,
            "date": datetime.now().isoformat()
        })

        if len(reports) >= REPORT_THRESHOLD:
            ans["is_hidden"] = True
            msg = "Спасибо за бдительность! Жалоба отправлена. Ответ временно скрыт и ожидает проверки модератором."
        else:
            msg = "Спасибо за бдительность! Ваша жалоба отправлена на проверку модераторам."

        self.save()
        return True, msg

    def get_reported_answers(self) -> List[Dict[str, Any]]:
        """Возвращает список ответов, на которые есть жалобы."""
        self.clean_expired_answers()
        results = []
        for ans in self.data.get("answers", []):
            if ans.get("reports") and len(ans.get("reports")) > 0:
                results.append(ans)
        return results

    def clear_reports_for_answer(self, answer_id: str) -> bool:
        """Одобрить ответ (снять жалобы и вернуть видимость)."""
        ans = self.get_answer_by_id(answer_id)
        if ans:
            ans["reports"] = []
            ans["is_hidden"] = False
            self.save()
            return True
        return False

    # ================== СТАТИСТИКА ==================
    def get_statistics(self) -> Dict[str, Any]:
        """Сбор подробной статистики бота."""
        self.clean_expired_answers()
        now = datetime.now()
        day_ago = now - timedelta(days=1)
        week_ago = now - timedelta(days=7)

        total_users = len(self.data.get("users", {}))
        new_users_24h = 0
        for u in self.data.get("users", {}).values():
            try:
                created = datetime.fromisoformat(u.get("created_at", now.isoformat()))
                if created >= day_ago:
                    new_users_24h += 1
            except Exception:
                pass

        active_answers = self.data.get("answers", [])
        total_active_answers = len(active_answers)
        
        # Статистика по предметам
        subject_stats: Dict[str, int] = {}
        # Статистика по классам
        class_stats: Dict[int, int] = {i: 0 for i in range(1, 12)}
        
        for ans in active_answers:
            subj = ans.get("subject", "Другое")
            c = int(ans.get("class_num", 0))
            subject_stats[subj] = subject_stats.get(subj, 0) + 1
            if 1 <= c <= 11:
                class_stats[c] = class_stats.get(c, 0) + 1

        # Топ пользователей по ответам
        users_list = list(self.data.get("users", {}).values())
        top_users = sorted(users_list, key=lambda x: x.get("total_answers", 0), reverse=True)[:10]

        return {
            "total_users": total_users,
            "new_users_24h": new_users_24h,
            "total_active_answers": total_active_answers,
            "total_published_all_time": self.data.get("stats", {}).get("total_published_all_time", total_active_answers),
            "banned_users_count": len(self.data.get("banned_users", [])),
            "reported_answers_count": len(self.get_reported_answers()),
            "subject_stats": subject_stats,
            "class_stats": class_stats,
            "top_users": top_users
        }

# Создаем глобальный синглтон базы данных
db = Database()
