import asyncio
import logging
from aiogram import Bot, Dispatcher
import os
import sys

# Конфигурация бота
TOKEN = "7925595181:AAETEdqrp1tHkfMmLRo6VVgtol6Ho4vGP2U"
ADMIN_ID = 1408531587  # Замените на ваш ID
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