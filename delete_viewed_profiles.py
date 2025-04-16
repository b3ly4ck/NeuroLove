from db.users_db import SessionLocal, Base, engine
import logging
from sqlalchemy import text

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def delete_viewed_profiles_table():
    """Удаляет таблицу viewed_profiles из базы данных"""
    with SessionLocal() as session:
        try:
            logger.info("Начинаем удаление таблицы viewed_profiles...")
            
            # Отключаем проверку внешних ключей
            session.execute(text("PRAGMA foreign_keys=OFF"))
            
            # Удаляем таблицу
            session.execute(text("DROP TABLE IF EXISTS viewed_profiles"))
            session.commit()
            
            logger.info("Таблица viewed_profiles успешно удалена")
            
        except Exception as e:
            logger.error(f"Ошибка при удалении таблицы viewed_profiles: {e}")
            session.rollback()
        finally:
            # Включаем проверку внешних ключей обратно
            session.execute(text("PRAGMA foreign_keys=ON"))
            session.commit()

if __name__ == "__main__":
    delete_viewed_profiles_table() 