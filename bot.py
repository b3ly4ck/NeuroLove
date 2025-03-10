import asyncio
import logging
from aiogram import Bot, Dispatcher
import os
import sys

# Конфигурация бота
TOKEN = "7925595181:AAETEdqrp1tHkfMmLRo6VVgtol6Ho4vGP2U"

# Инициализация бота и диспетчера
bot = Bot(token=TOKEN)
dp = Dispatcher()

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Логируем режим работы при запуске
logger.info(f"Bot starting") 