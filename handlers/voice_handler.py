import os
import asyncio
from aiogram import Router, types, F
from aiogram.types import Voice
from aiogram.fsm.context import FSMContext
import logging
from db.users_db import SessionLocal, Message as DBMessage
from utils.message_cleaner import clean_messages
import tempfile
from utils.audio_transcription import transcribe_audio

logger = logging.getLogger(__name__)
router = Router()

async def handle_voice(message: types.Message, state: FSMContext = None):
    """Обработчик голосовых сообщений"""
    try:
        logger.info("Начинаю обработку голосового сообщения")
        
        # Проверяем, что есть голосовое сообщение
        if not message.voice:
            logger.error("Голосовое сообщение отсутствует")
            await message.answer("No voice message detected.")
            return False
        
        # Выводим информацию о голосовом сообщении
        voice = message.voice
        logger.info(f"Получено голосовое сообщение: ID={voice.file_id}, Duration={voice.duration} сек")
        
        # Создаем временную директорию для голосовых сообщений
        temp_dir = os.path.join(tempfile.gettempdir(), 'voices')
        os.makedirs(temp_dir, exist_ok=True)
        logger.info(f"Создана/проверена временная директория: {temp_dir}")
        
        # Создаем путь к файлу для конкретного пользователя
        user_id = message.from_user.id
        file_path = os.path.join(temp_dir, f"{user_id}.ogg")
        logger.info(f"Путь для сохранения голосового сообщения: {file_path}")
        
        # Скачиваем голосовое сообщение
        try:
            file = await message.bot.get_file(voice.file_id)
            logger.info(f"Получен файл: {file.file_id}")
            await message.bot.download_file(file.file_path, file_path)
            logger.info(f"Голосовое сообщение скачано в {file_path}")
            
            # Проверяем, что файл действительно создан
            if os.path.exists(file_path):
                logger.info(f"Файл успешно создан, размер: {os.path.getsize(file_path)} байт")
            else:
                logger.error(f"Файл не создан после скачивания")
                await message.answer("Error: Could not save the voice message. Please try again.")
                return False
        except Exception as e:
            logger.error(f"Ошибка при скачивании голосового сообщения: {e}")
            await message.answer(f"Error downloading voice message: {str(e)}")
            return False
        
        # Проверяем длительность голосового сообщения
        try:
            from moviepy.audio.io.AudioFileClip import AudioFileClip
            audio = AudioFileClip(file_path)
            duration = audio.duration
            audio.close()
            logger.info(f"Длительность голосового сообщения: {duration} сек")
            
            if duration > 59:
                logger.warning(f"Голосовое сообщение слишком длинное: {duration} сек")
                await message.answer("Voice message is too long. Please record a message shorter than 59 seconds.")
                return False
        except Exception as e:
            logger.error(f"Ошибка при проверке длительности: {e}")
            # Продолжаем без проверки длительности
        
        # Транскрибируем голосовое сообщение
        try:
            logger.info(f"Начинаю транскрибацию голосового сообщения: {file_path}")
            transcription = await transcribe_audio(file_path)
            
            if transcription:
                logger.info(f"Транскрибация успешна: '{transcription}'")
                # Сохраняем транскрибацию в состояние пользователя, если оно передано
                if state:
                    await state.update_data(voice_transcription=transcription)
                    logger.info("Транскрибация сохранена в состоянии пользователя")
            else:
                logger.warning("Не удалось получить транскрибацию голосового сообщения")
        except Exception as e:
            logger.error(f"Ошибка при транскрибации голосового сообщения: {e}")
            # Продолжаем выполнение даже при ошибке транскрибации
        
        # Сохраняем сообщение пользователя в БД
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=message.chat.id,
                message_id=message.message_id
            )
            session.add(new_message)
            session.commit()
            logger.info("Сообщение сохранено в БД")
        
        logger.info("Голосовое сообщение успешно обработано")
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