"""
Скрипт для загрузки данных о токенах из различных источников
Создает базу данных с информацией о токенах для быстрого доступа
"""

import requests
import json
import sqlite3
import time
import asyncio
import aiohttp
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import os
from dotenv import load_dotenv

load_dotenv()

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('token_fetcher.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

class TokenDataFetcher:
    def __init__(self):
        self.coingecko_api_key = os.getenv('COINGECKO_API_KEY', '')
        self.moralis_api_key = os.getenv('MORALIS_API_KEY', '')
        self.alchemy_api_key = os.getenv('ALCHEMY_API_KEY', '')

        # База данных токенов
        self.db_path = os.path.join(DATA_DIR, "token_database.db")

        self.init_database()

        # Популярные токены (хардкод для надежности)
        self.popular_tokens = self._load_popular_tokens()

    def init_database(self):
        """Инициализация базы данных токенов"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Таблица токенов
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS tokens (
                address TEXT PRIMARY KEY,
                symbol TEXT NOT NULL,
                name TEXT,
                decimals INTEGER NOT NULL,
                coingecko_id TEXT,
                current_price_usd REAL,
                market_cap REAL,
                volume_24h REAL,
                price_change_24h REAL,
                logo_url TEXT,
                description TEXT,
                website TEXT,
                twitter TEXT,
                telegram TEXT,
                is_verified BOOLEAN DEFAULT FALSE,
                is_popular BOOLEAN DEFAULT FALSE,
                source TEXT,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        def load_tokens_from_json(self, input_file: str = 'data/tokens_export.json') -> List[Dict]:
            """Загружает токены из JSON-экспорта"""
            if not os.path.exists(input_file):
                logger.error(f"Файл {input_file} не найден")
                return []

            try:
                with open(input_file, 'r', encoding='utf-8') as f:
                    tokens = json.load(f)
                logger.info(f"Загружено {len(tokens)} токенов из {input_file}")
                return tokens
            except Exception as e:
                logger.error(f"Ошибка загрузки JSON: {e}")
                return []

        def update_tokens_from_json(self, input_file: str = 'data/tokens_export.json'):
            """Обновляет БД только теми токенами, которых нет"""
            tokens = self.load_tokens_from_json(input_file)
            if not tokens:
                return

            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            new_count = 0
            updated_count = 0

            for token in tokens:
                try:
                    cursor.execute("SELECT 1 FROM tokens WHERE address = ?", (token['address'].lower(),))
                    exists = cursor.fetchone()

                    if exists:
                        # можно обновить цену или оставить как есть
                        cursor.execute('''
                            UPDATE tokens 
                            SET current_price_usd = ?, last_updated = CURRENT_TIMESTAMP
                            WHERE address = ?
                        ''', (token.get('current_price_usd', 0), token['address'].lower()))
                        updated_count += 1
                    else:
                        cursor.execute('''
                            INSERT INTO tokens (address, symbol, name, decimals, coingecko_id, 
                                                current_price_usd, is_popular, is_verified, source)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ''', (
                            token['address'].lower(),
                            token['symbol'],
                            token.get('name'),
                            token.get('decimals', 18),
                            token.get('coingecko_id'),
                            token.get('current_price_usd', 0),
                            token.get('is_popular', False),
                            token.get('is_verified', False),
                            'json_import'
                        ))
                        new_count += 1

                except Exception as e:
                    logger.error(f"Ошибка вставки/обновления токена {token.get('symbol')}: {e}")

            conn.commit()
            conn.close()

            logger.info(f"Обновление завершено: добавлено {new_count}, обновлено {updated_count}")

        # Таблица источников данных
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS data_sources (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_name TEXT NOT NULL,
                api_calls_today INTEGER DEFAULT 0,
                last_call TIMESTAMP,
                rate_limit_per_hour INTEGER,
                status TEXT DEFAULT 'active'
            )
        ''')

        # Индексы
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tokens_symbol ON tokens(symbol)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tokens_popular ON tokens(is_popular)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_tokens_updated ON tokens(last_updated)')

        conn.commit()
        conn.close()
        logger.info("База данных токенов инициализирована")

    def _load_popular_tokens(self) -> Dict[str, Dict]:
        """Загружает список популярных токенов"""
        return {
            # Stablecoins
            '0xdac17f958d2ee523a2206206994597c13d831ec7': {
                'symbol': 'USDT', 'name': 'Tether USD', 'decimals': 6,
                'coingecko_id': 'tether', 'is_popular': True
            },
            '0xa0b86a33e6441d4845e7d7e61e6b5a50c6d57b9b': {
                'symbol': 'USDC', 'name': 'USD Coin', 'decimals': 6,
                'coingecko_id': 'usd-coin', 'is_popular': True
            },
            '0x6b175474e89094c44da98b954eedeac495271d0f': {
                'symbol': 'DAI', 'name': 'Dai Stablecoin', 'decimals': 18,
                'coingecko_id': 'dai', 'is_popular': True
            },
            '0x853d955acef822db058eb8505911ed77f175b99e': {
                'symbol': 'FRAX', 'name': 'Frax', 'decimals': 18,
                'coingecko_id': 'frax', 'is_popular': True
            },

            # ETH derivatives
            '0xae7ab96520de3a18e5e111b5eaab095312d7fe84': {
                'symbol': 'stETH', 'name': 'Liquid staked Ether 2.0', 'decimals': 18,
                'coingecko_id': 'staked-ether', 'is_popular': True
            },
            '0xbe9895146f7af43049ca1c1ae358b0541ea49704': {
                'symbol': 'cbETH', 'name': 'Coinbase Wrapped Staked ETH', 'decimals': 18,
                'coingecko_id': 'coinbase-wrapped-staked-eth', 'is_popular': True
            },
            '0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0': {
                'symbol': 'wstETH', 'name': 'Wrapped liquid staked Ether 2.0', 'decimals': 18,
                'coingecko_id': 'wrapped-steth', 'is_popular': True
            },

            # Major tokens
            '0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2': {
                'symbol': 'WETH', 'name': 'Wrapped Ether', 'decimals': 18,
                'coingecko_id': 'weth', 'is_popular': True
            },
            '0x2260fac5e5542a773aa44fbcfedf7c193bc2c599': {
                'symbol': 'WBTC', 'name': 'Wrapped BTC', 'decimals': 8,
                'coingecko_id': 'wrapped-bitcoin', 'is_popular': True
            },
            '0x514910771af9ca656af840dff83e8264ecf986ca': {
                'symbol': 'LINK', 'name': 'ChainLink Token', 'decimals': 18,
                'coingecko_id': 'chainlink', 'is_popular': True
            },
            '0x1f9840a85d5af5bf1d1762f925bdaddc4201f984': {
                'symbol': 'UNI', 'name': 'Uniswap', 'decimals': 18,
                'coingecko_id': 'uniswap', 'is_popular': True
            },
            '0x7d1afa7b718fb893db30a3abc0cfc608aacfebb0': {
                'symbol': 'MATIC', 'name': 'Polygon', 'decimals': 18,
                'coingecko_id': 'polygon', 'is_popular': True
            },
            '0x95ad61b0a150d79219dcf64e1e6cc01f0b64c4ce': {
                'symbol': 'SHIB', 'name': 'SHIBA INU', 'decimals': 18,
                'coingecko_id': 'shiba-inu', 'is_popular': True
            },

            # DeFi tokens
            '0x6810e776880c02933d47db1b9fc05908e5386b96': {
                'symbol': 'GNO', 'name': 'Gnosis Token', 'decimals': 18,
                'coingecko_id': 'gnosis', 'is_popular': True
            },
            '0xc18360217d8f7ab5e7c516566761ea12ce7f9d72': {
                'symbol': 'ENS', 'name': 'Ethereum Name Service', 'decimals': 18,
                'coingecko_id': 'ethereum-name-service', 'is_popular': True
            },
            '0xa0b73e1ff0b80914ab6fe0444e65848c4c34450b': {
                'symbol': 'CRO', 'name': 'Cronos', 'decimals': 8,
                'coingecko_id': 'crypto-com-chain', 'is_popular': True
            },

            # Meme coins
            '0x4d224452801aced8b2f0aebe155379bb5d594381': {
                'symbol': 'APE', 'name': 'ApeCoin', 'decimals': 18,
                'coingecko_id': 'apecoin', 'is_popular': True
            },
            '0xfca59cd816ab1ead66534d82bc21e7515ce441cf': {
                'symbol': 'RARI', 'name': 'Rarible', 'decimals': 18,
                'coingecko_id': 'rarible', 'is_popular': True
            },

            # Исправленные адреса для USDC
            '0xa0b86a33e6441d4845e7d7e61e6b5a50c6d57b99': {
                'symbol': 'USDC', 'name': 'USD Coin', 'decimals': 6,
                'coingecko_id': 'usd-coin', 'is_popular': True
            },

            # Добавляем еще популярные токены
            '0xc011a73ee8576fb46f5e1c5751ca3b9fe0af2a6f': {
                'symbol': 'SNX', 'name': 'Synthetix', 'decimals': 18,
                'coingecko_id': 'havven', 'is_popular': True
            },
            '0x0000000000085d4780b73119b644ae5ecd22b376': {
                'symbol': 'TUSD', 'name': 'TrueUSD', 'decimals': 18,
                'coingecko_id': 'true-usd', 'is_popular': True
            },
            '0x4fabb145d64652a948d72533023f6e7a623c7c53': {
                'symbol': 'BUSD', 'name': 'Binance USD', 'decimals': 18,
                'coingecko_id': 'binance-usd', 'is_popular': True
            },
            '0x8e870d67f660d95d5be530380d0ec0bd388289e1': {
                'symbol': 'PAXG', 'name': 'PAX Gold', 'decimals': 18,
                'coingecko_id': 'pax-gold', 'is_popular': True
            },
            '0x056fd409e1d7a124bd7017459dfea2f387b6d5cd': {
                'symbol': 'GUSD', 'name': 'Gemini Dollar', 'decimals': 2,
                'coingecko_id': 'gemini-dollar', 'is_popular': True
            }
        }

    async def fetch_coingecko_token_list(self, limit: int = 1000) -> List[Dict]:
        """Получает список токенов из CoinGecko"""
        logger.info(f"Загружаем {limit} токенов из CoinGecko...")

        url = "https://api.coingecko.com/api/v3/coins/list"
        params = {
            'include_platform': 'true',
            'status': 'active'
        }

        headers = {}
        if self.coingecko_api_key:
            headers['x-cg-demo-api-key'] = self.coingecko_api_key

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, headers=headers, timeout=30) as response:
                    if response.status == 200:
                        data = await response.json()

                        # Фильтруем только Ethereum токены
                        ethereum_tokens = []
                        for token in data[:limit * 3]:  # Берем больше для фильтрации
                            if 'platforms' in token and 'ethereum' in token['platforms']:
                                eth_address = token['platforms']['ethereum']
                                if eth_address and eth_address != '':
                                    ethereum_tokens.append({
                                        'address': eth_address.lower(),
                                        'symbol': token['symbol'].upper(),
                                        'name': token['name'],
                                        'coingecko_id': token['id']
                                    })

                                    if len(ethereum_tokens) >= limit:
                                        break

                        logger.info(f"Получено {len(ethereum_tokens)} Ethereum токенов из CoinGecko")
                        return ethereum_tokens
                    else:
                        logger.error(f"CoinGecko API error: {response.status}")
                        return []

        except Exception as e:
            logger.error(f"Ошибка CoinGecko: {e}")
            return []

    async def fetch_token_details_batch(self, token_ids: List[str]) -> Dict[str, Dict]:
        """Получает детальную информацию о токенах батчами с защитой от 429"""
        logger.info(f"Загружаем детали для {len(token_ids)} токенов...")

        results = {}
        batch_size = 100  # CoinGecko лимит
        calls = 0
        limit_per_min = 50  # лимит free API

        async with aiohttp.ClientSession() as session:
            for i in range(0, len(token_ids), batch_size):
                batch = token_ids[i:i + batch_size]
                batch_str = ','.join(batch)

                url = "https://api.coingecko.com/api/v3/simple/price"
                params = {
                    'ids': batch_str,
                    'vs_currencies': 'usd',
                    'include_market_cap': 'true',
                    'include_24hr_vol': 'true',
                    'include_24hr_change': 'true'
                }

                headers = {}
                if self.coingecko_api_key:
                    headers['x-cg-demo-api-key'] = self.coingecko_api_key

                try:
                    async with session.get(url, params=params, headers=headers, timeout=30) as response:
                        if response.status == 200:
                            batch_data = await response.json()
                            results.update(batch_data)
                            logger.info(f"✅ Батч {i//batch_size + 1}/{(len(token_ids) + batch_size - 1)//batch_size} загружен")
                        elif response.status == 429:
                            logger.warning("⚠️ Превышен лимит (429). Ждём 60 секунд и пробуем снова...")
                            await asyncio.sleep(60)
                            continue
                        else:
                            logger.warning(f"Ошибка батча {i//batch_size + 1}: {response.status}")

                except Exception as e:
                    logger.error(f"Ошибка батча {i//batch_size + 1}: {e}")

                # увеличиваем счётчик
                calls += 1
                # если достигли лимита, ждём минуту
                if calls % limit_per_min == 0:
                    logger.info("⏳ Достигнут лимит запросов за минуту. Ждём 60 секунд...")
                    await asyncio.sleep(60)
                else:
                    await asyncio.sleep(3)  # базовая пауза

        return results


    async def fetch_moralis_token_metadata(self, addresses: List[str]) -> Dict[str, Dict]:
        """Получает метаданные токенов через Moralis"""
        if not self.moralis_api_key:
            logger.warning("Moralis API key не найден")
            return {}

        logger.info(f"Загружаем метаданные через Moralis для {len(addresses)} токенов...")

        results = {}

        for address in addresses:
            url = f"https://deep-index.moralis.io/api/v2/erc20/metadata"
            params = {'chain': 'eth', 'addresses': address}
            headers = {'X-API-Key': self.moralis_api_key}

            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, params=params, headers=headers, timeout=10) as response:
                        if response.status == 200:
                            data = await response.json()
                            if data and len(data) > 0:
                                token_data = data[0]
                                results[address.lower()] = {
                                    'symbol': token_data.get('symbol', ''),
                                    'name': token_data.get('name', ''),
                                    'decimals': token_data.get('decimals', 18),
                                    'logo': token_data.get('logo', ''),
                                    'verified_contract': token_data.get('verified_contract', False)
                                }

                await asyncio.sleep(0.1)  # Морис лимитирует

            except Exception as e:
                logger.debug(f"Moralis error для {address}: {e}")
                continue

        logger.info(f"Получено {len(results)} метаданных через Moralis")
        return results

    def save_popular_tokens_to_db(self):
        """Сохраняет популярные токены в БД"""
        logger.info("Сохраняем популярные токены в БД...")

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        saved_count = 0
        for address, token_data in self.popular_tokens.items():
            try:
                cursor.execute('''
                    INSERT OR REPLACE INTO tokens 
                    (address, symbol, name, decimals, coingecko_id, is_popular, is_verified, source)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    address.lower(),
                    token_data['symbol'],
                    token_data['name'],
                    token_data['decimals'],
                    token_data.get('coingecko_id'),
                    True,
                    True,
                    'hardcoded'
                ))
                saved_count += 1
            except Exception as e:
                logger.error(f"Ошибка сохранения {address}: {e}")

        conn.commit()
        conn.close()
        logger.info(f"Сохранено {saved_count} популярных токенов")

    async def fetch_and_save_tokens(self, limit: int = 1000):
        """Загрузка и обновление токенов: новые добавляем, старые обновляем"""
        logger.info(f"Начинаем загрузку {limit} токенов...")

        # 1. Сохраняем популярные токены
        self.save_popular_tokens_to_db()

        # 2. Получаем список токенов из CoinGecko
        coingecko_tokens = await self.fetch_coingecko_token_list(limit)
        if not coingecko_tokens:
            logger.error("Не удалось получить токены из CoinGecko")
            return

        # 3. Получаем детальные данные о ценах
        token_ids = [t['coingecko_id'] for t in coingecko_tokens if t.get('coingecko_id')]
        price_data = await self.fetch_token_details_batch(token_ids)

        # 4. Получаем метаданные через Moralis (только для части токенов)
        addresses_for_moralis = [t['address'] for t in coingecko_tokens[:200]]
        moralis_data = await self.fetch_moralis_token_metadata(addresses_for_moralis)

        # 5. Сохраняем всё в БД
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        added, updated = 0, 0

        for token in coingecko_tokens:
            try:
                address = token['address'].lower()
                coingecko_id = token.get('coingecko_id')

                # Цены
                price_info = price_data.get(coingecko_id, {}) if coingecko_id else {}
                current_price = price_info.get('usd', 0)
                market_cap = price_info.get('usd_market_cap', 0)
                volume_24h = price_info.get('usd_24h_vol', 0)
                price_change_24h = price_info.get('usd_24h_change', 0)

                # Метаданные
                moralis_info = moralis_data.get(address, {})
                decimals = moralis_info.get('decimals', 18)

                # Проверяем, есть ли токен
                cursor.execute("SELECT 1 FROM tokens WHERE address = ?", (address,))
                exists = cursor.fetchone()

                if exists:
                    # обновляем только динамические данные
                    cursor.execute('''
                        UPDATE tokens
                        SET current_price_usd = ?, 
                            market_cap = ?, 
                            volume_24h = ?, 
                            price_change_24h = ?, 
                            last_updated = CURRENT_TIMESTAMP
                        WHERE address = ?
                    ''', (current_price, market_cap, volume_24h, price_change_24h, address))
                    updated += 1
                else:
                    # добавляем новый токен
                    cursor.execute('''
                        INSERT INTO tokens 
                        (address, symbol, name, decimals, coingecko_id, current_price_usd, 
                         market_cap, volume_24h, price_change_24h, logo_url, is_verified, 
                         is_popular, source, last_updated)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ''', (
                        address,
                        token['symbol'],
                        token['name'],
                        decimals,
                        coingecko_id,
                        current_price,
                        market_cap,
                        volume_24h,
                        price_change_24h,
                        moralis_info.get('logo'),
                        moralis_info.get('verified_contract', False),
                        address in self.popular_tokens,
                        'coingecko'
                    ))
                    added += 1

            except Exception as e:
                logger.error(f"Ошибка сохранения токена {token.get('address', 'unknown')}: {e}")

        conn.commit()
        conn.close()

        logger.info(f"Загрузка завершена! Добавлено {added}, обновлено {updated}")
        self.show_database_stats()

        # 6. Автоматический экспорт в JSON
        export_path = os.path.join(DATA_DIR, "tokens_export.json")
        self.export_token_data(export_path)
        logger.info("📤 База автоматически экспортирована в tokens_export.json")


    def show_database_stats(self):
        """Показывает статистику по базе токенов"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM tokens")
        total = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM tokens WHERE is_popular = 1")
        popular = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM tokens WHERE current_price_usd > 0")
        with_price = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM tokens WHERE is_verified = 1")
        verified = cursor.fetchone()[0]

        cursor.execute("SELECT symbol, current_price_usd, market_cap FROM tokens WHERE is_popular = 1 ORDER BY market_cap DESC LIMIT 10")
        top_tokens = cursor.fetchall()

        conn.close()

        print(f"\nСТАТИСТИКА БАЗЫ ТОКЕНОВ:")
        print(f"   Всего токенов: {total:,}")
        print(f"   Популярных: {popular:,}")
        print(f"   С ценами: {with_price:,}")
        print(f"   Верифицированных: {verified:,}")

        print(f"\nТОП ПОПУЛЯРНЫХ ТОКЕНОВ:")
        for symbol, price, mcap in top_tokens:
            mcap_str = f"{mcap:,.0f}" if mcap else "N/A"
            price_str = f"{price:.2f}" if price else "N/A"
            print(f"   {symbol:8s}: ${price_str:>8s} (mcap: ${mcap_str})")

    def export_token_data(self, output_file: str = os.path.join(DATA_DIR, "tokens_export.json") ):
        """Экспортирует данные токенов в JSON"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute('''
            SELECT address, symbol, name, decimals, coingecko_id, current_price_usd,
                   is_popular, is_verified, last_updated
            FROM tokens 
            ORDER BY is_popular DESC, market_cap DESC
        ''')

        tokens = []
        for row in cursor.fetchall():
            tokens.append({
                'address': row[0],
                'symbol': row[1],
                'name': row[2],
                'decimals': row[3],
                'coingecko_id': row[4],
                'current_price_usd': row[5],
                'is_popular': bool(row[6]),
                'is_verified': bool(row[7]),
                'last_updated': row[8]
            })

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(tokens, f, ensure_ascii=False, indent=2)

        conn.close()
        logger.info(f"Экспорт завершен: {output_file} ({len(tokens)} токенов)")


class TokenDatabaseManager:
    """Менеджер для работы с базой токенов в основной программе"""

    def __init__(self, db_path: str = 'token_database.db'):
        self.db_path = db_path
        self.cache = {}  # Кэш в памяти
        self.load_popular_tokens_to_cache()

    def load_popular_tokens_to_cache(self):
        """Загружает популярные токены в кэш памяти"""
        if not os.path.exists(self.db_path):
            logger.warning(f"База токенов не найдена: {self.db_path}")
            return

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute('''
                SELECT address, symbol, name, decimals, coingecko_id, current_price_usd 
                FROM tokens 
                WHERE is_popular = 1 OR is_verified = 1
                ORDER BY is_popular DESC
            ''')

            for row in cursor.fetchall():
                self.cache[row[0].lower()] = {
                    'symbol': row[1],
                    'name': row[2],
                    'decimals': row[3],
                    'coingecko_id': row[4],
                    'price_usd': row[5]
                }

            conn.close()
            logger.info(f"Загружено {len(self.cache)} токенов в кэш")

        except Exception as e:
            logger.error(f"Ошибка загрузки кэша токенов: {e}")

    def get_token_info(self, address: str) -> Tuple[str, int, Optional[str], Optional[float]]:
        """Быстрое получение информации о токене"""
        address = address.lower()

        # Проверяем кэш
        if address in self.cache:
            data = self.cache[address]
            return data['symbol'], data['decimals'], data.get('coingecko_id'), data.get('price_usd')

        # Проверяем БД
        if os.path.exists(self.db_path):
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()

                cursor.execute('''
                    SELECT symbol, decimals, coingecko_id, current_price_usd 
                    FROM tokens 
                    WHERE address = ?
                ''', (address,))

                result = cursor.fetchone()
                conn.close()

                if result:
                    # Добавляем в кэш
                    self.cache[address] = {
                        'symbol': result[0],
                        'decimals': result[1],
                        'coingecko_id': result[2],
                        'price_usd': result[3]
                    }
                    return result[0], result[1], result[2], result[3]

            except Exception as e:
                logger.debug(f"Ошибка запроса токена {address}: {e}")

        # Fallback
        return "UNKNOWN", 18, None, None


async def main():
    """Главная функция — просто обновление базы токенов"""
    print("🚀 Обновление базы токенов (максимум доступных)")

    fetcher = TokenDataFetcher()
    try:
        # ставим большой лимит, чтобы взять все токены, которые вернёт CoinGecko
        await fetcher.fetch_and_save_tokens(limit=1000000)
    except KeyboardInterrupt:
        print("\n⏹ Прервано пользователем")
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
        print(f"Критическая ошибка: {e}")

    print("✅ Обновление завершено")



if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nПрограмма завершена")
    except Exception as e:
        print(f"Критическая ошибка: {e}")


# Дополнительные утилиты для интеграции с основным коллектором
def create_integration_manager():
    """Создает интегрированный менеджер токенов для коллектора"""
    return TokenDatabaseManager()


def update_collector_with_token_db():
    """Обновляет основной коллектор для использования базы токенов"""
    integration_code = '''
    # Добавить в HighSpeedTokenCollector.__init__():
    from token_fetcher import TokenDatabaseManager
    
    self.token_db_manager = TokenDatabaseManager()
    
    # Заменить метод _get_token_info_with_retry на:
    async def _get_token_info_with_retry(self, contract_address: str) -> Tuple[str, int, bool]:
        """Получение данных токена с использованием базы токенов"""
        # Сначала проверяем базу токенов
        symbol, decimals, coingecko_id, price = self.token_db_manager.get_token_info(contract_address)
        
        if symbol != "UNKNOWN":
            # Обновляем кэш цен если есть
            if coingecko_id and price:
                self.current_prices[coingecko_id] = price
            
            return symbol, decimals, True
        
        # Fallback на старую логику если токен не найден в базе
        # ... (оставить существующий код retry логики)
    '''

    return integration_code


# Скрипт для быстрого обновления популярных токенов
def quick_update_popular_tokens():
    """Быстрое обновление только популярных токенов"""
    logger.info("Быстрое обновление популярных токенов...")

    fetcher = TokenDataFetcher()

    # Обновляем только популярные
    fetcher.save_popular_tokens_to_db()

    # Получаем актуальные цены для популярных токенов
    popular_coingecko_ids = [
        token_data.get('coingecko_id')
        for token_data in fetcher.popular_tokens.values()
        if token_data.get('coingecko_id')
    ]

    if popular_coingecko_ids:
        try:
            import asyncio
            price_data = asyncio.run(fetcher.fetch_token_details_batch(popular_coingecko_ids))

            # Обновляем цены в БД
            conn = sqlite3.connect(fetcher.db_path)
            cursor = conn.cursor()

            for coingecko_id, price_info in price_data.items():
                cursor.execute('''
                    UPDATE tokens 
                    SET current_price_usd = ?, 
                        market_cap = ?, 
                        volume_24h = ?, 
                        price_change_24h = ?,
                        last_updated = CURRENT_TIMESTAMP
                    WHERE coingecko_id = ?
                ''', (
                    price_info.get('usd', 0),
                    price_info.get('usd_market_cap', 0),
                    price_info.get('usd_24h_vol', 0),
                    price_info.get('usd_24h_change', 0),
                    coingecko_id
                ))

            conn.commit()
            conn.close()

            logger.info(f"Обновлены цены для {len(price_data)} популярных токенов")

        except Exception as e:
            logger.error(f"Ошибка обновления цен: {e}")

    fetcher.show_database_stats()


# Утилита для поиска токенов в базе
def search_tokens_in_db(search_term: str, db_path: str = 'token_database.db'):
    """Поиск токенов по символу или названию"""
    if not os.path.exists(db_path):
        print("База данных токенов не найдена")
        return

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute('''
        SELECT address, symbol, name, decimals, current_price_usd, is_popular
        FROM tokens 
        WHERE symbol LIKE ? OR name LIKE ?
        ORDER BY is_popular DESC, current_price_usd DESC
        LIMIT 20
    ''', (f'%{search_term.upper()}%', f'%{search_term}%'))

    results = cursor.fetchall()
    conn.close()

    if results:
        print(f"\nНайдено токенов: {len(results)}")
        print("-" * 80)
        for address, symbol, name, decimals, price, is_popular in results:
            popular_mark = "⭐" if is_popular else "  "
            price_str = f"${price:.4f}" if price else "N/A"
            print(f"{popular_mark} {symbol:8s} | {name[:30]:30s} | {price_str:>10s} | {decimals:2d} dec")
            print(f"     {address}")
    else:
        print(f"Токены с '{search_term}' не найдены")


if __name__ == "__main__":
    try:
        import sys

        # Проверяем аргументы командной строки
        if len(sys.argv) > 1:
            if sys.argv[1] == "quick_update":
                quick_update_popular_tokens()
            elif sys.argv[1] == "search" and len(sys.argv) > 2:
                search_tokens_in_db(sys.argv[2])
            elif sys.argv[1] == "stats":
                fetcher = TokenDataFetcher()
                fetcher.show_database_stats()
            else:
                print("Доступные команды:")
                print("python token_fetcher.py quick_update  - быстрое обновление популярных токенов")
                print("python token_fetcher.py search USDT   - поиск токена")
                print("python token_fetcher.py stats         - показать статистику")
        else:
            asyncio.run(main())

    except KeyboardInterrupt:
        print("\nПрограмма завершена")
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
        print(f"Критическая ошибка: {e}")