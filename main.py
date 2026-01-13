import asyncio
import logging
import os
import sys
from typing import Set, List, Dict, Optional
from datetime import datetime

# Third-party libraries
from pycoingecko import CoinGeckoAPI
from telegram import Bot
from telegram.constants import ParseMode
from telegram.error import TelegramError

# ==============================================================================
# ⚙️ НАСТРОЙКИ (CONFIGURATION)
# ==============================================================================

# ⚠️ SECURITY WARNING:
# В production-среде эти значения должны загружаться из переменных окружения (os.environ).
# Хранить токены в коде небезопасно.
# Пример: TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "YOUR_CHAT_ID_HERE")

# Параметры фильтрации (USD)
MIN_MARKET_CAP = 5_000_000      # $5M
MAX_MARKET_CAP = 50_000_000     # $50M
MIN_VOLUME_24H = 50_000         # $50K

# Целевая категория
# Мы будем искать категорию, содержащую эти ключевые слова
CATEGORY_KEYWORDS = ["DePIN", "Decentralized Physical Infrastructure Networks"]

# Интервал проверки (в секундах)
CHECK_INTERVAL = 4 * 60 * 60  # 4 часа

# ==============================================================================
# 📝 ЛОГИРОВАНИЕ (LOGGING)
# ==============================================================================

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("QuantumScanner")

# ==============================================================================
# 🧠 КЛАСС СКАНЕРА (SCANNER LOGIC)
# ==============================================================================

