import os
import asyncio
from aiogram import Router, types, F
from aiogram.types import Voice
from aiogram.fsm.context import FSMContext
import logging
from db.users_db import SessionLocal, Message as DBMessage
from utils.message_cleaner import clean_messages
from moviepy.audio.io.AudioFileClip import AudioFileClip
import tempfile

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
    # Создаем временную директорию для голосовых сообщений
    temp_dir = os.path.join(tempfile.gettempdir(), 'voices')
    os.makedirs(temp_dir, exist_ok=True)
    
    # Создаем временный файл
    with tempfile.NamedTemporaryFile(suffix='.ogg', dir=temp_dir, delete=False) as temp_file:
        file_path = temp_file.name
        try:
            # Скачиваем файл
            await message.voice.download(destination_file=file_path)
            
            # Проверяем длительность
            audio = AudioFileClip(file_path)
            duration = audio.duration
            audio.close()
            
            if duration > 59:
                # Если длительность больше 59 секунд
                error_message = await message.answer("Voice message is too long. Please record a message shorter than 59 seconds.")
                
                # Сохраняем сообщение об ошибке в БД
                with SessionLocal() as session:
                    bot_message = DBMessage(
                        user_id=message.chat.id,
                        message_id=error_message.message_id
                    )
                    session.add(bot_message)
                    session.commit()
                
                # Удаляем временный файл
                try:
                    os.remove(file_path)
                except Exception as e:
                    logger.error(f"Error removing temp file: {e}")
                
                return False
            
            # Сохраняем сообщение пользователя в БД
            with SessionLocal() as session:
                new_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=message.message_id
                )
                session.add(new_message)
                session.commit()
            
            return True
            
        except Exception as e:
            logger.error(f"Error processing voice message: {e}")
            error_message = await message.answer("Error processing voice message. Please try again.")
            
            # Сохраняем сообщение об ошибке в БД
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=error_message.message_id
                )
                session.add(bot_message)
                session.commit()
            
            return False
        finally:
            # Всегда пытаемся удалить временный файл
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
            except Exception as e:
                logger.error(f"Error removing temp file: {e}")

def register_voice_handlers(dp):
    dp.include_router(router) 