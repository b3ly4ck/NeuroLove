import sqlite3
import os

# Проверяем текущую директорию
print(f"Текущая директория: {os.getcwd()}")

# Ищем файлы базы данных
db_files = [f for f in os.listdir('.') if f.endswith('.db')]
print(f"Найденные файлы базы данных: {db_files}")

# Если база данных найдена, проверяем структуру таблицы
if db_files:
    db_file = db_files[0]
    print(f"Используем базу данных: {db_file}")
    
    # Подключение к базе данных
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    
    # Получение списка таблиц
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    print("Таблицы в базе данных:")
    for table in tables:
        print(f"  {table[0]}")
    
    # Если таблица active_users существует, получаем её структуру
    if ('active_users',) in tables:
        cursor.execute("PRAGMA table_info(active_users)")
        columns = cursor.fetchall()
        print("\nСтруктура таблицы active_users:")
        for column in columns:
            print(f"  {column[1]}: {column[2]}")
    else:
        print("\nТаблица active_users не найдена!")
    
    conn.close()
else:
    print("Файлы базы данных не найдены!") 