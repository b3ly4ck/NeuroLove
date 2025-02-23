import asyncio
import logging
from aiogram import Bot, Dispatcher

# Конфигурация бота
TOKEN = "7430797950:AAHRF10w1mUdpOIajFZCjGBP_8iq7rkovE4"

# Инициализация бота и диспетчера
bot = Bot(token=TOKEN)
dp = Dispatcher()

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__) 