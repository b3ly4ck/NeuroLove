import os
import asyncio
from aiogram import Router, types, F
from aiogram.types import Voice
from aiogram.fsm.context import FSMContext
import logging
from db.users_db import SessionLocal, Message as DBMessage
from utils.message_cleaner import clean_messages
from moviepy.audio.io.AudioFileClip import AudioFileClip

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
        
        # Проверяем длительность аудио
        audio_clip = AudioFileClip(file_path)
        duration = audio_clip.duration
        audio_clip.close()
        
        # Если длительность превышает 59 секунд, просим пользователя записать более короткое сообщение
        if duration > 59:
            logger.info(f"Голосовое сообщение слишком длинное: {duration} секунд для пользователя {message.from_user.id}")
            
            # Удаляем скачанный файл
            try:
                os.remove(file_path)
                logger.info(f"Удален слишком длинный аудиофайл: {file_path}")
            except Exception as e:
                logger.error(f"Ошибка при удалении аудиофайла: {e}")
            
            # Удаляем сообщение пользователя
            try:
                await message.delete()
                logger.info(f"Удалено голосовое сообщение пользователя: {message.message_id}")
            except Exception as e:
                logger.error(f"Ошибка при удалении голосового сообщения пользователя: {e}")
            
            # Отправляем сообщение пользователю
            error_message = await message.answer(
                "Ваше голосовое сообщение слишком длинное. Пожалуйста, запишите сообщение длительностью не более 59 секунд."
            )
            
            # Сохраняем сообщение об ошибке в БД
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=error_message.message_id
                )
                session.add(bot_message)
                session.commit()
            
            # Ждем 2 секунды и удаляем сообщение об ошибке
            await asyncio.sleep(2)
            try:
                await error_message.delete()
                # Удаляем запись из БД
                with SessionLocal() as session:
                    session.query(DBMessage).filter(
                        DBMessage.user_id == message.chat.id,
                        DBMessage.message_id == error_message.message_id
                    ).delete()
                    session.commit()
                logger.info(f"Удалено сообщение об ошибке: {error_message.message_id}")
            except Exception as e:
                logger.error(f"Ошибка при удалении сообщения об ошибке: {e}")
            
            return False
        
        # Сохраняем сообщение пользователя в БД
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=message.chat.id,
                message_id=message.message_id
            )
            session.add(new_message)
            session.commit()
        
        # Удаляем голосовое сообщение пользователя из чата после успешной обработки
        try:
            await message.delete()
            logger.info(f"Удалено голосовое сообщение пользователя после обработки: {message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении голосового сообщения пользователя: {e}")
        
        # Удаляем предыдущее сообщение бота с инструкцией
        try:
            # Получаем последнее сообщение бота из базы данных
            with SessionLocal() as session:
                # Находим последнее сообщение бота перед голосовым сообщением пользователя
                last_bot_message = session.query(DBMessage).filter(
                    DBMessage.user_id == message.chat.id,
                    DBMessage.message_id < message.message_id  # Сообщения до текущего
                ).order_by(DBMessage.message_id.desc()).first()
                
                if last_bot_message:
                    # Удаляем сообщение из чата
                    await message.bot.delete_message(
                        chat_id=message.chat.id,
                        message_id=last_bot_message.message_id
                    )
                    
                    # Удаляем запись из БД
                    session.delete(last_bot_message)
                    session.commit()
                    
                    logger.info(f"Удалено предыдущее сообщение бота с инструкцией: {last_bot_message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении предыдущего сообщения бота: {e}")
        
        logger.info(f"Голосовое сообщение сохранено: {file_path}, длительность: {duration} секунд")
        return True
        
    except Exception as e:
        logger.error(f"Ошибка при обработке голосового сообщения: {e}")
        await message.answer("Произошла ошибка при обработке голосового сообщения.")
        return False 