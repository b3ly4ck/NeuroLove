import asyncio
import logging
from aiogram import Bot, Dispatcher

# Конфигурация бота
TOKEN = "7773870745:AAE4EozXJ3FH3lhNeZZC1KSujlQGRsv3QhA"

# Инициализация бота и диспетчера
bot = Bot(token=TOKEN)
dp = Dispatcher()

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__) 