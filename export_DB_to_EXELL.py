"""
Excel Exporter для Token Analytics
Экспорт агрегированных данных из базы данных в Excel с различными листами и фильтрами
"""

import asyncio
import sqlite3
import json
import os
import time
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, NamedStyle
from openpyxl.chart import LineChart, Reference
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.worksheet.table import Table, TableStyleInfo

# Настройка логирования
import os
os.makedirs('logs', exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('logs/excel_exporter.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

@dataclass
class ExportConfig:
    """Конфигурация экспорта"""
    database_path: str = 'data/token_analytics.db'
    output_directory: str = 'excel_exports'
    default_intervals: int = 1000
    max_intervals: int = 10000
    include_charts: bool = True
    include_raw_data: bool = False
    date_format: str = '%Y-%m-%d %H:%M:%S'
    interval_minutes: int = 5  # Интервал агрегации в минутах

class TokenAnalyticsExporter:
    """Экспортер данных Token Analytics в Excel"""

    def __init__(self, config: ExportConfig = None):
        self.config = config or ExportConfig()
        self.db_connection: Optional[sqlite3.Connection] = None
        self._ensure_output_directory()
        self._init_database()

    def _ensure_output_directory(self):
        """Создание папки для экспорта"""
        os.makedirs(self.config.output_directory, exist_ok=True)
        logger.info(f"Папка экспорта: {self.config.output_directory}")

    def _init_database(self):
        """Подключение к базе данных"""
        try:
            self.db_connection = sqlite3.connect(self.config.database_path)
            self.db_connection.row_factory = sqlite3.Row
            logger.info(f"Подключение к БД: {self.config.database_path}")

            # Проверяем наличие данных в raw_transfers
            cursor = self.db_connection.cursor()
            cursor.execute("SELECT COUNT(*) FROM raw_transfers")
            count = cursor.fetchone()[0]
            logger.info(f"Найдено сырых трансферов: {count}")

            if count == 0:
                logger.warning("⚠️ В БД нет данных для агрегации!")
                logger.warning("💡 Запустите коллектор для сбора данных")

        except Exception as e:
            logger.error(f"Ошибка подключения к БД: {e}")
            raise

    def get_aggregated_data(self, intervals: int = None, start_date: str = None, end_date: str = None) -> List[Dict]:
        """Получение агрегированных данных путем агрегации raw_transfers"""
        intervals = intervals or self.config.default_intervals
        interval_minutes = self.config.interval_minutes

        cursor = self.db_connection.cursor()

        # Строим условия фильтрации
        where_conditions = []
        params = []

        if start_date:
            where_conditions.append("timestamp >= ?")
            params.append(start_date)

        if end_date:
            where_conditions.append("timestamp <= ?")
            params.append(end_date)

        where_clause = ""
        if where_conditions:
            where_clause = "WHERE " + " AND ".join(where_conditions)

        # Упрощенный SQL запрос для агрегации данных по интервалам
        query = f"""
        WITH time_intervals AS (
            SELECT
                datetime(
                    strftime('%Y-%m-%d %H:', timestamp) ||
                    printf('%02d', (cast(strftime('%M', timestamp) as integer) / {interval_minutes}) * {interval_minutes}) ||
                    ':00'
                ) as interval_start,
                *
            FROM raw_transfers
            {where_clause}
            {" AND " if where_clause else " WHERE "} has_errors = 0
        ),
        aggregated AS (
            SELECT
                interval_start,
                COUNT(*) as total_transactions,
                COALESCE(SUM(value_usd), 0) as total_volume_usd,
                COALESCE(SUM(gas_used), 0) as total_gas_used,
                COUNT(DISTINCT symbol) as unique_tokens,
                COUNT(DISTINCT from_address) as unique_senders,
                COUNT(DISTINCT to_address) as unique_receivers,
                GROUP_CONCAT(DISTINCT symbol) as all_symbols,
                MAX(value_usd) as max_transfer_usd
            FROM time_intervals
            GROUP BY interval_start
            ORDER BY interval_start DESC
            LIMIT ?
        )
        SELECT * FROM aggregated
        """

        params.append(intervals)
        logger.info(f"Выполняем агрегацию с параметрами: {params}")

        cursor.execute(query, params)
        rows = cursor.fetchall()

        # Получаем детальные данные по токенам для каждого интервала
        data = []
        for row in rows:
            interval_start = row['interval_start']

            # Получаем детальную статистику по токенам для этого интервала
            token_details_query = """
                SELECT
                    symbol,
                    COUNT(*) as transactions,
                    COALESCE(SUM(value_tokens), 0) as volume_tokens,
                    COALESCE(SUM(value_usd), 0) as volume_usd,
                    COALESCE(SUM(gas_used), 0) as total_gas_used,
                    COUNT(DISTINCT from_address) as unique_senders,
                    COUNT(DISTINCT to_address) as unique_receivers,
                    COUNT(CASE WHEN value_usd >= 100000 THEN 1 END) as whale_count,
                    AVG(value_usd) as avg_transfer_usd,
                    MAX(value_usd) as max_transfer_usd
                FROM raw_transfers
                WHERE datetime(
                    strftime('%Y-%m-%d %H:', timestamp) ||
                    printf('%02d', (cast(strftime('%M', timestamp) as integer) / ?) * ?) ||
                    ':00'
                ) = ?
                AND has_errors = 0
                GROUP BY symbol
                ORDER BY volume_usd DESC
            """

            cursor.execute(token_details_query, [interval_minutes, interval_minutes, interval_start])
            token_rows = cursor.fetchall()

            # Формируем данные по токенам
            token_data = {}
            active_tokens = []
            high_volume_tokens = []

            for token_row in token_rows:
                symbol = token_row['symbol']
                token_info = {
                    'transactions': token_row['transactions'],
                    'volume_tokens': float(token_row['volume_tokens']),
                    'volume_usd': float(token_row['volume_usd']),
                    'total_gas_used': token_row['total_gas_used'],
                    'unique_senders': token_row['unique_senders'],
                    'unique_receivers': token_row['unique_receivers'],
                    'whale_count': token_row['whale_count'],
                    'avg_transfer_usd': float(token_row['avg_transfer_usd'] or 0),
                    'max_transfer_usd': float(token_row['max_transfer_usd'] or 0)
                }

                token_data[symbol] = token_info

                # Определяем активные токены (больше 10 транзакций или $50k объем)
                if token_row['transactions'] >= 10 or token_row['volume_usd'] >= 50000:
                    active_tokens.append(symbol)

                # Токены с высоким объемом (больше $1M)
                if token_row['volume_usd'] >= 1000000:
                    high_volume_tokens.append(symbol)

            # Формируем итоговую запись
            data.append({
                'timestamp': interval_start,
                'total_transactions': row['total_transactions'],
                'total_volume_usd': float(row['total_volume_usd']),
                'total_gas_used': row['total_gas_used'],
                'unique_tokens': row['unique_tokens'],
                'unique_senders': row['unique_senders'],
                'unique_receivers': row['unique_receivers'],
                'max_transfer_usd': float(row['max_transfer_usd'] or 0),
                'smart_active_tokens': active_tokens,  # Переименовано для совместимости
                'speed_active_tokens': high_volume_tokens,  # Переименовано для совместимости
                'all_active_tokens': list(token_data.keys()),
                'token_data': token_data,
                'activity_breakdown': {
                    'total_tokens': len(token_data),
                    'active_tokens_count': len(active_tokens),
                    'high_volume_tokens_count': len(high_volume_tokens),
                    'avg_volume_per_token': float(row['total_volume_usd']) / max(len(token_data), 1)
                },
                'created_at': datetime.now().isoformat()
            })

        logger.info(f"Агрегировано {len(data)} интервалов по {interval_minutes} минут")
        return list(reversed(data))  # Хронологический порядок

    def create_summary_dataframe(self, data: List[Dict]) -> pd.DataFrame:
        """Создание сводного DataFrame"""
        summary_data = []

        for item in data:
            summary_data.append({
                'Timestamp': item['timestamp'],
                'Total_Transactions': item['total_transactions'],
                'Total_Volume_USD': item['total_volume_usd'],
                'Total_Gas_Used': item['total_gas_used'],
                'Unique_Tokens': item.get('unique_tokens', 0),
                'Unique_Senders': item.get('unique_senders', 0),
                'Unique_Receivers': item.get('unique_receivers', 0),
                'Active_Tokens_Count': len(item['smart_active_tokens']),
                'High_Volume_Tokens_Count': len(item['speed_active_tokens']),
                'All_Tokens_Count': len(item['all_active_tokens']),
                'Max_Transfer_USD': item.get('max_transfer_usd', 0),
                'Avg_Volume_Per_Token': item['activity_breakdown'].get('avg_volume_per_token', 0),
                'Activity_Score': len(item['smart_active_tokens']) + len(item['speed_active_tokens'])
            })

        df = pd.DataFrame(summary_data)
        if not df.empty:
            df['Timestamp'] = pd.to_datetime(df['Timestamp'])

        return df

    def create_token_details_dataframe(self, data: List[Dict]) -> pd.DataFrame:
        """Создание детального DataFrame по токенам"""
        token_details = []

        for item in data:
            timestamp = item['timestamp']
            for symbol, token_info in item['token_data'].items():
                token_details.append({
                    'Timestamp': timestamp,
                    'Token_Symbol': symbol,
                    'Transactions': token_info.get('transactions', 0),
                    'Volume_Tokens': token_info.get('volume_tokens', 0.0),
                    'Volume_USD': token_info.get('volume_usd', 0.0),
                    'Total_Gas_Used': token_info.get('total_gas_used', 0),
                    'Unique_Senders': token_info.get('unique_senders', 0),
                    'Unique_Receivers': token_info.get('unique_receivers', 0),
                    'Whale_Count': token_info.get('whale_count', 0),
                    'Is_Smart_Active': symbol in item['smart_active_tokens'],
                    'Is_Speed_Active': symbol in item['speed_active_tokens']
                })

        df = pd.DataFrame(token_details)
        if not df.empty:
            df['Timestamp'] = pd.to_datetime(df['Timestamp'])

        return df

    def create_top_tokens_dataframe(self, data: List[Dict]) -> pd.DataFrame:
        """Создание DataFrame топовых токенов"""
        token_aggregates = {}

        # Агрегируем данные по токенам за весь период
        for item in data:
            for symbol, token_info in item['token_data'].items():
                if symbol not in token_aggregates:
                    token_aggregates[symbol] = {
                        'total_transactions': 0,
                        'total_volume_usd': 0.0,
                        'total_gas_used': 0,
                        'total_whale_count': 0,
                        'intervals_active': 0,
                        'smart_active_count': 0,
                        'speed_active_count': 0
                    }

                agg = token_aggregates[symbol]
                agg['total_transactions'] += token_info.get('transactions', 0)
                agg['total_volume_usd'] += token_info.get('volume_usd', 0.0)
                agg['total_gas_used'] += token_info.get('total_gas_used', 0)
                agg['total_whale_count'] += token_info.get('whale_count', 0)
                agg['intervals_active'] += 1

                if symbol in item['smart_active_tokens']:
                    agg['smart_active_count'] += 1
                if symbol in item['speed_active_tokens']:
                    agg['speed_active_count'] += 1

        # Преобразуем в DataFrame
        top_tokens_data = []
        for symbol, agg in token_aggregates.items():
            top_tokens_data.append({
                'Token_Symbol': symbol,
                'Total_Transactions': agg['total_transactions'],
                'Total_Volume_USD': agg['total_volume_usd'],
                'Total_Gas_Used': agg['total_gas_used'],
                'Total_Whale_Count': agg['total_whale_count'],
                'Intervals_Active': agg['intervals_active'],
                'Smart_Active_Count': agg['smart_active_count'],
                'Speed_Active_Count': agg['speed_active_count'],
                'Avg_Volume_Per_Interval': agg['total_volume_usd'] / max(agg['intervals_active'], 1),
                'Avg_Transactions_Per_Interval': agg['total_transactions'] / max(agg['intervals_active'], 1)
            })

        df = pd.DataFrame(top_tokens_data)
        if not df.empty:
            # Сортируем по общему объему
            df = df.sort_values('Total_Volume_USD', ascending=False)

        return df

    def style_worksheet(self, worksheet, df: pd.DataFrame, title: str):
        """Стилизация рабочего листа"""
        try:
            if df.empty:
                return

            # Заголовок
            worksheet['A1'] = title
            worksheet['A1'].font = Font(size=16, bold=True, color='FFFFFF')
            worksheet['A1'].fill = PatternFill(start_color='366092', end_color='366092', fill_type='solid')

            # Объединяем ячейки для заголовка
            end_col = chr(65 + len(df.columns) - 1)
            worksheet.merge_cells(f'A1:{end_col}1')

            # Стилизуем заголовки колонок (строка 3)
            header_fill = PatternFill(start_color='D9E1F2', end_color='D9E1F2', fill_type='solid')
            header_font = Font(bold=True)

            for col in range(1, len(df.columns) + 1):
                cell = worksheet.cell(row=3, column=col)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal='center')

            # Автоширина колонок (исправлена логика)
            for col_num, column in enumerate(df.columns, 1):
                col_letter = chr(64 + col_num)
                max_length = max(
                    len(str(column)),  # Длина заголовка
                    max(len(str(df[column].iloc[i])) for i in range(min(50, len(df))))  # Максимальная длина данных (первые 50 строк)
                )
                worksheet.column_dimensions[col_letter].width = min(max_length + 2, 50)

            # Добавляем таблицу
            table_ref = f"A3:{end_col}{len(df) + 3}"
            safe_title = "".join(c for c in title if c.isalnum() or c in (' ', '_')).replace(' ', '_')
            table = Table(displayName=f"Table_{safe_title}", ref=table_ref)
            table.tableStyleInfo = TableStyleInfo(
                name="TableStyleMedium9", showFirstColumn=False,
                showLastColumn=False, showRowStripes=True, showColumnStripes=False
            )
            worksheet.add_table(table)

        except Exception as e:
            logger.warning(f"Ошибка стилизации листа {title}: {e}")
            # Продолжаем без стилизации

    def add_charts(self, workbook, summary_df: pd.DataFrame):
        """Добавление графиков"""
        try:
            if summary_df.empty or len(summary_df) < 2:
                logger.info("Недостаточно данных для создания графиков")
                return

            # Создаем отдельный лист для графиков
            charts_sheet = workbook.create_sheet("Charts")

            # График объема транзакций
            try:
                volume_chart = LineChart()
                volume_chart.title = "Total Volume USD Over Time"
                volume_chart.style = 13
                volume_chart.y_axis.title = 'Volume USD'
                volume_chart.x_axis.title = 'Time'

                # Данные для графика (берем из Summary листа)
                summary_sheet = workbook['Summary']

                # Находим колонку с объемом
                vol_col = None
                for i, col in enumerate(summary_df.columns, 1):
                    if 'Volume_USD' in col:
                        vol_col = i
                        break

                if vol_col and len(summary_df) > 1:
                    data_range = Reference(summary_sheet, min_col=vol_col, min_row=3, max_row=len(summary_df) + 3, max_col=vol_col)
                    cats_range = Reference(summary_sheet, min_col=1, min_row=4, max_row=len(summary_df) + 3)

                    volume_chart.add_data(data_range, titles_from_data=True)
                    volume_chart.set_categories(cats_range)
                    charts_sheet.add_chart(volume_chart, "A1")

            except Exception as e:
                logger.warning(f"Ошибка создания графика объемов: {e}")

            # График активных токенов
            try:
                activity_chart = LineChart()
                activity_chart.title = "Active Tokens Count Over Time"
                activity_chart.style = 13
                activity_chart.y_axis.title = 'Active Tokens Count'
                activity_chart.x_axis.title = 'Time'

                # Находим колонки с активными токенами
                active_col = None
                for i, col in enumerate(summary_df.columns, 1):
                    if 'Active_Tokens' in col:
                        active_col = i
                        break

                if active_col and len(summary_df) > 1:
                    data_range = Reference(summary_sheet, min_col=active_col, min_row=3, max_row=len(summary_df) + 3, max_col=active_col)
                    cats_range = Reference(summary_sheet, min_col=1, min_row=4, max_row=len(summary_df) + 3)

                    activity_chart.add_data(data_range, titles_from_data=True)
                    activity_chart.set_categories(cats_range)
                    charts_sheet.add_chart(activity_chart, "A20")

            except Exception as e:
                logger.warning(f"Ошибка создания графика активности: {e}")

        except Exception as e:
            logger.warning(f"Ошибка создания графиков: {e}")
            # Продолжаем без графиков

    async def export_to_excel(self, intervals: int = None, start_date: str = None, end_date: str = None,
                             filename: str = None) -> str:
        """Основная функция экспорта в Excel"""

        try:
            logger.info("Начинаем экспорт в Excel...")

            # Получаем данные
            data = self.get_aggregated_data(intervals, start_date, end_date)

            if not data:
                raise ValueError("Нет данных для экспорта")

            # Создаем DataFrames
            summary_df = self.create_summary_dataframe(data)
            token_details_df = self.create_token_details_dataframe(data)
            top_tokens_df = self.create_top_tokens_dataframe(data)

            # Генерируем имя файла
            if not filename:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filename = f"📈 Крипто-Аналитика от {timestamp} 🚀.xlsx"

            filepath = os.path.join(self.config.output_directory, filename)

            # Создаем Excel файл
            with pd.ExcelWriter(filepath, engine='openpyxl') as writer:

                # Записываем данные на разные листы
                summary_df.to_excel(writer, sheet_name='Summary', index=False, startrow=2)
                token_details_df.to_excel(writer, sheet_name='Token_Details', index=False, startrow=2)
                top_tokens_df.to_excel(writer, sheet_name='Top_Tokens', index=False, startrow=2)

                # Получаем workbook для стилизации
                workbook = writer.book

                # Стилизуем листы
                self.style_worksheet(workbook['Summary'], summary_df, 'Token Analytics Summary')
                self.style_worksheet(workbook['Token_Details'], token_details_df, 'Detailed Token Data')
                self.style_worksheet(workbook['Top_Tokens'], top_tokens_df, 'Top Tokens by Volume')

                # Добавляем графики если включены
                if self.config.include_charts:
                    self.add_charts(workbook, summary_df)

                # Добавляем лист с информацией об экспорте
                info_sheet = workbook.create_sheet("Export_Info")
                info_data = [
                    ['Export Date', datetime.now().strftime(self.config.date_format)],
                    ['Total Intervals', len(data)],
                    ['Date Range', f"{data[0]['timestamp']} to {data[-1]['timestamp']}"],
                    ['Unique Tokens', len(set(token['Token_Symbol'] for _, row in token_details_df.iterrows() for token in [row]))],
                    ['Total Volume USD', f"${summary_df['Total_Volume_USD'].sum():,.2f}"],
                    ['Total Transactions', f"{summary_df['Total_Transactions'].sum():,}"]
                ]

                for row_idx, (key, value) in enumerate(info_data, 1):
                    info_sheet[f'A{row_idx}'] = key
                    info_sheet[f'B{row_idx}'] = value
                    info_sheet[f'A{row_idx}'].font = Font(bold=True)

            file_size = os.path.getsize(filepath) / (1024 * 1024)  # MB
            logger.info(f"Экспорт завершен: {filepath}")
            logger.info(f"Размер файла: {file_size:.2f} MB")
            logger.info(f"Экспортировано интервалов: {len(data)}")
            logger.info(f"Уникальных токенов: {len(top_tokens_df)}")

            return filepath

        except Exception as e:
            logger.error(f"Ошибка экспорта: {e}")
            raise

    async def export_date_range(self, start_date: str, end_date: str, filename: str = None) -> str:
        """Экспорт за определенный период"""
        logger.info(f"Экспорт за период: {start_date} - {end_date}")
        return await self.export_to_excel(start_date=start_date, end_date=end_date, filename=filename)

    async def export_last_hours(self, hours: int, filename: str = None) -> str:
        """Экспорт за последние N часов"""
        # Сначала проверим какие данные есть в БД
        cursor = self.db_connection.cursor()
        cursor.execute("SELECT MIN(timestamp), MAX(timestamp), COUNT(*) FROM raw_transfers WHERE has_errors = 0")
        min_time, max_time, total_count = cursor.fetchone()

        logger.info(f"Данные в БД: с {min_time} по {max_time}, всего {total_count} записей")

        if not min_time or not max_time:
            raise ValueError("В БД нет данных для экспорта")

        # Используем фактические данные из БД для определения периода
        end_date = datetime.fromisoformat(max_time.replace('Z', '+00:00')) if 'Z' in max_time else datetime.fromisoformat(max_time)
        start_date = end_date - timedelta(hours=hours)

        # Если запрашиваемый период выходит за рамки данных, берем весь доступный период
        db_start = datetime.fromisoformat(min_time.replace('Z', '+00:00')) if 'Z' in min_time else datetime.fromisoformat(min_time)
        if start_date < db_start:
            start_date = db_start
            logger.info(f"Период скорректирован: берем все доступные данные с {start_date}")

        logger.info(f"Экспорт за период: {start_date} - {end_date}")
        return await self.export_to_excel(
            start_date=start_date.isoformat(),
            end_date=end_date.isoformat(),
            filename=filename
        )

    def close(self):
        """Закрытие соединения с БД"""
        if self.db_connection:
            self.db_connection.close()
            logger.info("Соединение с БД закрыто")

# Простая автоматическая функция
async def main():
    """Автоматический экспорт агрегированных данных"""
    print("🚀 ЭКСПОРТ АГРЕГИРОВАННОЙ АНАЛИТИКИ ТОКЕНОВ")
    print("=" * 50)

    # Создаем конфигурацию
    config = ExportConfig()
    print(f"📂 База данных: {config.database_path}")
    print(f"📁 Папка экспорта: {config.output_directory}")
    print(f"📊 Экспортируем: 288 интервалов (последние 24 часа по 5 минут)")
    print(f"📈 Включены графики: {'Да' if config.include_charts else 'Нет'}")
    print()

    # Создаем экспортер
    exporter = TokenAnalyticsExporter(config)

    try:
        print("🔄 Начинаем экспорт агрегированных данных...")

        # Экспорт всех доступных данных (1000 интервалов)
        filepath = await exporter.export_to_excel(intervals=1000)

        print(f"\n🎉 Экспорт успешно завершен!")
        print(f"📁 Файл сохранен: {filepath}")

    except Exception as e:
        print(f"❌ Ошибка экспорта: {e}")
        logger.error(f"Ошибка экспорта: {e}")
    finally:
        exporter.close()

if __name__ == "__main__":
    asyncio.run(main())