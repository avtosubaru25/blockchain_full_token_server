"""
Time-Focused API Server
Точные 15-секундные интервалы, заполнение нулями при отсутствии данных
Приоритет: правильный расчет времени

📢 Telegram: @alligatorCCCP
☕ Donation (TON): UQA7lZoftylpJmdMt_FQp9g6Go-DV1Fsn64nyxy8yojHLMDn
"""

import asyncio
import json
import sqlite3
import time
import logging
import os
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Any
from collections import defaultdict, deque
from dataclasses import dataclass

import colorlog
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows

# =====================================================
# НАСТРОЙКА ЛОГИРОВАНИЯ
# =====================================================
def setup_logging() -> logging.Logger:
    color_formatter = colorlog.ColoredFormatter(
        "%(log_color)s%(asctime)s - %(levelname)s - %(message)s%(reset)s",
        datefmt='%H:%M:%S',
        log_colors={
            'DEBUG': 'cyan',
            'INFO': 'green',
            'WARNING': 'yellow',
            'ERROR': 'red',
            'CRITICAL': 'bold_red',
        }
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(color_formatter)
    console_handler.setLevel(logging.INFO)

    os.makedirs('logs', exist_ok=True)
    file_handler = logging.FileHandler('logs/time_focused_api.log', encoding='utf-8')
    file_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
    )
    file_handler.setFormatter(file_formatter)
    file_handler.setLevel(logging.DEBUG)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    logging.getLogger('uvicorn').setLevel(logging.WARNING)
    return logging.getLogger(__name__)

# =====================================================
# КОНТАКТЫ И ПОДДЕРЖКА
# =====================================================
TELEGRAM_CHANNEL = "@alligatorCCCP"
DONATION_WALLET = "UQA7lZoftylpJmdMt_FQp9g6Go-DV1Fsn64nyxy8yojHLMDn"

logger = setup_logging()
logger.info(f"🚀 Проект от {TELEGRAM_CHANNEL}")
logger.info(f"☕ Поддержать автора (TON): {DONATION_WALLET}")

# =====================================================
# КОНФИГУРАЦИЯ
# =====================================================
@dataclass
class TimeConfig:
    # Временные настройки - ГЛАВНОЕ
    INTERVAL_SECONDS: int = 15
    PROCESSING_PRECISION: float = 0.1  # Точность обработки в секундах

    # Активность (упрощенная)
    WHALE_THRESHOLD: float = 50000.0
    ACTIVITY_THRESHOLD_MULTIPLIER: float = 2.5
    SPEED_HISTORY_INTERVALS: int = 20

    # Excel экспорт
    EXCEL_EXPORT_ENABLED: bool = True
    EXCEL_EXPORT_INTERVAL: int = 300  # 5 минут
    EXCEL_EXPORT_DIR: str = "excel_exports"

# =====================================================
# МОДЕЛИ
# =====================================================
class APIResponse(BaseModel):
    success: bool
    data: Optional[Dict] = None
    error: Optional[str] = None
    timestamp: datetime
    execution_time_ms: Optional[float] = None

class SystemHealth(BaseModel):
    status: str
    database_status: str
    last_processing_time: Optional[datetime]
    processed_intervals_total: int
    current_interval_start: Optional[datetime]
    next_interval_start: Optional[datetime]
    time_precision_status: str