class QuantumScanner:
    def __init__(self):
        self.cg = CoinGeckoAPI()
        # Кэш для предотвращения повторной отправки (храним ID проектов)
        # В реальном production лучше использовать Redis или SQLite
        self.sent_projects: Set[str] = set()
        self.category_id: Optional[str] = None

    def _get_category_id_sync(self) -> Optional[str]:
        """
        Синхронный метод для поиска ID категории DePIN.
        """
        try:
            categories = self.cg.get_coins_categories_list()
            for cat in categories:
                name = cat.get('name', '')
                cat_id = cat.get('category_id', '')
                
                # Проверяем совпадение по ключевым словам
                for keyword in CATEGORY_KEYWORDS:
                    if keyword.lower() in name.lower():
                        logger.info(f"✅ Найдена категория: {name} (ID: {cat_id})")
                        return cat_id
            
            logger.warning("⚠️ Категория DePIN не найдена в списке CoinGecko.")
            return None
        except Exception as e:
            logger.error(f"Ошибка при поиске категории: {e}")
            return None

    def _get_candidates_sync(self, category_id: str) -> List[Dict]:
        """
        Синхронный метод для получения и фильтрации монет.
        """
        candidates = []
        try:
            # Получаем рыночные данные по категории
            # vs_currency='usd', category=category_id, order='market_cap_desc'
            # Запрашиваем первую страницу (250 монет), обычно этого достаточно для DePIN
            coins = self.cg.get_coins_markets(
                vs_currency='usd',
                category=category_id,
                order='market_cap_desc',
                per_page=250,
                page=1,
                sparkline=False
            )

            for coin in coins:
                coin_id = coin.get('id')
                symbol = coin.get('symbol', '').upper()
                name = coin.get('name')
                market_cap = coin.get('market_cap')
                volume_24h = coin.get('total_volume')
                current_price = coin.get('current_price')

                # Проверка на None (иногда данные могут отсутствовать)
                if market_cap is None or volume_24h is None:
                    continue

                # Фильтрация
                if (MIN_MARKET_CAP <= market_cap <= MAX_MARKET_CAP) and \
                   (volume_24h >= MIN_VOLUME_24H):
                    
                    # Проверка на дубликаты (спам-фильтр)
                    if coin_id not in self.sent_projects:
                        candidates.append(coin)
                        self.sent_projects.add(coin_id)
                    else:
                        logger.debug(f"Проект {name} ({symbol}) уже был отправлен. Пропуск.")
            
            return candidates

        except Exception as e:
            logger.error(f"Ошибка при получении данных рынка: {e}")
            return []

    async def find_category_id(self):
        """Асинхронная обертка для поиска категории"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._get_category_id_sync)

    async def scan_market(self):
        """Асинхронная обертка для сканирования"""
        if not self.category_id:
            logger.info("🔍 Ищем ID категории DePIN...")
            self.category_id = await self.find_category_id()
            if not self.category_id:
                logger.error("❌ Не удалось определить категорию для сканирования. Пропуск цикла.")
                return []
        
        logger.info(f"🚀 Сканирование категории '{self.category_id}'...")
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._get_candidates_sync, self.category_id)

# ==============================================================================
# 📨 ОТПРАВКА УВЕДОМЛЕНИЙ (NOTIFICATIONS)
# ==============================================================================

async def send_telegram_alert(bot: Bot, project: Dict):
    """
    Отправляет отформатированное сообщение в Telegram.
    """
    try:
        name = project.get('name')
        symbol = project.get('symbol', '').upper()
        coin_id = project.get('id')
        market_cap = project.get('market_cap', 0)
        price = project.get('current_price', 0)
        volume = project.get('total_volume', 0)
        
        # Форматирование чисел
        fmt_mcap = f"${market_cap:,.0f}"
        fmt_price = f"${price:.6f}" if price < 1 else f"${price:,.2f}"
        fmt_volume = f"${volume:,.0f}"
        
        url = f"https://www.coingecko.com/en/coins/{coin_id}"

        message = (
            f"💎 **AI Scanner Alert: Найден кандидат!**\n\n"
            f"**Проект:** {name} ({symbol})\n"
            f"**ID:** `{coin_id}`\n\n"
            f"**Основные метрики:**\n"
            f"  - **Капитализация:** {fmt_mcap}\n"
            f"  - **Цена:** {fmt_price}\n"
            f"  - **Объем (24ч):** {fmt_volume}\n\n"
            f"🔗 **Ссылки:**\n"
            f"  - CoinGecko: [Открыть]({url})\n\n"
            f"**Статус:** Кандидат прошел первичный фильтр. Требуется ручная проверка."
        )

        await bot.send_message(
            chat_id=TELEGRAM_CHAT_ID,
            text=message,
            parse_mode=ParseMode.MARKDOWN,
            disable_web_page_preview=True
        )
        logger.info(f"📤 Отправлен алерт для {name} ({symbol})")
        
        # Задержка, чтобы не спамить API Telegram
        await asyncio.sleep(1.0)

    except TelegramError as e:
        logger.error(f"Ошибка при отправке в Telegram: {e}")

# ==============================================================================
# 🔄 ГЛАВНЫЙ ЦИКЛ (MAIN LOOP)
# ==============================================================================

async def main():
    logger.info("🤖 Quantum Scanner Bot запущен")
    
    # Инициализация
    scanner = QuantumScanner()
    
    # Проверка настроек
    if TELEGRAM_BOT_TOKEN == "YOUR_BOT_TOKEN_HERE" or TELEGRAM_CHAT_ID == "YOUR_CHAT_ID_HERE":
        logger.warning("⚠️ ВНИМАНИЕ: Токен бота или ID чата не настроены!")
        logger.warning("Бот будет работать в режиме симуляции (без отправки сообщений).")
        # В реальном коде можно делать exit, но для теста оставим работу логики
    
    bot = Bot(token=TELEGRAM_BOT_TOKEN) if TELEGRAM_BOT_TOKEN != "YOUR_BOT_TOKEN_HERE" else None

    while True:
        start_time = datetime.now()
        logger.info(f"⏱ Начало цикла сканирования: {start_time}")
        
        try:
            # 1. Сканирование рынка
            candidates = await scanner.scan_market()
            
            logger.info(f"📊 Найдено новых кандидатов: {len(candidates)}")
            
            # 2. Отправка уведомлений
            if bot and candidates:
                for project in candidates:
                    await send_telegram_alert(bot, project)
            elif candidates:
                logger.info("🔕 Бот не инициализирован, алеры не отправлены (см. лог найденных выше).")
                # Для отладки выведем имена найденных
                for p in candidates:
                    logger.info(f"   -> Found: {p.get('name')} (${p.get('market_cap'):,.0f})")

        except Exception as e:
            logger.error(f"❌ Критическая ошибка в главном цикле: {e}", exc_info=True)
        
        # 3. Ожидание следующего цикла
        logger.info(f"💤 Сон {CHECK_INTERVAL / 3600:.1f} часа...")
        await asyncio.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    try:
        # Windows selector event loop fix if needed (usually for Python 3.8+)
        if sys.platform == 'win32':
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
            
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("🛑 Бот остановлен пользователем.")
    except Exception as e:
        logger.critical(f"🔥 Необработанная ошибка при запуске: {e}")
