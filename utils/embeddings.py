import os
import logging
import numpy as np
import pickle
import torch
from datetime import datetime, timezone
from sentence_transformers import SentenceTransformer
from db.users_db import SessionLocal, UserEmbedding, User

# Настройка логирования
logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

class EmbeddingManager:
    """Управляет созданием, сохранением и удалением эмбедингов пользователей"""
    
    def __init__(self, model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"):
        """
        Инициализирует менеджер эмбедингов с заданной моделью.
        
        Args:
            model_name (str): Имя модели для генерации эмбедингов. По умолчанию используется 
                             многоязычная модель, хорошо работающая с русским языком.
        """
        logger.info(f"Инициализация EmbeddingManager с моделью: {model_name}")
        try:
            self.model = SentenceTransformer(model_name)
            self.dimension = self.model.get_sentence_embedding_dimension()
            logger.info(f"Модель успешно загружена. Размерность эмбедингов: {self.dimension}")
        except Exception as e:
            logger.error(f"Ошибка загрузки модели: {e}")
            raise
    
    def generate_embedding(self, text):
        """
        Генерирует эмбединг из текста.
        
        Args:
            text (str): Текст для создания эмбединга
            
        Returns:
            numpy.ndarray: Вектор эмбединга или None в случае ошибки
        """
        if not text or not isinstance(text, str):
            logger.warning(f"Невозможно создать эмбединг из пустого или некорректного текста: {text}")
            return None
        
        logger.info(f"Генерация эмбединга из текста длиной {len(text)} символов")
        try:
            # Преобразуем текст в эмбединг
            embedding = self.model.encode(text, convert_to_numpy=True)
            logger.info(f"Эмбединг успешно создан, форма: {embedding.shape}")
            return embedding
        except Exception as e:
            logger.error(f"Ошибка создания эмбединга: {e}")
            return None
    
    def save_user_embedding(self, user_id, text, embedding_type='voice'):
        """
        Сохраняет или обновляет эмбединг пользователя в базе данных.
        
        Args:
            user_id (int): Идентификатор пользователя
            text (str): Исходный текст для эмбединга
            embedding_type (str): Тип эмбединга ('voice' или 'video')
            
        Returns:
            bool: True если операция успешна, иначе False
        """
        logger.info(f"Сохранение эмбединга для пользователя {user_id} (тип: {embedding_type})")
        
        # Проверяем существование пользователя
        with SessionLocal() as session:
            user = session.query(User).filter(User.user_id == user_id).first()
            if not user:
                logger.error(f"Пользователь с ID {user_id} не найден")
                return False
        
        # Генерируем эмбединг
        embedding = self.generate_embedding(text)
        if embedding is None:
            logger.error(f"Не удалось создать эмбединг для пользователя {user_id}")
            return False
        
        try:
            # Сериализуем эмбединг
            embedding_bytes = pickle.dumps(embedding)
            logger.info(f"Эмбединг сериализован, размер: {len(embedding_bytes)} байт")
            
            with SessionLocal() as session:
                # Проверяем, существует ли уже эмбединг для пользователя
                existing_embedding = session.query(UserEmbedding).filter(
                    UserEmbedding.user_id == user_id
                ).first()
                
                if existing_embedding:
                    # Обновляем существующую запись
                    logger.info(f"Обновление существующего эмбединга для пользователя {user_id}")
                    existing_embedding.embedding_data = embedding_bytes
                    existing_embedding.source_text = text
                    existing_embedding.embedding_type = embedding_type
                    existing_embedding.updated_at = datetime.now(timezone.utc)
                else:
                    # Создаем новую запись
                    logger.info(f"Создание нового эмбединга для пользователя {user_id}")
                    new_embedding = UserEmbedding(
                        user_id=user_id,
                        embedding_data=embedding_bytes,
                        source_text=text,
                        embedding_type=embedding_type
                    )
                    session.add(new_embedding)
                
                session.commit()
                logger.info(f"Эмбединг для пользователя {user_id} успешно сохранен в БД")
                return True
                
        except Exception as e:
            logger.error(f"Ошибка при сохранении эмбединга в БД: {e}")
            return False
    
    def delete_user_embedding(self, user_id):
        """
        Удаляет эмбединг пользователя из базы данных.
        
        Args:
            user_id (int): Идентификатор пользователя
            
        Returns:
            bool: True если операция успешна, иначе False
        """
        logger.info(f"Удаление эмбединга для пользователя {user_id}")
        
        try:
            with SessionLocal() as session:
                result = session.query(UserEmbedding).filter(
                    UserEmbedding.user_id == user_id
                ).delete()
                
                session.commit()
                
                if result:
                    logger.info(f"Эмбединг для пользователя {user_id} успешно удален")
                    return True
                else:
                    logger.warning(f"Эмбединг для пользователя {user_id} не найден")
                    return False
                    
        except Exception as e:
            logger.error(f"Ошибка при удалении эмбединга: {e}")
            return False
    
    def get_user_embedding(self, user_id):
        """
        Получает эмбединг пользователя из базы данных.
        
        Args:
            user_id (int): Идентификатор пользователя
            
        Returns:
            tuple: (numpy.ndarray, str, str) - (эмбединг, исходный_текст, тип_эмбединга) или (None, None, None) в случае ошибки
        """
        logger.info(f"Получение эмбединга для пользователя {user_id}")
        
        try:
            with SessionLocal() as session:
                embedding_record = session.query(UserEmbedding).filter(
                    UserEmbedding.user_id == user_id
                ).first()
                
                if embedding_record:
                    # Десериализуем эмбединг
                    embedding = pickle.loads(embedding_record.embedding_data)
                    logger.info(f"Эмбединг успешно получен для пользователя {user_id}, тип: {embedding_record.embedding_type}")
                    return embedding, embedding_record.source_text, embedding_record.embedding_type
                else:
                    logger.warning(f"Эмбединг для пользователя {user_id} не найден")
                    return None, None, None
                    
        except Exception as e:
            logger.error(f"Ошибка при получении эмбединга: {e}")
            return None, None, None
            
    def find_similar_users(self, user_id, top_k=5, min_similarity=0.3):
        """
        Находит пользователей с наиболее похожими эмбедингами.
        
        Args:
            user_id (int): ID пользователя, для которого ищем похожие эмбединги
            top_k (int): Количество похожих пользователей для возврата
            min_similarity (float): Минимальный порог сходства (0-1)
            
        Returns:
            list: Список кортежей (user_id, score) с наиболее похожими пользователями
        """
        try:
            # Получаем эмбединг пользователя
            embedding, _, _ = self.get_user_embedding(user_id)
            if embedding is None:
                logger.error(f"Эмбединг для пользователя {user_id} не найден")
                return []
            
            # Преобразуем эмбединг в numpy массив для запроса
            query_vector = np.array([embedding]).astype('float32')
            
            # Получаем все эмбединги из базы данных (кроме текущего пользователя)
            with SessionLocal() as session:
                all_embeddings = session.query(UserEmbedding).filter(
                    UserEmbedding.user_id != user_id
                ).all()
                
                if not all_embeddings:
                    logger.info(f"Нет эмбедингов других пользователей для сравнения с {user_id}")
                    return []
                
                # Готовим массивы для эмбедингов и соответствующих user_id
                embedding_data = []
                user_ids = []
                
                for embed in all_embeddings:
                    try:
                        user_embedding = pickle.loads(embed.embedding_data)
                        embedding_data.append(user_embedding)
                        user_ids.append(embed.user_id)
                    except Exception as e:
                        logger.error(f"Ошибка при десериализации эмбединга для пользователя {embed.user_id}: {e}")
                
                if not embedding_data:
                    logger.warning(f"Не удалось получить ни одного эмбединга для сравнения")
                    return []
                
                # Создаем индекс FAISS для косинусного сходства
                import faiss
                
                # Создаем массив всех эмбедингов
                vectors = np.array(embedding_data).astype('float32')
                dimension = vectors.shape[1]
                
                # Создаем индекс для косинусного сходства
                index = faiss.IndexFlatIP(dimension)  # IP = inner product для косинусного сходства
                
                # Нормализуем векторы (необходимо для косинусного сходства)
                faiss.normalize_L2(vectors)
                faiss.normalize_L2(query_vector)
                
                # Добавляем векторы в индекс
                index.add(vectors)
                
                # Ищем top_k наиболее похожих эмбедингов
                k = min(top_k, len(user_ids))
                distances, indices = index.search(query_vector, k)
                
                # Формируем результат: список кортежей (user_id, score)
                results = []
                for i, idx in enumerate(indices[0]):
                    score = float(distances[0][i])  # Косинусное сходство (чем больше, тем лучше)
                    if score >= min_similarity:
                        results.append((user_ids[idx], score))
                
                logger.info(f"Найдено {len(results)} похожих пользователей для {user_id} с мин. сходством {min_similarity}")
                return results
                
        except Exception as e:
            logger.error(f"Ошибка при поиске похожих пользователей: {e}")
            import traceback
            traceback.print_exc()
            return []

# Синглтон менеджера эмбедингов
_embedding_manager = None

def get_embedding_manager():
    """
    Получает или создает экземпляр менеджера эмбедингов.
    
    Returns:
        EmbeddingManager: экземпляр менеджера эмбедингов
    """
    global _embedding_manager
    if _embedding_manager is None:
        logger.info("Создание нового экземпляра EmbeddingManager")
        _embedding_manager = EmbeddingManager()
    return _embedding_manager 

# Функция для тестирования работы эмбедингов
async def test_embeddings(user_id=None, test_text="Привет! Меня зовут Алексей, мне 30 лет, я люблю путешествовать и программировать."):
    """
    Тестирует создание, сохранение, получение и удаление эмбединга.
    
    Args:
        user_id (int, optional): ID пользователя для теста. Если None, тест выполняется без сохранения в БД.
        test_text (str, optional): Тестовый текст для создания эмбединга.
        
    Returns:
        bool: True если тест прошел успешно, иначе False
    """
    logger.info(f"[ТЕСТ ЭМБЕДИНГОВ] Начало теста с ID пользователя: {user_id}")
    
    try:
        # Инициализируем менеджер эмбедингов
        embedding_manager = get_embedding_manager()
        
        # 1. Генерируем эмбединг
        logger.info(f"[ТЕСТ ЭМБЕДИНГОВ] Шаг 1: Генерация эмбединга из текста: {test_text[:30]}...")
        embedding = embedding_manager.generate_embedding(test_text)
        
        if embedding is None:
            logger.error("[ТЕСТ ЭМБЕДИНГОВ] Ошибка: Не удалось создать эмбединг")
            return False
            
        logger.info(f"[ТЕСТ ЭМБЕДИНГОВ] Эмбединг успешно создан, форма: {embedding.shape}")
        
        # Если пользователь не указан, завершаем тест
        if user_id is None:
            logger.info("[ТЕСТ ЭМБЕДИНГОВ] Тест без ID пользователя успешно завершен")
            return True
            
        # 2. Проверяем существование пользователя
        with SessionLocal() as session:
            user = session.query(User).filter(User.user_id == user_id).first()
            if not user:
                logger.error(f"[ТЕСТ ЭМБЕДИНГОВ] Ошибка: Пользователь с ID {user_id} не найден")
                return False
                
        # 3. Сохраняем эмбединг
        logger.info(f"[ТЕСТ ЭМБЕДИНГОВ] Шаг 2: Сохранение эмбединга для пользователя {user_id}")
        result = embedding_manager.save_user_embedding(user_id, test_text, 'test')
        
        if not result:
            logger.error(f"[ТЕСТ ЭМБЕДИНГОВ] Ошибка: Не удалось сохранить эмбединг для пользователя {user_id}")
            return False
            
        logger.info(f"[ТЕСТ ЭМБЕДИНГОВ] Эмбединг успешно сохранен для пользователя {user_id}")
        
        # 4. Получаем эмбединг
        logger.info(f"[ТЕСТ ЭМБЕДИНГОВ] Шаг 3: Получение эмбединга для пользователя {user_id}")
        retrieved_embedding, source_text, embedding_type = embedding_manager.get_user_embedding(user_id)
        
        if retrieved_embedding is None:
            logger.error(f"[ТЕСТ ЭМБЕДИНГОВ] Ошибка: Не удалось получить эмбединг для пользователя {user_id}")
            return False
            
        logger.info(f"[ТЕСТ ЭМБЕДИНГОВ] Эмбединг успешно получен, форма: {retrieved_embedding.shape}, тип: {embedding_type}")
        
        # Проверяем, совпадают ли исходные и полученные данные
        if not np.array_equal(embedding, retrieved_embedding):
            logger.error("[ТЕСТ ЭМБЕДИНГОВ] Ошибка: Полученный эмбединг не совпадает с исходным")
            return False
            
        if source_text != test_text:
            logger.warning(f"[ТЕСТ ЭМБЕДИНГОВ] Предупреждение: Исходный текст не совпадает. Ожидалось: {test_text[:30]}..., Получено: {source_text[:30]}...")
            
        if embedding_type != 'test':
            logger.warning(f"[ТЕСТ ЭМБЕДИНГОВ] Предупреждение: Тип эмбединга не совпадает. Ожидалось: test, Получено: {embedding_type}")
            
        # 5. Удаляем эмбединг
        logger.info(f"[ТЕСТ ЭМБЕДИНГОВ] Шаг 4: Удаление эмбединга для пользователя {user_id}")
        result = embedding_manager.delete_user_embedding(user_id)
        
        if not result:
            logger.error(f"[ТЕСТ ЭМБЕДИНГОВ] Ошибка: Не удалось удалить эмбединг для пользователя {user_id}")
            return False
            
        logger.info(f"[ТЕСТ ЭМБЕДИНГОВ] Эмбединг успешно удален для пользователя {user_id}")
        
        # 6. Проверяем, что эмбединг действительно удален
        retrieved_embedding, _, _ = embedding_manager.get_user_embedding(user_id)
        
        if retrieved_embedding is not None:
            logger.error(f"[ТЕСТ ЭМБЕДИНГОВ] Ошибка: Эмбединг для пользователя {user_id} не был удален")
            return False
            
        logger.info(f"[ТЕСТ ЭМБЕДИНГОВ] Тест успешно завершен для пользователя {user_id}")
        return True
        
    except Exception as e:
        logger.error(f"[ТЕСТ ЭМБЕДИНГОВ] Критическая ошибка: {e}")
        return False 