# =====================================================
# ВРЕМЕННОЙ ДВИЖОК
# =====================================================
class TimeEngine:
    """Точный расчет 15-секундных интервалов"""

    def __init__(self, config: TimeConfig):
        self.config = config
        self.interval_seconds = config.INTERVAL_SECONDS

    def get_interval_boundaries(self, dt: datetime) -> tuple[datetime, datetime]:
        """Получить границы 15-секундного интервала для заданного времени"""
        # Округляем до 15-секундной границы
        seconds = (dt.second // self.interval_seconds) * self.interval_seconds
        interval_start = dt.replace(second=seconds, microsecond=0)
        interval_end = interval_start + timedelta(seconds=self.interval_seconds)
        return interval_start, interval_end

    def get_current_interval(self) -> tuple[datetime, datetime]:
        """Текущий интервал"""
        now = datetime.now()
        return self.get_interval_boundaries(now)

    def get_next_interval_start(self) -> datetime:
        """Начало следующего интервала"""
        _, current_end = self.get_current_interval()
        return current_end

    def seconds_until_next_interval(self) -> float:
        """Секунд до начала следующего интервала"""
        next_start = self.get_next_interval_start()
        now = datetime.now()
        return (next_start - now).total_seconds()

    def generate_interval_sequence(self, start_time: datetime, count: int) -> List[tuple[datetime, datetime]]:
        """Генерация последовательности интервалов"""
        intervals = []
        current_start, _ = self.get_interval_boundaries(start_time)

        for i in range(count):
            interval_start = current_start + timedelta(seconds=i * self.interval_seconds)
            interval_end = interval_start + timedelta(seconds=self.interval_seconds)
            intervals.append((interval_start, interval_end))

        return intervals

# =====================================================
# EXCEL ЭКСПОРТЕР
# =====================================================
class ExcelExporter:
    """Экспортер данных в Excel с накоплением данных"""

    def __init__(self, config: TimeConfig):
        self.config = config
        self.export_dir = config.EXCEL_EXPORT_DIR
        self.last_export_time = 0
        self.current_session_file = None  # Текущий файл сессии
        self.session_start_time = None  # Начало текущей сессии
        self._ensure_export_directory()

    def _ensure_export_directory(self):
        """Создание папки для экспорта"""
        if not os.path.exists(self.export_dir):
            os.makedirs(self.export_dir)
            logger.info(f"Создана папка для экспорта: {self.export_dir}")

    def _get_session_filename(self) -> str:
        """Получить имя файла для текущей сессии"""
        if not self.session_start_time:
            self.session_start_time = datetime.now()

        timestamp = self.session_start_time.strftime("%Y%m%d_%H%M%S")
        filename = f"🔥 API Сессия от {timestamp} ⚡.xlsx"
        return os.path.join(self.export_dir, filename)

    def _style_worksheet(self, worksheet, df):
        """Стилизация Excel листа"""
        # Заголовки
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center")
        thin_border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin")
        )

        # Применяем стиль к заголовкам
        for col_idx, column in enumerate(df.columns, 1):
            cell = worksheet.cell(row=1, column=col_idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
            cell.border = thin_border

        # Автоширина столбцов
        for column in worksheet.columns:
            max_length = 0
            column_letter = column[0].column_letter

            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass

            adjusted_width = min(max_length + 2, 50)
            worksheet.column_dimensions[column_letter].width = adjusted_width

        # Границы для всех ячеек
        for row in worksheet.iter_rows():
            for cell in row:
                cell.border = thin_border

        # Заморозка первой строки
        worksheet.freeze_panes = "A2"

    async def append_interval_data(self, db_connection: sqlite3.Connection) -> bool:
        """Дописать новые интервалы в Excel файл"""
        try:
            filename = self._get_session_filename()

            # Определяем последний экспортированный интервал
            last_exported_interval = None
            if os.path.exists(filename):
                # Читаем существующий файл чтобы найти последний интервал
                try:
                    existing_df = pd.read_excel(filename, sheet_name='Сырые трансферы')
                    if not existing_df.empty:
                        # Находим последний трансфер
                        last_row = existing_df.iloc[-1]
                        last_date = last_row['Дата']
                        last_time = last_row['Время']
                        last_exported_interval = datetime.strptime(f"{last_date} {last_time}", "%Y-%m-%d %H:%M:%S")
                except Exception as e:
                    logger.debug(f"Не удалось прочитать существующий файл: {e}")

            # Получаем новые данные из БД
            cursor = db_connection.cursor()

            # Получаем сырые данные из raw_transfers для экспорта
            if last_exported_interval:
                # Данные после последнего экспорта
                cursor.execute('''
                    SELECT token_address, symbol, from_address, to_address,
                           value_tokens, value_usd, gas_used, timestamp, tx_hash
                    FROM raw_transfers
                    WHERE timestamp > ?
                    ORDER BY timestamp ASC
                    LIMIT 5000
                ''', (last_exported_interval.isoformat(),))
            else:
                # Если файла нет, берем последние 1000 записей
                cursor.execute('''
                    SELECT token_address, symbol, from_address, to_address,
                           value_tokens, value_usd, gas_used, timestamp, tx_hash
                    FROM raw_transfers
                    ORDER BY timestamp DESC
                    LIMIT 1000
                ''')

            new_rows = cursor.fetchall()

            if not new_rows:
                logger.debug("Нет новых интервалов для экспорта")
                return False

            # Подготавливаем новые данные из сырых трансферов
            new_export_data = []

            for row in new_rows:
                timestamp = datetime.fromisoformat(row['timestamp'])

                transfer_row = {
                    'Дата': timestamp.strftime('%Y-%m-%d'),
                    'Время': timestamp.strftime('%H:%M:%S'),
                    'Токен': row['symbol'] or 'UNKNOWN',
                    'Адрес токена': row['token_address'],
                    'От': row['from_address'][:8] + '...' if row['from_address'] else 'N/A',
                    'Кому': row['to_address'][:8] + '...' if row['to_address'] else 'N/A',
                    'Объем токенов': round(row['value_tokens'] or 0, 6),
                    'Объем USD': round(row['value_usd'] or 0, 2),
                    'Газ': row['gas_used'] or 0,
                    'Хеш транзакции': row['tx_hash'][:16] + '...' if row['tx_hash'] else 'N/A',
                    'Whale': 'Да' if (row['value_usd'] or 0) >= 50000 else 'Нет'
                }
                new_export_data.append(transfer_row)

            if not new_export_data:
                return False

            new_df = pd.DataFrame(new_export_data)

            # Если файл существует, дописываем данные
            if os.path.exists(filename):
                try:
                    # Читаем существующие данные
                    existing_df = pd.read_excel(filename, sheet_name='Сырые трансферы')

                    # Объединяем с новыми данными
                    combined_df = pd.concat([existing_df, new_df], ignore_index=True)

                    logger.info(f"Дописываем {len(new_df)} новых строк к существующим {len(existing_df)}")

                except Exception as e:
                    logger.warning(f"Не удалось прочитать существующий файл, создаем новый: {e}")
                    combined_df = new_df
            else:
                combined_df = new_df
                logger.info(f"Создаем новый файл с {len(new_df)} строками")

            # Перезаписываем файл с объединенными данными
            with pd.ExcelWriter(filename, engine='openpyxl') as writer:
                # Сырые трансферы
                combined_df.to_excel(writer, sheet_name='Сырые трансферы', index=False)

                # Статистика по токенам
                token_summary = combined_df.groupby(['Токен', 'Адрес токена']).agg({
                    'Объем токенов': 'sum',
                    'Объем USD': 'sum',
                    'Газ': 'sum'
                }).reset_index().sort_values('Объем USD', ascending=False).head(50)

                if not token_summary.empty:
                    token_summary.to_excel(writer, sheet_name='Топ-50 токенов', index=False)

                # Whale трансферы (>$50k)
                whale_transfers = combined_df[combined_df['Whale'] == 'Да'].copy()
                if not whale_transfers.empty:
                    whale_transfers = whale_transfers.sort_values('Объем USD', ascending=False)
                    whale_transfers.to_excel(writer, sheet_name='Whale трансферы', index=False)

                # Стилизация листов
                for sheet_name in writer.sheets:
                    worksheet = writer.sheets[sheet_name]
                    if sheet_name == 'Сырые трансферы':
                        self._style_worksheet(worksheet, combined_df)
                    elif sheet_name == 'Топ-50 токенов' and not token_summary.empty:
                        self._style_worksheet(worksheet, token_summary)
                    elif sheet_name == 'Whale трансферы' and not whale_transfers.empty:
                        self._style_worksheet(worksheet, whale_transfers)

            file_size = os.path.getsize(filename) / 1024  # KB
            logger.info(
                f"Excel обновлен: {os.path.basename(filename)} ({file_size:.1f} KB, всего {len(combined_df)} строк)")

            self.current_session_file = filename
            return True

        except Exception as e:
            logger.error(f"Ошибка дописывания в Excel: {e}")
            return False

    def should_export(self) -> bool:
        """Проверка, нужен ли экспорт"""
        if not self.config.EXCEL_EXPORT_ENABLED:
            return False

        current_time = time.time()
        return (current_time - self.last_export_time) >= self.config.EXCEL_EXPORT_INTERVAL

    def mark_exported(self):
        """Отметка о выполненном экспорте"""
        self.last_export_time = time.time()

    def start_new_session(self):
        """Начать новую сессию экспорта (новый файл)"""
        self.session_start_time = None
        self.current_session_file = None
        logger.info("Начата новая сессия экспорта Excel")
class SimpleActivityDetector:
    """Упрощенный детектор активности"""

    def __init__(self, config: TimeConfig):
        self.config = config
        self.speed_history = defaultdict(lambda: deque(maxlen=config.SPEED_HISTORY_INTERVALS))
        self.active_tokens = set()

    def update_activity(self, interval_data: Dict) -> Set[str]:
        """Обновление активности токенов"""
        current_active = set()

        for symbol, stats in interval_data.get('token_stats', {}).items():
            current_speed = stats['transactions'] / self.config.INTERVAL_SECONDS
            self.speed_history[symbol].append(current_speed)

            # Простая логика активности
            speeds = list(self.speed_history[symbol])
            if len(speeds) >= 3:
                median_speed = sorted(speeds)[len(speeds) // 2]
                threshold = median_speed * self.config.ACTIVITY_THRESHOLD_MULTIPLIER

                if current_speed > threshold and current_speed > 0.1:  # Минимум 0.1 tx/сек
                    current_active.add(symbol)

        # Убираем неактивные

        self.active_tokens = current_active
        return current_active

# =====================================================
# ОСНОВНАЯ СИСТЕМА
# =====================================================
class TimeBasedAnalytics:
    """Система аналитики с фокусом на временную точность"""

    def __init__(self, config: TimeConfig):
        self.config = config
        self.time_engine = TimeEngine(config)
        self.activity_detector = SimpleActivityDetector(config)
        self.excel_exporter = ExcelExporter(config)  # Добавляем экспортер

        # База данных
        self.db_connection: Optional[sqlite3.Connection] = None
        self._init_database()

        # Статистика
        self.processed_intervals_total = 0
        self.last_processing_time: Optional[datetime] = None
        self.processing_errors = 0

        # Кеш только последнего интервала для /current
        self.current_interval_cache: Optional[Dict] = None

        # Кеш истории интервалов в памяти
        self.history_cache: List[Dict] = []
        self.max_history_intervals = 2000  # ~8 часов истории

    def _init_database(self):
        """Инициализация БД"""
        os.makedirs('data', exist_ok=True)
        self.db_connection = sqlite3.connect('data/token_analytics.db', check_same_thread=False)
        self.db_connection.row_factory = sqlite3.Row

        # Проверяем существование таблицы raw_transfers
        cursor = self.db_connection.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='raw_transfers'")
        if not cursor.fetchone():
            logger.error("❌ Таблица raw_transfers не найдена! Убедитесь что коллектор запускался.")
            raise RuntimeError("Таблица raw_transfers не найдена в базе данных")

        self.db_connection.commit()
        logger.info("✅ База данных подключена - используем таблицу raw_transfers")

    def classify_token_activity(self, token_stats: Dict) -> Dict[str, Any]:
        """Классификация токенов на умные и скоростные"""
        smart_active = []
        speed_active = []
        all_active = []

        for token_address, stats in token_stats.items():
            symbol = stats.get('symbol', 'UNKNOWN')
            is_active = False

            # Smart activity: большие транзакции с китами
            if stats.get('volume_usd', 0) > 10000 and stats.get('whale_count', 0) > 0:
                smart_active.append(symbol)
                is_active = True

            # Speed activity: много транзакций (больше 20 за 15 секунд)
            if stats.get('transactions', 0) > 20:
                speed_active.append(symbol)
                is_active = True

            if is_active:
                all_active.append(symbol)

        # Убираем дубликаты
        smart_active = list(set(smart_active))
        speed_active = list(set(speed_active))
        all_active = list(set(all_active))

        # Подсчет по категориям
        smart_only = set(smart_active) - set(speed_active)
        speed_only = set(speed_active) - set(smart_active)
        both_types = set(smart_active) & set(speed_active)

        return {
            'smart_active_tokens': smart_active,
            'speed_active_tokens': speed_active,
            'all_active_tokens': all_active,
            'activity_breakdown': {
                'only_smart_count': len(smart_only),
                'only_speed_count': len(speed_only),
                'both_types_count': len(both_types),
                'total_active_count': len(all_active)
            }
        }

    def _aggregate_interval_data(self, interval_start: datetime, interval_end: datetime) -> Dict[str, Any]:
        """Агрегация данных за конкретный интервал с группировкой по token_address"""
        processing_start = time.time()

        cursor = self.db_connection.cursor()

        # Получаем все записи за интервал (используем timestamp вместо created_at)
        cursor.execute('''
            SELECT
                token_address, symbol, from_address, to_address,
                value_tokens, value_usd, gas_used, has_errors
            FROM raw_transfers
            WHERE timestamp >= ? AND timestamp < ?
        ''', (interval_start.isoformat(), interval_end.isoformat()))

        raw_records = cursor.fetchall()

        # Агрегация данных по token_address (не по symbol!)
        token_stats = defaultdict(lambda: {
            'symbol': 'UNKNOWN',
            'token_address': '',
            'transactions': 0,
            'volume_tokens': 0.0,
            'volume_usd': 0.0,
            'total_gas_used': 0,
            'whale_count': 0,
            'error_count': 0  # Добавляем счетчик ошибочных записей
        })

        total_transactions = 0
        total_volume_usd = 0.0
        total_gas_used = 0
        total_error_records = 0

        for record in raw_records:
            # Группируем по адресу контракта
            token_address = record['token_address']
            if not token_address:
                continue  # Пропускаем записи без адреса

            stats = token_stats[token_address]

            # Сохраняем метаданные токена (берем из первой записи)
            if stats['transactions'] == 0:  # Первая запись для этого адреса
                stats['symbol'] = record['symbol'] or 'UNKNOWN'
                stats['token_address'] = token_address

            # Агрегируем статистику
            stats['transactions'] += 1
            stats['volume_tokens'] += record['value_tokens'] or 0
            stats['volume_usd'] += record['value_usd'] or 0
            stats['total_gas_used'] += record['gas_used'] or 0


            # Whale транзакции (только если есть USD стоимость)
            if (record['value_usd'] or 0) >= self.config.WHALE_THRESHOLD:
                stats['whale_count'] += 1

            # Счетчик ошибочных записей
            if record['has_errors']:
                stats['error_count'] += 1
                total_error_records += 1

            # Общая статистика
            total_transactions += 1
            total_volume_usd += record['value_usd'] or 0
            total_gas_used += record['gas_used'] or 0

        # Преобразуем sets в counts и создаем финальную статистику
        final_token_stats = {}
        for token_address, stats in token_stats.items():
            final_token_stats[token_address] = {
                'symbol': stats['symbol'],
                'token_address': token_address,
                'transactions': stats['transactions'],
                'volume_tokens': round(stats['volume_tokens'], 6),
                'volume_usd': round(stats['volume_usd'], 2),
                'total_gas_used': stats['total_gas_used'],
                'whale_count': stats['whale_count'],
                'error_count': stats['error_count'],
                'error_rate': round(stats['error_count'] / max(stats['transactions'], 1) * 100, 1)
            }

        interval_data = {
            'interval_start': interval_start,
            'interval_end': interval_end,
            'total_transactions': total_transactions,
            'total_volume_usd': round(total_volume_usd, 2),
            'total_gas_used': total_gas_used,
            'total_error_records': total_error_records,
            'error_rate_percent': round(total_error_records / max(total_transactions, 1) * 100, 1),
            'unique_tokens': len(final_token_stats),
            'token_stats': final_token_stats,
            'raw_records_count': len(raw_records)
        }

        # Определяем активность токенов
        active_tokens = self.activity_detector.update_activity(interval_data)

        processing_time = (time.time() - processing_start) * 1000

        return {
            'interval_data': interval_data,
            'active_tokens': active_tokens,
            'processing_time_ms': processing_time
        }

    def _save_interval(self, result: Dict) -> None:
        """Сохранение результатов обработки интервала (в памяти, не в БД)"""
        # API сервер теперь работает только в режиме чтения из raw_transfers
        # Не сохраняем агрегированные данные в БД, только держим в кеше
        pass

    async def _process_single_interval(self, interval_start: datetime, interval_end: datetime) -> None:
        """Обработка одного интервала"""
        try:
            result = await asyncio.to_thread(
                self._aggregate_interval_data,
                interval_start,
                interval_end
            )

            # Сохраняем в БД
            await asyncio.to_thread(self._save_interval, result)

            # Получаем классификацию активности для кеша
            activity_data = self.classify_token_activity(result['interval_data']['token_stats'])

            # Обновляем кеш текущего интервала
            self.current_interval_cache = {
                'timestamp': interval_start.strftime('%Y-%m-%d %H:%M:%S'),
                'interval_end': interval_end.strftime('%Y-%m-%d %H:%M:%S'),
                'total_transactions': result['interval_data']['total_transactions'],
                'total_volume_usd': result['interval_data']['total_volume_usd'],
                'total_gas_used': result['interval_data']['total_gas_used'],
                'smart_active_tokens': activity_data['smart_active_tokens'],
                'speed_active_tokens': activity_data['speed_active_tokens'],
                'all_active_tokens': activity_data['all_active_tokens'],
                'activity_breakdown': activity_data['activity_breakdown'],
                'token_data': result['interval_data']['token_stats'],
                'processing_time_ms': result['processing_time_ms'],
                'raw_records_processed': result['interval_data']['raw_records_count']
            }

            # Добавляем интервал в кеш истории
            history_item = {
                'timestamp': interval_start.strftime('%Y-%m-%d %H:%M:%S'),
                'interval_end': interval_end.strftime('%Y-%m-%d %H:%M:%S'),
                'total_transactions': result['interval_data']['total_transactions'],
                'total_volume_usd': result['interval_data']['total_volume_usd'],
                'total_gas_used': result['interval_data']['total_gas_used'],
                'smart_active_tokens': activity_data['smart_active_tokens'],
                'speed_active_tokens': activity_data['speed_active_tokens'],
                'all_active_tokens': activity_data['all_active_tokens'],
                'activity_breakdown': activity_data['activity_breakdown'],
                'token_data': result['interval_data']['token_stats'],
                'processing_time_ms': result['processing_time_ms'],
                'unique_tokens': result['interval_data']['unique_tokens']
            }

            self.history_cache.append(history_item)

            # Ограничиваем размер кеша
            if len(self.history_cache) > self.max_history_intervals:
                self.history_cache.pop(0)  # Удаляем самый старый

            self.processed_intervals_total += 1
            self.last_processing_time = datetime.now()

            # Убрали логи для производительности

        except Exception as e:
            self.processing_errors += 1
            logger.error(f"Ошибка обработки интервала {interval_start}: {e}")

            # Создаем пустой интервал при ошибке
            self.current_interval_cache = {
                'timestamp': interval_start.strftime('%Y-%m-%d %H:%M:%S'),
                'interval_end': interval_end.strftime('%Y-%m-%d %H:%M:%S'),
                'total_transactions': 0,
                'total_volume_usd': 0.0,
                'total_gas_used': 0,
                'smart_active_tokens': [],
                'speed_active_tokens': [],
                'all_active_tokens': [],
                'activity_breakdown': {
                    'only_smart_count': 0,
                    'only_speed_count': 0,
                    'both_types_count': 0,
                    'total_active_count': 0
                },
                'token_data': {},
                'processing_time_ms': 0.0,
                'raw_records_processed': 0,
                'error': str(e)
            }

    async def time_based_processing_loop(self):
        """Основной цикл обработки с точным таймингом и экспортом в Excel"""
        # Убрали лог запуска для производительности

        # Получаем последнюю запись из raw_transfers для определения времени
        cursor = self.db_connection.cursor()
        cursor.execute('''
            SELECT MAX(timestamp) FROM raw_transfers
        ''')
        result = cursor.fetchone()

        if result[0]:
            last_data_time = datetime.fromisoformat(result[0])
            last_processed, _ = self.time_engine.get_interval_boundaries(last_data_time)
        else:
            # Если данных нет, начинаем с текущего интервала
            last_processed, _ = self.time_engine.get_current_interval()
            last_processed -= timedelta(seconds=self.config.INTERVAL_SECONDS)

        while True:
            try:
                current_time = datetime.now()
                current_interval_start, current_interval_end = self.time_engine.get_current_interval()

                # Обрабатываем все пропущенные интервалы до текущего (исключая текущий)
                next_to_process = last_processed + timedelta(seconds=self.config.INTERVAL_SECONDS)

                while next_to_process < current_interval_start:
                    process_end = next_to_process + timedelta(seconds=self.config.INTERVAL_SECONDS)

                    await self._process_single_interval(next_to_process, process_end)

                    last_processed = next_to_process
                    next_to_process = last_processed + timedelta(seconds=self.config.INTERVAL_SECONDS)

                # Проверяем, нужен ли экспорт в Excel
                if self.excel_exporter.should_export():
                    export_task = asyncio.create_task(self._export_to_excel())
                    # Не ждем завершения экспорта, продолжаем работу

                # Ждем до начала следующего интервала
                seconds_to_wait = self.time_engine.seconds_until_next_interval()
                if seconds_to_wait > 0:
                    await asyncio.sleep(min(seconds_to_wait, self.config.INTERVAL_SECONDS))
                else:
                    # Если мы опоздали, короткая пауза
                    await asyncio.sleep(0.1)

            except Exception as e:
                logger.error(f"Ошибка в цикле обработки: {e}")
                await asyncio.sleep(1)

    async def _export_to_excel(self):
        """Фоновый экспорт данных в Excel"""
        try:
            # Заменить на новый метод
            success = await self.excel_exporter.append_interval_data(self.db_connection)
            if success:
                self.excel_exporter.mark_exported()
        except Exception as e:
            logger.error(f"❌ Ошибка экспорта в Excel: {e}")

    async def get_current_data(self) -> Dict[str, Any]:
        """Получение данных текущего интервала"""
        if self.current_interval_cache:
            return dict(self.current_interval_cache)

        # Fallback - пустые данные
        current_start, current_end = self.time_engine.get_current_interval()
        return {
            'timestamp': current_start.strftime('%Y-%m-%d %H:%M:%S'),
            'interval_end': current_end.strftime('%Y-%m-%d %H:%M:%S'),
            'total_transactions': 0,
            'total_volume_usd': 0.0,
            'total_gas_used': 0,
            'smart_active_tokens': [],
            'speed_active_tokens': [],
            'all_active_tokens': [],
            'activity_breakdown': {
                'only_smart_count': 0,
                'only_speed_count': 0,
                'both_types_count': 0,
                'total_active_count': 0
            },
            'token_data': {},
            'processing_time_ms': 0.0,
            'raw_records_processed': 0
        }

    async def get_history_data(self, intervals: int = 10) -> List[Dict[str, Any]]:
        """Получение истории интервалов из кеша в памяти"""

        # Берем последние N интервалов из кеша
        if len(self.history_cache) >= intervals:
            # Достаточно данных в кеше - возвращаем последние интервалы
            return self.history_cache[-intervals:]
        else:
            # В кеше мало данных - возвращаем что есть
            logger.warning(f"В кеше только {len(self.history_cache)} интервалов, запрошено {intervals}")
            return self.history_cache.copy()

    async def get_health_status(self) -> Dict[str, Any]:
        """Статус системы"""
        db_status = "OK"
        db_transfers_count = 0
        try:
            cursor = self.db_connection.cursor()
            cursor.execute("SELECT COUNT(*) FROM raw_transfers")
            db_transfers_count = cursor.fetchone()[0]
        except Exception:
            db_status = "Error"

        current_start, _ = self.time_engine.get_current_interval()
        next_start = self.time_engine.get_next_interval_start()

        # Проверка точности времени
        time_precision = "OK"
        if self.processing_errors > 0:
            time_precision = f"Errors: {self.processing_errors}"

        return {
            'status': 'Running',
            'database_status': db_status,
            'last_processing_time': self.last_processing_time,
            'processed_intervals_total': self.processed_intervals_total,
            'current_interval_start': current_start,
            'next_interval_start': next_start,
            'time_precision_status': time_precision,
            'database_transfers_count': db_transfers_count,
            'active_tokens_count': len(self.activity_detector.active_tokens),
            'processing_errors': self.processing_errors,
            'excel_export_enabled': self.config.EXCEL_EXPORT_ENABLED,
            'excel_export_dir': self.config.EXCEL_EXPORT_DIR
        }

# =====================================================
# FASTAPI ПРИЛОЖЕНИЕ
# =====================================================
app = FastAPI(title="Time-Focused Token Analytics", version="3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

analytics_system: Optional[TimeBasedAnalytics] = None

@app.on_event("startup")
async def startup_event():
    global analytics_system
    config = TimeConfig()
    analytics_system = TimeBasedAnalytics(config)
    asyncio.create_task(analytics_system.time_based_processing_loop())
    # Убрали лог запуска сервера для производительности

@app.get("/api/tokens/current", response_model=APIResponse)
async def get_current_interval():
    """Текущий интервал"""
    start_time = time.time()
    try:
        data = await analytics_system.get_current_data()
        execution_time = (time.time() - start_time) * 1000

        return APIResponse(
            success=True,
            data=data,
            timestamp=datetime.now(),
            execution_time_ms=round(execution_time, 2)
        )

    except Exception as e:
        logger.error(f"Ошибка API /current: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/tokens/history", response_model=APIResponse)
async def get_history(intervals: int = 10):
    """История интервалов"""
    start_time = time.time()
    try:
        if intervals < 1 or intervals > 1000:
            raise HTTPException(status_code=400, detail="intervals должно быть от 1 до 1000")

        history = await analytics_system.get_history_data(intervals)
        execution_time = (time.time() - start_time) * 1000

        data = {
            "history": history,
            "count": len(history),
            "requested_intervals": intervals,
            "interval_duration_seconds": analytics_system.config.INTERVAL_SECONDS
        }

        return APIResponse(
            success=True,
            data=data,
            timestamp=datetime.now(),
            execution_time_ms=round(execution_time, 2)
        )

    except HTTPException:
        raise
    except Exception as error:
        logger.error(f"Ошибка API /history: {error}")
        raise HTTPException(status_code=500, detail=str(error))

@app.get("/api/health", response_model=SystemHealth)
async def get_system_health():
    """Статус системы"""
    try:
        health_data = await analytics_system.get_health_status()
        return SystemHealth(**health_data)

    except Exception as e:
        logger.error(f"Ошибка API /health: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/time/info")
async def get_time_info():
    """Информация о временных интервалах"""
    current_start, current_end = analytics_system.time_engine.get_current_interval()
    next_start = analytics_system.time_engine.get_next_interval_start()
    seconds_until_next = analytics_system.time_engine.seconds_until_next_interval()

    return {
        "current_time": datetime.now().isoformat(),
        "current_interval": {
            "start": current_start.isoformat(),
            "end": current_end.isoformat()
        },
        "next_interval_start": next_start.isoformat(),
        "seconds_until_next_interval": round(seconds_until_next, 1),
        "interval_duration_seconds": analytics_system.config.INTERVAL_SECONDS
    }

@app.get("/api/export/excel")
async def trigger_excel_export(hours: int = 1):
    """Ручной запуск экспорта в Excel"""
    if not analytics_system.config.EXCEL_EXPORT_ENABLED:
        raise HTTPException(status_code=400, detail="Excel экспорт отключен в конфигурации")

    if hours < 1 or hours > 24:
        raise HTTPException(status_code=400, detail="hours должно быть от 1 до 24")

    try:
        start_time = time.time()
        success = await analytics_system.excel_exporter.append_interval_data(
            analytics_system.db_connection
        )
        execution_time = (time.time() - start_time) * 1000

        if success:
            return {
                "success": True,
                "message": f"Excel экспорт завершен за {execution_time:.0f}мс",
                "filename": analytics_system.excel_exporter.current_session_file,
                "export_dir": analytics_system.config.EXCEL_EXPORT_DIR,
                "hours_exported": hours
            }
        else:
            raise HTTPException(status_code=404, detail="Нет данных для экспорта")

    except Exception as e:
        logger.error(f"Ошибка ручного экспорта: {e}")
        raise HTTPException(status_code=500, detail=f"Ошибка экспорта: {str(e)}")

@app.get("/")
async def root():
    """Главная страница"""
    return {
        "message": "Time-Focused Token Analytics API v3.0",
        "features": [
            "Точные 15-секундные интервалы",
            "Заполнение нулями при отсутствии данных",
            "Правильный расчет времени с использованием created_at",
            "Синхронизация с реальным временем"
        ],
        "endpoints": [
            "/api/tokens/current - текущий интервал",
            "/api/tokens/history?intervals=10 - история",
            "/api/time/info - информация о времени",
            "/api/export/excel?hours=1 - экспорт в Excel",
            "/api/health - статус системы",
            "/docs - документация"
        ]
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001, log_level="info")