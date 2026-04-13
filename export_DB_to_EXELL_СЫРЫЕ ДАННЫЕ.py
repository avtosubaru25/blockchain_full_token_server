"""
Экспорт сырых данных трансферов токенов из новой структуры БД в Excel
Обновленная версия для работы с data/token_analytics.db
"""

import sqlite3
import pandas as pd
import os
from pathlib import Path
from datetime import datetime
import logging

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/excel_exporter.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def export_raw_transfers_to_excel(db_path: str, output_dir: str, limit: int = 50000, filters: dict = None):
    """
    Экспорт сырых данных трансферов в Excel с улучшенной фильтрацией

    Args:
        db_path: Путь к БД (data/token_analytics.db)
        output_dir: Папка для сохранения Excel (excel_exports)
        limit: Максимальное количество записей
        filters: Словарь фильтров (по токенам, суммам, времени)
    """
    try:
        # Создаем папку для экспорта
        os.makedirs(output_dir, exist_ok=True)

        # Проверяем существование БД
        if not os.path.exists(db_path):
            logger.error(f"❌ База данных не найдена: {db_path}")
            print(f"❌ База данных не найдена: {db_path}")
            print("💡 Убедитесь что коллектор запускался и создал данные")
            return False

        # Подключение к новой БД
        conn = sqlite3.connect(db_path)

        # Проверяем наличие таблицы
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='raw_transfers'")
        if not cursor.fetchone():
            logger.error("❌ Таблица raw_transfers не найдена в БД")
            print("❌ Таблица raw_transfers не найдена в БД")
            return False

        # Определяем общее количество записей
        cursor.execute("SELECT COUNT(*) FROM raw_transfers")
        total_records = cursor.fetchone()[0]

        if total_records == 0:
            logger.warning("⚠️ В базе нет данных для экспорта")
            print("⚠️ В базе нет данных для экспорта")
            print("💡 Запустите коллектор для сбора данных")
            return False

        logger.info(f"📊 Всего записей в БД: {total_records:,}")
        print(f"📊 Всего записей в БД: {total_records:,}")

        # Строим запрос с учетом фильтров
        where_conditions = []
        params = []

        if filters:
            # Фильтр по токенам
            if 'symbols' in filters and filters['symbols']:
                symbols_list = "','".join(filters['symbols'])
                where_conditions.append(f"symbol IN ('{symbols_list}')")

            # Фильтр по минимальной сумме USD
            if 'min_usd' in filters and filters['min_usd'] > 0:
                where_conditions.append("value_usd >= ?")
                params.append(filters['min_usd'])

            # Фильтр по времени (последние N часов)
            if 'last_hours' in filters and filters['last_hours'] > 0:
                where_conditions.append("timestamp >= datetime('now', '-{} hours')".format(filters['last_hours']))

        # Базовый запрос
        base_query = """
            SELECT
                id,
                token_address,
                symbol,
                decimals,
                from_address,
                to_address,
                value_raw,
                value_tokens,
                value_usd,
                tx_hash,
                block_number,
                gas_used,
                timestamp,
                has_errors,
                error_details,
                created_at
            FROM raw_transfers
        """

        # Добавляем условия фильтрации
        if where_conditions:
            base_query += " WHERE " + " AND ".join(where_conditions)

        # Сортировка и лимит
        final_query = base_query + " ORDER BY id DESC LIMIT ?"
        params.append(limit)

        logger.info(f"🔍 Выполняем запрос с лимитом: {limit:,}")
        print(f"🔍 Экспортируем последние {limit:,} записей...")

        # Загрузка данных
        df = pd.read_sql_query(final_query, conn, params=params)

        if df.empty:
            logger.warning("⚠️ Нет данных, соответствующих фильтрам")
            print("⚠️ Нет данных, соответствующих фильтрам")
            return False

        # Разворачиваем в хронологический порядок
        df = df.sort_values(by="id", ascending=True)

        # Преобразуем данные для лучшей читаемости
        df['value_tokens'] = df['value_tokens'].round(8)
        df['value_usd'] = df['value_usd'].round(2)

        # Форматируем временные метки
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df['created_at'] = pd.to_datetime(df['created_at'])

        # Создаем имя файла с текущей датой
        current_time = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"сырые данные_{current_time}.xlsx"
        output_file = Path(output_dir) / filename

        # Сохраняем в Excel с дополнительными листами
        with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
            # Основной лист с данными
            df.to_excel(writer, sheet_name='Сырые данные', index=False)

            # Лист со статистикой по токенам
            token_stats = df.groupby('symbol').agg({
                'value_usd': ['count', 'sum', 'mean', 'max'],
                'value_tokens': 'sum'
            }).round(2)
            token_stats.columns = ['Количество', 'Сумма_USD', 'Средняя_USD', 'Макс_USD', 'Сумма_токенов']
            token_stats = token_stats.sort_values('Сумма_USD', ascending=False)
            token_stats.to_excel(writer, sheet_name='Статистика по токенам')

            # Лист с крупными трансферами (>$10k)
            big_transfers = df[df['value_usd'] >= 10000].copy()
            if not big_transfers.empty:
                big_transfers = big_transfers.sort_values('value_usd', ascending=False)
                big_transfers.to_excel(writer, sheet_name='Крупные трансферы', index=False)

        conn.close()

        logger.info(f"✅ Экспорт завершен: {len(df):,} записей в {output_file}")
        print(f"✅ Экспорт завершен: {len(df):,} записей")
        print(f"📁 Файл сохранен: {output_file}")

        # Выводим краткую статистику
        print(f"\n📊 Краткая статистика:")
        print(f"   Уникальных токенов: {df['symbol'].nunique()}")
        print(f"   Общая сумма USD: ${df['value_usd'].sum():,.2f}")
        print(f"   Средняя сумма: ${df['value_usd'].mean():.2f}")
        print(f"   Крупнейший трансфер: ${df['value_usd'].max():,.2f}")

        return True

    except Exception as e:
        logger.error(f"❌ Ошибка экспорта: {e}")
        print(f"❌ Ошибка экспорта: {e}")
        return False


def main():
    """Автоматический экспорт 5000 записей"""
    print("🚀 ЭКСПОРТ СЫРЫХ ДАННЫХ ТРАНСФЕРОВ ТОКЕНОВ")
    print("=" * 50)

    # Пути к файлам (новая структура)
    db_path = "data/token_analytics.db"
    output_dir = "excel_exports"

    print(f"📂 База данных: {db_path}")
    print(f"📁 Папка экспорта: {output_dir}")
    print(f"📊 Экспортируем: 5,000 записей")
    print()

    print("🔄 Начинаем экспорт...")

    # Создаем папку логов
    os.makedirs('logs', exist_ok=True)

    # Выполняем экспорт с фиксированными настройками
    success = export_raw_transfers_to_excel(
        db_path=db_path,
        output_dir=output_dir,
        limit=5000,
        filters=None
    )

    if success:
        print("\n🎉 Экспорт успешно завершен!")
    else:
        print("\n❌ Экспорт завершен с ошибками")


if __name__ == "__main__":
    main()
