from sqlalchemy import create_engine, text
from .database_config import DATABASE_URL

def update_database():
    """Обновляет структуру базы данных"""
    engine = create_engine(DATABASE_URL)
    
    # Добавляем колонку created_at в таблицу messages, если её нет
    with engine.connect() as conn:
        # Проверяем существование колонки
        result = conn.execute(text("PRAGMA table_info(messages)"))
        columns = [row[1] for row in result]
        
        if 'created_at' not in columns:
            # Добавляем колонку created_at
            conn.execute(text("ALTER TABLE messages ADD COLUMN created_at DATETIME DEFAULT CURRENT_TIMESTAMP"))
            conn.commit()
            print("Колонка created_at успешно добавлена в таблицу messages")
        else:
            print("Колонка created_at уже существует в таблице messages")

if __name__ == "__main__":
    update_database() 