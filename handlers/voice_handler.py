import os
from aiogram import Router, types, F
from aiogram.types import Voice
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

@router.message(F.voice)
async def handle_voice(message: types.Message):
    """Обработчик голосовых сообщений"""
    try:
        # Очищаем старые сообщения
        await clean_messages(message.bot, message.chat.id, message.message_id)
        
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
        
        # Отправляем ответ и сохраняем его в БД
        sent_message = await message.answer("Голосовое сообщение получено и сохранено. Используйте /create_video для создания видео.")
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
            
        logger.info(f"Голосовое сообщение сохранено: {file_path}")
        
    except Exception as e:
        logger.error(f"Ошибка при обработке голосового сообщения: {e}")
        await message.answer("Произошла ошибка при обработке голосового сообщения.") 