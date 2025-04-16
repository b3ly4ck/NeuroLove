from db.users_db import (
    SessionLocal, Base, engine,
    User, Message, ActiveUser, ActiveMatch, MatchHistory,
    UserRating, UserEmbedding, UserTranscription
)
import logging
from sqlalchemy import text

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def clear_database():
    """Очищает все таблицы в базе данных"""
    with SessionLocal() as session:
        try:
            logger.info("Начинаем очистку базы данных...")
            
            # Отключаем проверку внешних ключей
            session.execute(text("PRAGMA foreign_keys=OFF"))
            
            # Получаем список всех таблиц
            tables = Base.metadata.tables.keys()
            logger.info(f"Найдены таблицы: {', '.join(tables)}")
            
            # Очищаем каждую таблицу
            for table in tables:
                session.execute(text(f"DELETE FROM {table}"))
                logger.info(f"Таблица {table} очищена")
            
            session.commit()
            logger.info("База данных успешно очищена")
            
        except Exception as e:
            logger.error(f"Ошибка при очистке базы данных: {e}")
            session.rollback()
        finally:
            # Включаем проверку внешних ключей обратно
            session.execute(text("PRAGMA foreign_keys=ON"))
            session.commit()

if __name__ == "__main__":
    clear_database() 