import os
import asyncio
from aiogram import Router, types, F
from aiogram.types import Voice
from aiogram.fsm.context import FSMContext
import logging
from db.users_db import SessionLocal, Message as DBMessage
from utils.message_cleaner import clean_messages

logger = logging.getLogger(__name__)
router = Router()

# Создаем директории для временных файлов
BASE_DIR = "data/note_processing"
PICTURES_DIR = os.path.join(BASE_DIR, "pictures")
VOICES_DIR = os.path.join(BASE_DIR, "voices")

# Создаем все необходимые директории
os.makedirs(PICTURES_DIR, exist_ok=True)
os.makedirs(VOICES_DIR, exist_ok=True)

# Удаляем декоратор @router.message, чтобы функция не перехватывала все голосовые сообщения
# @router.message(F.voice)
async def handle_voice(message: types.Message, state: FSMContext = None):
    """Обработчик голосовых сообщений"""
    try:
        # Получаем голосовое сообщение
        voice: Voice = message.voice
        
        # Формируем имя файла просто по ID пользователя
        file_name = f"{message.from_user.id}.ogg"
        file_path = os.path.join(VOICES_DIR, file_name)
        
        # Скачиваем файл
        await message.bot.download(
            voice.file_id,
            file_path
        )
        
        # Сохраняем сообщение пользователя в БД
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=message.chat.id,
                message_id=message.message_id
            )
            session.add(new_message)
            session.commit()
        
        logger.info(f"Голосовое сообщение сохранено: {file_path}")
        
    except Exception as e:
        logger.error(f"Ошибка при обработке голосового сообщения: {e}")
        await message.answer("Произошла ошибка при обработке голосового сообщения.") 