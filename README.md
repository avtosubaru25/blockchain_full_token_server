# 🛸 Blockchain Full Token Server (V2)

![Blockchain](https://img.shields.io/badge/Blockchain-Ethereum-blueviolet?style=for-the-badge&logo=ethereum)
![Python](https://img.shields.io/badge/Python-3.11+-blue?style=for-the-badge&logo=python)
![Real-Time](https://img.shields.io/badge/Performance-High%20Speed-red?style=for-the-badge)
![Telegram](https://img.shields.io/badge/Join-Telegram-blue?style=for-the-badge&logo=telegram)

> **👑 Элитное инженерное решение для мониторинга Ethereum в реальном времени.**  
> Создано для тех, кому нужны данные со скоростью блокчейна.

---

## 📢 Наш канал в Telegram
Следите за обновлениями и новыми версиями здесь:  
👉 **[@alligatorCCCP](https://t.me/alligatorCCCP)**

---

## ☕ Поддержать проект
Если этот софт сэкономил ваше время или заработал вам денег, буду благодарен за "чашечку кофе":  

**TON Wallet:**  
`UQA7lZoftylpJmdMt_FQp9g6Go-DV1Fsn64nyxy8yojHLMDn`  

<img src="qr_code.png" width="200" alt="TON Wallet QR Code">

---

## 💎 Что это такое?
Это не просто скрипт. Это **высокопроизводительный серверный комплекс**, оптимизированный для перехвата, декодирования и анализа транзакций в сети Ethereum. Система способна обрабатывать до **15,000 событий в секунду**, обеспечивая вам преимущество в долях секунд.

### 🚀 Основные киллер-фичи:
- **⚡ Ultra-Fast Event Streaming:** Прямое подключение к нодам через WebSocket (Infura/Alchemy).
- **🧠 Интеллектуальный парсинг:** Автоматическое распознавание ERC-20 токенов и их метаданных.
- **💰 Real-Time Pricing:** Интеграция с CoinGecko API для мгновенной оценки стоимости транзакций в USD.
- **📊 SQL Analytics Ready:** Оптимизированная база данных SQLite с индексами для молниеносных выборок.
- **🛡️ Fault Tolerance:** Система автоматической реконнекции и восстановления после сбоев.

---

## 🛠 Технологический стек (The Engine)
| Компонент | Технология | Предназначение |
| :--- | :--- | :--- |
| **Core** | `Python 3.11+` | Основная логика и асинхронность |
| **Network** | `Web3.py`, `Websockets` | Интеграция с блокчейном |
| **Storage** | `SQLite3` | Локальное хранилище данных |
| **API** | `FastAPI`, `Uvicorn` | Веб-интерфейс доступа к данным |
| **Data** | `Pydantic`, `Requests` | Валидация и внешние источники |

---

## 🏁 Быстрый старт (Ignition)

### 1. Подготовка окружения
```bash
# Клонируйте проект и установите зависимости
pip install -r requirements.txt
```

### 2. Конфигурация (Fueling)
Создайте файл `.env` (он в игноре, так что ваши ключи в безопасности):
```env
INFURA_API_KEY=ваш_ключ
COINGECKO_API_KEY=опционально
FILTER_MODE=TOKENS_ONLY  # Либо ALL_EVENTS для хардкора
```

### 3. Запуск (Lift-off)
```bash
python api_server.py
```

---

## 🎯 Режимы работы
- **`TOKENS_ONLY`**: Сбор только ERC-20 переводов. Минимальная нагрузка, максимум смысла.
- **`ALL_EVENTS`**: Полный дамп всех событий блока. Требует SSD и железные нервы.

---

## 📂 Архитектура проекта
```bash
├── 📡 api_server.py        # Входная точка и API
├── ⚙️ collector.py         # Ядро сбора данных
├── 🗃️ data/                # Ваши базы данных
├── 📜 README.md            # То, что вы сейчас читаете
└── 🧪 logs/                # Подробная история работы
```

---

## 👨‍💻 Разработчик
**🔥 Blockchain Architect & Performance Wizard 🔥**  
Канал: [@alligatorCCCP](https://t.me/alligatorCCCP)  

> *"Каждая миллисекунда важна. Каждый байт памяти на счету. Код должен работать как швейцарские часы."*

---
## 🆘 Troubleshooting & Support
Если система не заводится:
1. Проверьте валидность `INFURA_API_KEY`.
2. Убедитесь, что порт `8000` (или ваш кастомный) свободен.
3. Загляните в `logs/collector.log` — там все ответы.
4. Пишите в канал: [@alligatorCCCP](https://t.me/alligatorCCCP)

---
*Сделано с ❤️ для блокчейн-комьюнити.*