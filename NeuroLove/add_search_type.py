import sqlite3

# Подключение к базе данных
conn = sqlite3.connect('bot_database.db')
cursor = conn.cursor()

try:
    # Добавляем столбец search_type в таблицу active_users
    cursor.execute("ALTER TABLE active_users ADD COLUMN search_type TEXT DEFAULT 'random'")
    conn.commit()
    print("Столбец search_type успешно добавлен в таблицу active_users!")
except sqlite3.OperationalError as e:
    print(f"Ошибка: {e}")
finally:
    conn.close() 