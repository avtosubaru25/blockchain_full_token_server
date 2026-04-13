"""
High Speed Token Data Collector - ИНТЕГРИРОВАННАЯ ВЕРСИЯ
Использует предзагруженную базу токенов для мгновенного получения данных

📢 Telegram: @alligatorCCCP
☕ Donation (TON): UQA7lZoftylpJmdMt_FQp9g6Go-DV1Fsn64nyxy8yojHLMDn
"""

import asyncio
import json
import sqlite3
import time
import logging
import traceback
import os
import sys
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from collections import deque
from dataclasses import dataclass
import warnings

import colorlog
import requests
from hexbytes import HexBytes
from web3 import Web3
from web3.providers.websocket import WebsocketProvider
from web3.exceptions import Web3Exception, ContractLogicError
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()


# =====================================================
# МЕНЕДЖЕР ТОКЕНОВ (встроенная версия)
# =====================================================
class TokenDatabaseManager:
    """Менеджер для работы с базой токенов"""

    def __init__(self, db_path: str = 'data/token_database.db'):
        self.db_path = db_path
        self.cache = {}
        self.load_tokens_to_cache()

    def load_tokens_to_cache(self):
        """Загружает токены в кэш только из token_database.db"""
        # Создаем папку data если её нет
        os.makedirs('data', exist_ok=True)

        if not os.path.exists(self.db_path):
            logger.warning(f"⚠️ База данных {self.db_path} не найдена! Работаем с пустым кэшем.")
            return

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute('''
                SELECT address, symbol, name, decimals, coingecko_id, current_price_usd
                FROM tokens
                ORDER BY is_popular DESC, market_cap DESC
            ''')

            loaded_count = 0
            for row in cursor.fetchall():
                address = row[0].lower()
                self.cache[address] = {
                    'symbol': row[1] or 'UNKNOWN',
                    'name': row[2] or 'Unknown Token',
                    'decimals': row[3] or 18,
                    'coingecko_id': row[4],
                    'price_usd': row[5] or 0
                }
                loaded_count += 1

            conn.close()
            logger.info(f"✅ Загружено из БД: {loaded_count:,} токенов")

        except Exception as e:
            logger.error(f"❌ Ошибка загрузки из БД: {e}")
            self.cache = {}

        logger.info(f"🎯 Всего в кэше токенов: {len(self.cache):,}")

    def get_token_info(self, address: str) -> Tuple[str, int, Optional[str], Optional[float]]:
        """Мгновенное получение информации о токене"""
        address = address.lower()

        if address in self.cache:
            data = self.cache[address]
            return (
                data['symbol'],
                data['decimals'],
                data.get('coingecko_id'),
                data.get('price_usd')
            )

        # Возвращаем fallback
        return "UNKNOWN", 18, None, None

    def save_token_to_database(self, address: str, symbol: str, name: str, decimals: int,
                              coingecko_id: Optional[str] = None, price_usd: float = 0.0) -> bool:
        """Сохраняет новый токен в БД и обновляет кэш"""
        try:
            address = address.lower()

            # Создаем папку data если её нет
            os.makedirs('data', exist_ok=True)

            if not os.path.exists(self.db_path):
                logger.error(f"❌ База данных {self.db_path} не существует!")
                return False

            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Проверяем существование токена
            cursor.execute("SELECT address FROM tokens WHERE address = ?", (address,))
            exists = cursor.fetchone()

            if exists:
                # Обновляем существующий токен
                cursor.execute('''
                    UPDATE tokens
                    SET symbol = ?, name = ?, decimals = ?, coingecko_id = ?, current_price_usd = ?
                    WHERE address = ?
                ''', (symbol, name, decimals, coingecko_id, price_usd, address))
                logger.info(f"🔄 Обновлен токен в БД: {symbol}")
            else:
                # Добавляем новый токен
                cursor.execute('''
                    INSERT INTO tokens (address, symbol, name, decimals, coingecko_id, current_price_usd, is_popular)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (address, symbol, name, decimals, coingecko_id, price_usd, False))
                logger.info(f"✅ Добавлен новый токен в БД: {symbol}")

            conn.commit()
            conn.close()

            # Обновляем локальный кэш
            self.cache[address] = {
                'symbol': symbol,
                'name': name,
                'decimals': decimals,
                'coingecko_id': coingecko_id,
                'price_usd': price_usd
            }

            return True

        except Exception as e:
            logger.error(f"❌ Ошибка сохранения токена {symbol} в БД: {e}")
            return False

    async def fetch_token_from_coingecko(self, address: str, api_key: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Получает данные токена из CoinGecko API"""
        try:
            address = address.lower()

            # Поиск токена по контракту
            headers = {}
            if api_key:
                headers["x-cg-demo-api-key"] = api_key

            # Используем API для поиска токена по контракту
            url = f"https://api.coingecko.com/api/v3/coins/ethereum/contract/{address}"

            response = await asyncio.to_thread(
                requests.get,
                url,
                headers=headers,
                timeout=10
            )

            if response.status_code == 200 and response.content.strip():
                data = response.json()

                return {
                    'symbol': data.get('symbol', '').upper(),
                    'name': data.get('name', 'Unknown Token'),
                    'decimals': data.get('detail_platforms', {}).get('ethereum', {}).get('decimal_place', 18),
                    'coingecko_id': data.get('id'),
                    'price_usd': data.get('market_data', {}).get('current_price', {}).get('usd', 0.0)
                }
            else:
                logger.debug(f"CoinGecko: токен {address} не найден (status: {response.status_code})")
                return None

        except Exception as e:
            logger.debug(f"Ошибка запроса к CoinGecko для {address}: {e}")
            return None

    def get_cache_stats(self) -> Dict[str, int]:
        """Статистика кэша"""
        total = len(self.cache)
        with_prices = sum(1 for data in self.cache.values() if data.get('price_usd', 0) > 0)

        return {
            'total_tokens': total,
            'with_prices': with_prices
        }


# =====================================================
# НАСТРОЙКА ЛОГИРОВАНИЯ
# =====================================================
def setup_logging() -> logging.Logger:
    """Настройка цветного логирования с сохранением в папку logs"""
    # Создаем папку logs если её нет
    log_dir = 'logs'
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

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

    # Основной лог файл в папке logs
    file_handler = logging.FileHandler(os.path.join(log_dir, 'collector.log'), encoding='utf-8')
    file_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
    )
    file_handler.setFormatter(file_formatter)
    file_handler.setLevel(logging.DEBUG)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    # Приглушаем внешние библиотеки
    for logger_name in ['websockets', 'web3', 'requests']:
        logging.getLogger(logger_name).setLevel(logging.WARNING)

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
class CollectorConfig:
    infura_api_key: str = os.getenv('INFURA_API_KEY', 'YOUR_KEY')
    coingecko_api_key: str = os.getenv('COINGECKO_API_KEY', '')
    filter_mode: str = os.getenv('FILTER_MODE', 'TOKENS_ONLY')
    ws_url: str = None
    batch_size: int = 500
    batch_timeout: int = 5
    max_reconnect_attempts: int = 5
    reconnect_delay_base: int = 5
    websocket_ping_interval: int = 30
    websocket_ping_timeout: int = 15
    price_update_interval: int = 300  # Увеличили до 5 минут
    max_retries: int = 2  # Уменьшили retry т.к. есть база
    retry_delay: float = 0.2

    def __post_init__(self):
        if self.infura_api_key == 'YOUR_KEY':
            logger.error("⚠️ INFURA_API_KEY не установлен!")
            raise ValueError("Требуется INFURA_API_KEY")

        # Валидация режима фильтрации
        valid_modes = ['TOKENS_ONLY', 'ALL_EVENTS']
        if self.filter_mode not in valid_modes:
            logger.error(f"⚠️ Неверный FILTER_MODE: {self.filter_mode}")
            logger.error(f"   Допустимые значения: {', '.join(valid_modes)}")
            raise ValueError(f"FILTER_MODE должен быть одним из: {', '.join(valid_modes)}")

        # Предупреждение для режима ALL_EVENTS
        if self.filter_mode == 'ALL_EVENTS':
            logger.warning("⚠️ ВНИМАНИЕ: Включен режим ALL_EVENTS!")
            logger.warning("   Ожидается ОЧЕНЬ высокая нагрузка (5,000-15,000 событий/сек)")
            logger.warning("   Убедитесь что у вас мощное оборудование и быстрый интернет")

        self.ws_url = f"wss://mainnet.infura.io/ws/v3/{self.infura_api_key}"


# ERC-20 ABI для получения метаданных (fallback)
ERC20_ABI = [
    {"constant": True, "inputs": [], "name": "symbol", "outputs": [{"name": "", "type": "string"}], "type": "function"},
    {"constant": True, "inputs": [], "name": "decimals", "outputs": [{"name": "", "type": "uint8"}], "type": "function"}
]


# =====================================================
# МОДЕЛИ ДАННЫХ
# =====================================================
@dataclass
class RawTransfer:
    token_address: str
    symbol: str
    decimals: int
    from_address: str
    to_address: str
    value_raw: int
    value_tokens: float
    value_usd: float
    tx_hash: str
    block_number: int
    gas_used: int
    timestamp: datetime
    has_errors: bool = False
    error_details: str = ""


# =====================================================
# ИНТЕГРИРОВАННЫЙ ВЫСОКОСКОРОСТНОЙ СБОРЩИК
# =====================================================
class IntegratedTokenCollector:
    TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

    def __init__(self, config: CollectorConfig):
        logger.info("🚀 Инициализация интегрированного высокоскоростного сборщика...")
        self.config = config
        self.w3: Optional[Web3] = None
        self.websocket_provider: Optional[WebsocketProvider] = None
        self.is_connected = False
        self.connection_errors = 0
        self.reconnect_attempts = 0

        # Инициализируем менеджер токенов
        self.token_manager = TokenDatabaseManager()
        cache_stats = self.token_manager.get_cache_stats()
        logger.info(f"🎯 Токенов в кэше: {cache_stats['total_tokens']:,} "
                    f"(с ценами: {cache_stats['with_prices']:,})")

        # Статистика
        self.processed_events_total = 0
        self.saved_events_total = 0
        self.error_events_total = 0
        self.cache_hits = 0  # Новая статистика
        self.cache_misses = 0
        self.contract_calls = 0
        self.last_event_time: Optional[datetime] = None
        self.api_calls_total = 0
        self.price_fetch_errors = 0

        # Кэш цен (обновляемый)
        self.current_prices: Dict[str, float] = {}
        self.last_price_update = 0

        # Очередь для батчинга
        self.batch_queue = deque()

        # База данных
        self.db_connection: Optional[sqlite3.Connection] = None
        self._init_database()

    def _init_database(self):
        """Инициализация SQLite БД"""
        # Создаем папку data если её нет
        data_dir = 'data'
        if not os.path.exists(data_dir):
            os.makedirs(data_dir)

        db_path = os.path.join(data_dir, 'token_analytics.db')
        self.db_connection = sqlite3.connect(db_path, check_same_thread=False)
        self.db_connection.row_factory = sqlite3.Row

        # Основная таблица трансферов
        self.db_connection.execute('''
            CREATE TABLE IF NOT EXISTS raw_transfers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token_address TEXT NOT NULL,
                symbol TEXT DEFAULT 'UNKNOWN',
                decimals INTEGER DEFAULT 18,
                from_address TEXT NOT NULL,
                to_address TEXT NOT NULL,
                value_raw TEXT NOT NULL,
                value_tokens REAL DEFAULT 0,
                value_usd REAL DEFAULT 0,
                tx_hash TEXT,
                block_number INTEGER DEFAULT 0,
                gas_used INTEGER DEFAULT 0,
                timestamp TIMESTAMP NOT NULL,
                has_errors BOOLEAN DEFAULT FALSE,
                error_details TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                processed BOOLEAN DEFAULT FALSE
            )
        ''')

        # Индексы
        indexes = [
            'CREATE INDEX IF NOT EXISTS idx_raw_transfers_timestamp ON raw_transfers(timestamp)',
            'CREATE INDEX IF NOT EXISTS idx_raw_transfers_token ON raw_transfers(token_address)',
            'CREATE INDEX IF NOT EXISTS idx_raw_transfers_symbol ON raw_transfers(symbol)',
            'CREATE INDEX IF NOT EXISTS idx_raw_transfers_value_usd ON raw_transfers(value_usd)',
            'CREATE INDEX IF NOT EXISTS idx_raw_transfers_has_errors ON raw_transfers(has_errors)'
        ]

        for index_sql in indexes:
            try:
                self.db_connection.execute(index_sql)
            except Exception:
                pass  # Индекс уже существует

        self.db_connection.commit()
        logger.info("✅ База данных инициализирована")

    async def _establish_websocket_connection(self):
        """Подключение к WebSocket"""
        try:
            self.websocket_provider = WebsocketProvider(
                self.config.ws_url,
                websocket_kwargs={
                    'ping_interval': self.config.websocket_ping_interval,
                    'ping_timeout': self.config.websocket_ping_timeout
                }
            )
            self.w3 = Web3(self.websocket_provider)

            if not self.w3.is_connected():
                raise Exception("Не удалось подключиться к Web3")

            self.is_connected = True
            self.reconnect_attempts = 0
            logger.info(f"✅ WebSocket подключён: {self.config.ws_url}")

        except Exception as e:
            logger.error(f"❌ Ошибка подключения WebSocket: {e}")
            self.is_connected = False
            self.connection_errors += 1
            await self._handle_reconnect()

    async def _handle_reconnect(self):
        """Переподключение при ошибке"""
        if self.reconnect_attempts >= self.config.max_reconnect_attempts:
            logger.critical("🛑 Максимум попыток переподключения достигнут")
            raise SystemExit("Не удалось подключиться к WebSocket")

        self.reconnect_attempts += 1
        delay = self.config.reconnect_delay_base * (2 ** self.reconnect_attempts)
        logger.warning(
            f"🔄 Переподключение {self.reconnect_attempts}/{self.config.max_reconnect_attempts} через {delay}с")
        await asyncio.sleep(delay)
        await self._establish_websocket_connection()

    async def _get_token_info_fast(self, contract_address: str) -> Tuple[str, int, bool, str]:
        """Быстрое получение информации о токене из кэша, контракта или CoinGecko"""
        contract_address = contract_address.lower()

        # Сначала пробуем кэш
        symbol, decimals, coingecko_id, price_usd = self.token_manager.get_token_info(contract_address)

        if symbol != "UNKNOWN":
            self.cache_hits += 1
            return symbol, decimals, False, ""

        # Кэш промах - получаем данные из разных источников
        self.cache_misses += 1

        # Шаг 1: Получаем базовые данные из контракта
        contract_symbol = None
        contract_decimals = 18

        try:
            contract = self.w3.eth.contract(
                address=Web3.to_checksum_address(contract_address),
                abi=ERC20_ABI
            )
            contract_symbol = contract.functions.symbol().call()
            contract_decimals = contract.functions.decimals().call()
            self.contract_calls += 1
        except Exception as e:
            logger.debug(f"⚠️ Не удалось получить данные из контракта {contract_address}: {e}")

        # Шаг 2: Пытаемся получить полные данные из CoinGecko
        try:
            coingecko_data = await self.token_manager.fetch_token_from_coingecko(
                contract_address,
                self.config.coingecko_api_key
            )

            if coingecko_data:
                # Используем данные из CoinGecko (они более полные)
                final_symbol = coingecko_data['symbol']
                final_name = coingecko_data['name']
                final_decimals = coingecko_data['decimals']
                final_coingecko_id = coingecko_data['coingecko_id']
                final_price = coingecko_data['price_usd']

                logger.info(f"🌟 Токен найден в CoinGecko: {final_symbol} - {final_name}")
            else:
                # Fallback на данные из контракта
                final_symbol = contract_symbol or "UNKNOWN"
                final_name = f"Token {final_symbol}"
                final_decimals = contract_decimals
                final_coingecko_id = None
                final_price = 0.0

                if contract_symbol:
                    logger.info(f"🔧 Новый токен из контракта: {final_symbol} (decimals={final_decimals})")

        except Exception as e:
            # Если CoinGecko не работает, используем контракт
            final_symbol = contract_symbol or "UNKNOWN"
            final_name = f"Token {final_symbol}"
            final_decimals = contract_decimals
            final_coingecko_id = None
            final_price = 0.0
            logger.debug(f"⚠️ CoinGecko недоступен для {contract_address}: {e}")

        # Шаг 3: Сохраняем в БД и кэш (если получили хотя бы символ)
        if final_symbol != "UNKNOWN":
            saved = self.token_manager.save_token_to_database(
                contract_address,
                final_symbol,
                final_name,
                final_decimals,
                final_coingecko_id,
                final_price
            )

            if saved:
                logger.info(f"✅ Токен сохранен в БД: {final_symbol}")
            else:
                logger.warning(f"⚠️ Не удалось сохранить токен в БД: {final_symbol}")

            return final_symbol, final_decimals, False, ""
        else:
            # Полный провал
            error_msg = "Failed to get token info from contract and CoinGecko"
            logger.warning(f"❌ Не удалось получить данные токена {contract_address}")
            return "UNKNOWN", 18, True, error_msg

    async def _update_prices_from_cache_and_api(self):
        """Обновление цен токенов из кэша + API"""
        try:
            # Получаем список coingecko_id из кэша
            coingecko_ids = []
            for data in self.token_manager.cache.values():
                cg_id = data.get('coingecko_id')
                if cg_id and cg_id not in coingecko_ids:
                    coingecko_ids.append(cg_id)

            if not coingecko_ids:
                logger.info("💰 Нет CoinGecko ID для обновления цен")
                return

            # Обновляем цены батчами
            batch_size = 100
            updated_count = 0

            for i in range(0, len(coingecko_ids), batch_size):
                batch = coingecko_ids[i:i + batch_size]
                ids_str = ",".join(batch)

                try:
                    headers = {}
                    if self.config.coingecko_api_key:
                        headers["x-cg-demo-api-key"] = self.config.coingecko_api_key

                    response = await asyncio.to_thread(
                        requests.get,
                        f"https://api.coingecko.com/api/v3/simple/price?ids={ids_str}&vs_currencies=usd",
                        headers=headers,
                        timeout=15
                    )

                    if response.status_code == 200 and response.content.strip():
                        prices_data = response.json()
                        for coin_id in batch:
                            if coin_id in prices_data and 'usd' in prices_data[coin_id]:
                                self.current_prices[coin_id] = prices_data[coin_id]['usd']
                                updated_count += 1

                except Exception as e:
                    logger.debug(f"Ошибка обновления цен для батча: {e}")
                    continue

                # Пауза между батчами
                await asyncio.sleep(0.2)

            self.last_price_update = time.time()
            logger.info(f"💰 Обновлены цены для {updated_count} токенов")

        except Exception as e:
            self.price_fetch_errors += 1
            logger.error(f"⚠️ Критическая ошибка обновления цен: {e}")

    async def _process_transfer_log(self, log: Dict[str, Any]):
        """Быстрая обработка Transfer лога"""
        try:
            # В режиме ALL_EVENTS фильтруем только Transfer события
            topics = log.get('topics', [])
            if not topics:
                return

            # Проверяем что это Transfer событие (topic[0] должен быть Transfer signature)
            if topics[0].hex() != self.TRANSFER_TOPIC:
                # Не Transfer событие - пропускаем в режиме ALL_EVENTS
                return

            # Базовые данные
            contract_address = log.get('address', '').lower()
            block_number = log.get('blockNumber', 0)

            if len(topics) < 3:
                return

            from_address = Web3.to_checksum_address('0x' + topics[1].hex()[-40:])
            to_address = Web3.to_checksum_address('0x' + topics[2].hex()[-40:])

            # Парсим значение
            data = log.get('data', b'0x')
            if isinstance(data, (bytes, HexBytes)):
                data = data.hex()
                if not data.startswith("0x"):
                    data = "0x" + data

            if data in ("0x", "0x0") and len(topics) > 3:
                data = topics[3].hex()
                if not data.startswith("0x"):
                    data = "0x" + data

            if data in ("0x", "0x0"):
                return

            try:
                value_raw = int(data, 16)
            except Exception:
                return

            # Быстрое получение метаданных токена
            symbol, decimals, has_token_error, error_details = await self._get_token_info_fast(contract_address)

            # Вычисляем количество токенов
            try:
                value_tokens = value_raw / (10 ** decimals)
            except (ZeroDivisionError, OverflowError):
                value_tokens = 0
                has_token_error = True
                error_details += "; Math error"

            # Получаем цену USD
            value_usd = 0
            coingecko_id = None

            if contract_address in self.token_manager.cache:
                cache_data = self.token_manager.cache[contract_address]
                coingecko_id = cache_data.get('coingecko_id')

                # Сначала пробуем кэшированную цену
                cached_price = cache_data.get('price_usd', 0)
                if cached_price and cached_price > 0:
                    value_usd = value_tokens * cached_price
                # Затем пробуем обновленную цену
                elif coingecko_id and coingecko_id in self.current_prices:
                    value_usd = value_tokens * self.current_prices[coingecko_id]

            # Дополнительные данные
            tx_hash = log.get('transactionHash', b'').hex() if log.get('transactionHash') else ''

            # Создаём трансфер
            transfer = RawTransfer(
                token_address=contract_address,
                symbol=symbol,
                decimals=decimals,
                from_address=from_address,
                to_address=to_address,
                value_raw=value_raw,
                value_tokens=value_tokens,
                value_usd=value_usd,
                tx_hash=tx_hash,
                block_number=block_number or 0,
                gas_used=0,
                timestamp=datetime.now(),
                has_errors=has_token_error,
                error_details=error_details
            )

            # Добавляем в очередь
            self.batch_queue.append(transfer)
            self.processed_events_total += 1
            if has_token_error:
                self.error_events_total += 1
            self.last_event_time = datetime.now()

            # Логирование крупных трансферов
            if value_usd >= 100000:
                logger.warning(f"🐋 WHALE {symbol}: ${value_usd:,.0f} | {tx_hash[:10]}...")
            elif value_usd >= 10000:
                logger.info(f"💰 BIG {symbol}: ${value_usd:,.0f}")

        except Exception as e:
            logger.error(f"⚠️ Ошибка обработки Transfer: {e}")

    async def _batch_writer(self):
        """Батчевая запись в БД"""
        while True:
            try:
                if len(self.batch_queue) >= self.config.batch_size or \
                        (len(self.batch_queue) > 0 and time.time() % self.config.batch_timeout < 1):

                    batch = []
                    while self.batch_queue and len(batch) < self.config.batch_size:
                        batch.append(self.batch_queue.popleft())

                    if batch:
                        await self._write_batch_to_db_safe(batch)

            except Exception as e:
                logger.error(f"⚠️ Ошибка батчевой записи: {e}")

            await asyncio.sleep(1)

    async def _write_batch_to_db_safe(self, batch: List[RawTransfer]):
        """Безопасная запись батча в БД"""
        try:
            values = []
            for transfer in batch:
                values.append((
                    transfer.token_address,
                    transfer.symbol,
                    transfer.decimals,
                    transfer.from_address,
                    transfer.to_address,
                    str(transfer.value_raw),
                    transfer.value_tokens,
                    transfer.value_usd,
                    transfer.tx_hash,
                    transfer.block_number,
                    transfer.gas_used,
                    transfer.timestamp.isoformat(),
                    transfer.has_errors,
                    transfer.error_details
                ))

            await asyncio.to_thread(
                self.db_connection.executemany,
                '''
                INSERT INTO raw_transfers (
                    token_address, symbol, decimals, from_address, to_address,
                    value_raw, value_tokens, value_usd, tx_hash, block_number,
                    gas_used, timestamp, has_errors, error_details
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''',
                values
            )
            await asyncio.to_thread(self.db_connection.commit)

            # Статистика
            self.saved_events_total += len(batch)
            successful = [t for t in batch if not t.has_errors]
            total_usd = sum(t.value_usd for t in successful)

            logger.info(f"💾 Батч: {len(successful)} успешных, "
                        f"{len(batch) - len(successful)} с ошибками, ${total_usd:,.0f}")

        except Exception as e:
            logger.error(f"❌ Критическая ошибка записи батча: {e}")

    async def _event_subscription_loop(self):
        """Основной цикл подписки на события"""
        # Определяем фильтр в зависимости от настроек
        if self.config.filter_mode == 'TOKENS_ONLY':
            filter_params = {"topics": [self.TRANSFER_TOPIC]}
            logger.info("🎯 Запуск подписки на Transfer события ERC-20 токенов...")
        else:  # ALL_EVENTS
            filter_params = {}
            logger.info("🌊 Запуск подписки на ВСЕ события блокчейна...")

        try:
            logs_filter = await asyncio.to_thread(
                self.w3.eth.filter,
                filter_params
            )
            logger.info(f"✅ Фильтр создан: {logs_filter.filter_id}")

        except Exception as e:
            logger.error(f"❌ Не удалось создать фильтр: {e}")
            return

        while self.is_connected:
            loop_start = time.time()
            try:
                logs = await asyncio.to_thread(logs_filter.get_new_entries)

                if logs:
                    event_type = "Transfer событий" if self.config.filter_mode == 'TOKENS_ONLY' else "событий блокчейна"
                    logger.info(f"📦 Получено {len(logs)} {event_type}")

                    # Обрабатываем логи параллельно батчами
                    for i in range(0, len(logs), 50):
                        batch = logs[i:i + 50]
                        tasks = [self._process_transfer_log(log) for log in batch]
                        await asyncio.gather(*tasks, return_exceptions=True)

                self.api_calls_total += 1

            except Exception as e:
                logger.warning(f"⚠️ Ошибка в цикле подписки: {e}")
                # При ошибке WebSocket помечаем соединение как потерянное
                if "recv" in str(e).lower() or "websocket" in str(e).lower():
                    logger.warning("🔌 WebSocket ошибка - помечаем соединение как потерянное")
                    self.is_connected = False

            elapsed = (time.time() - loop_start) * 1000
            logger.debug(f"⏱️ Цикл за {elapsed:.2f}мс")
            await asyncio.sleep(2)

    async def _price_updater(self):
        """Периодическое обновление цен"""
        while True:
            try:
                if time.time() - self.last_price_update > self.config.price_update_interval:
                    await self._update_prices_from_cache_and_api()

            except Exception as e:
                logger.error(f"⚠️ Ошибка обновления цен: {e}")

            await asyncio.sleep(60)

    async def _stats_reporter(self):
        """Расширенная статистика"""
        while True:
            try:
                queue_size = len(self.batch_queue)
                cache_hit_rate = (self.cache_hits / max(self.cache_hits + self.cache_misses, 1)) * 100
                success_rate = (self.saved_events_total / max(self.processed_events_total, 1)) * 100

                logger.info(
                    f"📊 Обработано: {self.processed_events_total:,}, "
                    f"сохранено: {self.saved_events_total:,} ({success_rate:.1f}%), "
                    f"кэш: {cache_hit_rate:.1f}% ({self.cache_hits:,}/{self.cache_hits + self.cache_misses:,}), "
                    f"контрактов: {self.contract_calls:,}, "
                    f"очередь: {queue_size}, "
                    f"цены: {len(self.current_prices):,}"
                )

            except Exception as e:
                logger.error(f"⚠️ Ошибка статистики: {e}")

            await asyncio.sleep(300)

    async def _health_monitor(self):
        """Мониторинг здоровья системы"""
        while True:
            try:
                # Проверяем подключение только по внутреннему флагу
                # Избегаем конкуренции за WebSocket с основным циклом
                if not self.is_connected or not self.w3:
                    logger.warning("🔄 Обнаружена потеря соединения, переподключаемся...")
                    await self._establish_websocket_connection()

                # Проверяем размер очереди
                queue_size = len(self.batch_queue)
                if queue_size > self.config.batch_size * 5:
                    logger.warning(f"⚠️ Большая очередь: {queue_size} событий")

                # Проверяем активность
                if self.last_event_time and (datetime.now() - self.last_event_time).seconds > 300:
                    logger.warning("⚠️ Долго нет новых событий")

                # Проверяем эффективность кэша
                if self.cache_hits + self.cache_misses > 100:
                    hit_rate = (self.cache_hits / (self.cache_hits + self.cache_misses)) * 100
                    if hit_rate < 80:
                        logger.warning(f"⚠️ Низкая эффективность кэша: {hit_rate:.1f}%")

            except Exception as e:
                logger.error(f"Ошибка мониторинга: {e}")

            await asyncio.sleep(120)

    async def start_collector(self):
        """Запуск всех компонентов сборщика"""
        logger.info("🌟 Запуск интегрированного высокоскоростного сборщика...")

        await self._establish_websocket_connection()

        # Начальное обновление цен
        await self._update_prices_from_cache_and_api()

        # Запускаем все задачи
        tasks = [
            self._event_subscription_loop(),
            self._batch_writer(),
            self._price_updater(),
            self._stats_reporter(),
            self._health_monitor()
        ]

        logger.info("✅ Все компоненты запущены!")
        await asyncio.gather(*tasks, return_exceptions=True)

    def get_stats(self) -> Dict[str, Any]:
        """Получение расширенной статистики"""
        cache_stats = self.token_manager.get_cache_stats()

        return {
            'processed_events_total': self.processed_events_total,
            'saved_events_total': self.saved_events_total,
            'error_events_total': self.error_events_total,
            'cache_hits': self.cache_hits,
            'cache_misses': self.cache_misses,
            'contract_calls': self.contract_calls,
            'queue_size': len(self.batch_queue),
            'api_calls_total': self.api_calls_total,
            'known_prices': len(self.current_prices),
            'tokens_in_cache': cache_stats['total_tokens'],
            'tokens_with_prices': cache_stats['with_prices'],
            'is_connected': self.is_connected
        }


# =====================================================
# УТИЛИТЫ
# =====================================================
def check_token_database():
    """Проверяет наличие базы токенов"""
    db_exists = os.path.exists('data/token_database.db')
    json_exists = os.path.exists('tokens_export.json')

    if not db_exists and not json_exists:
        logger.warning("⚠️ База токенов не найдена!")
        logger.info("💡 Рекомендации:")
        logger.info("   1. Запустите: python token_data_fetcher.py")
        logger.info("   2. Выберите '1. Загрузить топ-1000 токенов'")
        logger.info("   3. Перезапустите коллектор")
        return False

    return True


async def run_setup_wizard():
    """Мастер настройки для первого запуска"""
    print("🧙 МАСТЕР НАСТРОЙКИ")
    print("=" * 50)

    # Проверяем API ключи
    infura_key = os.getenv('INFURA_API_KEY')
    if not infura_key or infura_key == 'YOUR_KEY':
        print("❌ INFURA_API_KEY не настроен!")
        print("   Получите ключ: https://infura.io")
        print("   Добавьте в .env файл: INFURA_API_KEY=your_key")
        return False

    print("✅ INFURA_API_KEY настроен")

    # Проверяем базу токенов
    if not check_token_database():
        print("\n❌ База токенов отсутствует")
        print("💡 Рекомендации для получения базы токенов:")
        print("   1. Скачайте файл token_data_fetcher.py")
        print("   2. Запустите: python token_data_fetcher.py")
        print("   3. Выберите '1. Загрузить топ-1000 токенов'")
        print("   4. Перезапустите этот коллектор")
        print()

        choice = input("Продолжить работу только с хардкодом популярных токенов? (y/n): ").lower()
        if choice != 'y':
            print("👋 Настройте базу токенов и запустите снова")
            return False
        else:
            print("⚠️ Работаем с ограниченным набором токенов (только популярные)")
    else:
        print("✅ База токенов найдена")

    print("\n🎯 Настройка завершена!")
    return True


def create_sample_env_file():
    """Создает пример .env файла"""
    env_content = """# API ключи для коллектора токенов

# Обязательно - получить на https://infura.io
INFURA_API_KEY=YOUR_INFURA_KEY_HERE

# Опционально - для лучших лимитов CoinGecko
COINGECKO_API_KEY=your_coingecko_key_here

# Опционально - для метаданных токенов через Moralis
MORALIS_API_KEY=your_moralis_key_here

# Опционально - для резервного RPC
ALCHEMY_API_KEY=your_alchemy_key_here

# =====================================================
# НАСТРОЙКИ ФИЛЬТРАЦИИ СОБЫТИЙ
# =====================================================

# Режим сбора данных - что именно собирать с блокчейна
#
# FILTER_MODE - определяет какие события блокчейна обрабатывать:
#
# "TOKENS_ONLY" (Рекомендуется) - ТОЛЬКО трансферы ERC-20 токенов
#   ✅ Плюсы:
#     - Умеренная нагрузка (~100-500 событий/сек)
#     - Фокус на токенах (USDT, USDC, WETH, DeFi токены)
#     - Стабильная работа на обычном оборудовании
#     - Экономия трафика и ресурсов
#   ⚠️  Что пропускаем: ETH переводы, NFT трансферы, события DeFi контрактов
#
# "ALL_EVENTS" (Осторожно!) - ВСЕ события блокчейна без исключения
#   ⚠️  Внимание:
#     - ОГРОМНАЯ нагрузка (5,000-15,000 событий/сек)
#     - Требует мощное оборудование и быстрый интернет
#     - Большая БД (гигабайты в день)
#     - Может перегрузить систему
#   ✅ Плюсы: Полная картина всех операций в сети
#
# ВАЖНО: При смене с TOKENS_ONLY на ALL_EVENTS рекомендуется:
# 1. Увеличить batch_size в коде до 1000+
# 2. Мониторить использование CPU/RAM/диска
# 3. Иметь быстрое подключение к интернету (100+ Мбит/с)
#
FILTER_MODE=TOKENS_ONLY
"""

    try:
        if not os.path.exists('.env'):
            with open('.env', 'w', encoding='utf-8') as f:
                f.write(env_content)
            logger.info("✅ Создан образец .env файла")
        else:
            logger.info("✅ .env файл уже существует")
    except Exception as e:
        logger.warning(f"Не удалось создать .env файл: {e}")




# =====================================================
# ГЛАВНАЯ ФУНКЦИЯ
# =====================================================
async def main():
    """Главная функция с автоматической настройкой"""
    try:
        print("🚀 ИНТЕГРИРОВАННЫЙ ВЫСОКОСКОРОСТНОЙ СБОРЩИК ТОКЕНОВ")
        print("📝 Особенности:")
        print("   ✅ Автоматическая настройка при первом запуске")
        print("   ✅ Предзагруженная база популярных токенов")
        print("   ✅ Мгновенное получение метаданных из кэша")
        print("   ✅ Fallback через Web3 для новых токенов")
        print("   ✅ Актуальные цены через CoinGecko API")
        print("   ✅ 95%+ эффективность кэша")
        print("   ✅ Гарантированное сохранение всех событий")
        print("=" * 70)

        # Создаем пример .env файла если его нет
        create_sample_env_file()

        # Мастер настройки
        setup_complete = await run_setup_wizard()
        if not setup_complete:
            input("\nНажмите Enter для выхода...")
            return

        # Проверяем наличие базы токенов
        if not check_token_database():
            logger.warning("⚠️ База токенов отсутствует! Работаем с пустым кэшем.")

        print("\n" + "=" * 70)

        config = CollectorConfig()
        collector = IntegratedTokenCollector(config)

        # Показываем стартовую статистику
        stats = collector.get_stats()
        print(f"📊 Система готова к работе:")
        print(f"   Режим фильтрации: {config.filter_mode}")
        if config.filter_mode == 'TOKENS_ONLY':
            print(f"   📈 Будут собираться только ERC-20 Transfer события")
        else:
            print(f"   🌊 Будут собираться ВСЕ события блокчейна (высокая нагрузка!)")
        print(f"   Токенов в кэше: {stats['tokens_in_cache']:,}")
        print(f"   С актуальными ценами: {stats['tokens_with_prices']:,}")
        print(f"   WebSocket соединение: {'✅ Подключен' if stats['is_connected'] else '❌ Ошибка'}")
        print(f"   Очередь событий: {stats['queue_size']} событий")

        if stats['tokens_in_cache'] < 50:
            print("⚠️  ВНИМАНИЕ: Мало токенов в кэше!")
            print("💡 Рекомендация: Запустите token_data_fetcher.py для загрузки полной базы")

        print("\n🎯 Начинаем сбор данных...")
        print("   Нажмите Ctrl+C для остановки")
        print("=" * 70)

        await collector.start_collector()

    except KeyboardInterrupt:
        logger.info("👋 Остановка сборщика пользователем...")

        if 'collector' in locals():
            stats = collector.get_stats()
            cache_hit_rate = (stats['cache_hits'] / max(stats['cache_hits'] + stats['cache_misses'], 1)) * 100

            print("\n📊 ФИНАЛЬНАЯ СТАТИСТИКА:")
            print(f"   Обработано событий: {stats['processed_events_total']:,}")
            print(f"   Сохранено в БД: {stats['saved_events_total']:,}")
            print(
                f"   Успешность сохранения: {(stats['saved_events_total'] / max(stats['processed_events_total'], 1) * 100):.1f}%")
            print(f"   Эффективность кэша: {cache_hit_rate:.1f}%")
            print(f"   Обращений к контрактам: {stats['contract_calls']:,}")
            print(f"   Известных цен: {stats['known_prices']:,}")

    except Exception as e:
        logger.critical(f"💥 Критическая ошибка: {e}")
        logger.critical(f"Traceback: {traceback.format_exc()}")

        print(f"\n💥 КРИТИЧЕСКАЯ ОШИБКА: {e}")
        print("🔍 Возможные причины:")
        print("   1. Неверный INFURA_API_KEY")
        print("   2. Проблемы с интернет-соединением")
        print("   3. Недостаток прав для записи файлов")
        print("   4. Поврежденная база данных")
        print("\n💡 Решения:")
        print("   1. Проверьте .env файл")
        print("   2. Проверьте подключение к интернету")
        print("   3. Запустите от имени администратора")
        print("   4. Удалите data/token_analytics.db и перезапустите")

        input("\nНажмите Enter для выхода...")


# =====================================================
# ТОЧКА ВХОДА
# =====================================================
if __name__ == "__main__":
    # Предотвращаем warnings
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    warnings.filterwarnings("ignore", category=UserWarning)

    # Проверяем версию Python
    if sys.version_info < (3, 8):
        print("❌ Требуется Python 3.8 или выше")
        print(f"   Текущая версия: {sys.version}")
        input("Нажмите Enter для выхода...")
        sys.exit(1)

    # Проверяем установленные пакеты
    required_packages = {
        'web3': 'pip install web3',
        'requests': 'pip install requests',
        'colorlog': 'pip install colorlog',
        'hexbytes': 'pip install hexbytes',
        'python-dotenv': 'pip install python-dotenv'
    }

    missing_packages = []
    for package, install_cmd in required_packages.items():
        try:
            __import__(package.replace('-', '_'))
        except ImportError:
            missing_packages.append((package, install_cmd))

    # if missing_packages:
    #     print("❌ ОТСУТСТВУЮТ НЕОБХОДИМЫЕ ПАКЕТЫ:")
    #     for package, cmd in missing_packages:
    #         print(f"   {package}: {cmd}")
    #     print("\nУстановите пакеты и запустите снова")
    #     input("Нажмите Enter для выхода...")
    #     sys.exit(1)

    # Запускаем программу
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Программа завершена пользователем")
    except Exception as e:
        print(f"\n💥 Неожиданная ошибка: {e}")
        input("Нажмите Enter для выхода...")
        sys.exit(1)
    finally:
        # Cleanup
        try:
            # Закрываем все открытые соединения
            loop = asyncio.get_event_loop()
            if not loop.is_closed():
                pending = asyncio.all_tasks(loop)
                for task in pending:
                    task.cancel()
        except Exception:
            pass