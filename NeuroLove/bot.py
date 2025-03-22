import asyncio
import logging
from aiogram import Bot, Dispatcher
import os
import sys

# Конфигурация бота
TOKEN = "7773870745:AAH4ONPEtYAAaegOZFbBZEYEZci977S8aIY"
ADMIN_ID = 893874287  # Замените на ваш ID
STATS_GROUP_ID = -1002471260290  # Замените на ID вашей группы
STATS_TOPIC_ID = 270  # Замените на ID вашего топика

# Инициализация бота и диспетчера
bot = Bot(token=TOKEN)
dp = Dispatcher()

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Логируем режим работы при запуске
logger.info(f"Bot starting") 