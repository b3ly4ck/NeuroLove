import os
import asyncio
from aiogram import Router, types, F
from aiogram.types import Voice
from aiogram.fsm.context import FSMContext
import logging
from db.users_db import SessionLocal, Message as DBMessage
from utils.message_cleaner import clean_messages
import tempfile

logger = logging.getLogger(__name__)
router = Router()

async def handle_voice(message: types.Message, state: FSMContext = None):
    """Упрощенный обработчик голосовых сообщений для диагностики"""
    try:
        logger.info("Начинаю обработку голосового сообщения")
        
        # Проверяем, что есть голосовое сообщение
        if not message.voice:
            logger.error("Голосовое сообщение отсутствует")
            await message.answer("No voice message detected.")
            return False
        
        # Выводим информацию о голосовом сообщении
        logger.info(f"Получено голосовое сообщение: ID={message.voice.file_id}, Duration={message.voice.duration} сек")
        
        # Создаем временную директорию для голосовых сообщений
        temp_dir = os.path.join(tempfile.gettempdir(), 'voices')
        os.makedirs(temp_dir, exist_ok=True)
        logger.info(f"Создана временная директория: {temp_dir}")
        
        # Сохраняем сообщение пользователя в БД
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=message.chat.id,
                message_id=message.message_id
            )
            session.add(new_message)
            session.commit()
            logger.info("Сообщение сохранено в БД")
        
        # Пока пропускаем проверку длительности и обработку файла
        # Это будем добавлять постепенно после выявления проблемы
        
        return True
        
    except Exception as e:
        logger.error(f"Error processing voice message: {e}")
        error_message = await message.answer(f"Error processing voice message: {str(e)}")
        
        # Сохраняем сообщение об ошибке в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        return False

def register_voice_handlers(dp):
    dp.include_router(router) 