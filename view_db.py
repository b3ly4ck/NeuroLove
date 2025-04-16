import sqlite3
import pandas as pd
from tabulate import tabulate

def get_table_info(conn, table_name):
    """Получает информацию о структуре таблицы"""
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = cursor.fetchall()
    return [col[1] for col in columns]  # Возвращаем только имена колонок

def view_table(table_name):
    """Просмотр содержимого таблицы с форматированием"""
    conn = sqlite3.connect('users.db')
    try:
        # Получаем информацию о колонках
        columns = get_table_info(conn, table_name)
        
        # Получаем данные
        cursor = conn.cursor()
        cursor.execute(f"SELECT * FROM {table_name}")
        rows = cursor.fetchall()
        
        # Выводим информацию о таблице
        print(f"\n{'='*50}")
        print(f"Таблица: {table_name}")
        print(f"Количество записей: {len(rows)}")
        print(f"Структура: {', '.join(columns)}")
        print('='*50)
        
        # Выводим данные в виде таблицы
        if rows:
            print(tabulate(rows, headers=columns, tablefmt='grid'))
        else:
            print("Таблица пуста")
            
    except Exception as e:
        print(f"Ошибка при просмотре таблицы {table_name}: {str(e)}")
    finally:
        conn.close()

def main():
    # Подключаемся к базе данных
    conn = sqlite3.connect('users.db')
    cursor = conn.cursor()
    
    # Получаем список всех таблиц
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [table[0] for table in cursor.fetchall()]
    conn.close()
    
    print("\nДоступные таблицы в базе данных:")
    for i, table in enumerate(tables, 1):
        print(f"{i}. {table}")
    
    # Просматриваем каждую таблицу
    for table in tables:
        view_table(table)

if __name__ == "__main__":
    main() 