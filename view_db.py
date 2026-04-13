import os
import sqlite3
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "token_database.db")


def show_stats():
    """Выводит общую статистику по базе"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM tokens")
    total = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM tokens WHERE is_verified = 1")
    verified = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM tokens WHERE is_popular = 1")
    popular = cursor.fetchone()[0]

    conn.close()

    print("=== Статистика базы ===")
    print(f"Всего токенов:     {total}")
    print(f"Верифицированных:  {verified}")
    print(f"Популярных:        {popular}")
    print("=======================")


def show_tokens(limit: int = 20):
    """Выводит первые N токенов как таблицу"""
    conn = sqlite3.connect(DB_PATH)
    query = f"""
        SELECT 
            symbol, name, address, current_price_usd, market_cap, volume_24h, price_change_24h
        FROM tokens
        ORDER BY market_cap DESC
        LIMIT {limit}
    """
    df = pd.read_sql(query, conn)
    conn.close()

    print(f"\n=== Первые {limit} токенов ===")
    print(df.to_string(index=False))


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        print("❌ База данных не найдена! Сначала запусти основной скрипт для её создания.")
    else:
        show_stats()
        show_tokens(20)   # можно поменять число токенов
