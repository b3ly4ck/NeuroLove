import os
import logging
import asyncio
import tempfile
from aiogram import types
from aiogram.fsm.context import FSMContext
from utils.audio_transcription import transcribe_audio, transcribe_video
from utils.embeddings import get_embedding_manager
from db.users_db import SessionLocal, UserTranscription

# Настройка логирования
logger = logging.getLogger(__name__)

# Константы для временных директорий
TEMP_DIR = os.path.join(tempfile.gettempdir(), 'neuro_love_media')

async def transcribe_voice_message(message: types.Message, state: FSMContext = None):
    """
    Транскрибирует голосовое сообщение и сохраняет транскрипцию в базе данных.
    
    Args:
        message (types.Message): Сообщение с голосовым вложением
        state (FSMContext, optional): Состояние пользователя
    
    Returns:
        str: Текст транскрибации или None в случае ошибки
    """
    try:
        # Проверяем, что сообщение содержит голосовое вложение
        if not message.voice:
            logger.error(f"No voice attachment in the message from user {message.from_user.id}")
            return None
        
        # Получаем информацию о файле
        file_id = message.voice.file_id
        duration = message.voice.duration
        user_id = message.from_user.id
        logger.info(f"Voice message with file_id {file_id}, duration {duration}s from user {user_id}")
        
        # Скачиваем голосовое сообщение
        voice_file = await message.bot.get_file(file_id)
        if voice_file:
            # Создаем временную директорию, если её нет
            os.makedirs(TEMP_DIR, exist_ok=True)
            
            # Формируем имя файла и путь для сохранения
            file_path = os.path.join(TEMP_DIR, f"{file_id}.ogg")
            
            # Скачиваем файл
            await message.bot.download_file(voice_file.file_path, file_path)
            logger.info(f"Voice file downloaded to {file_path}")
            
            # Транскрибируем файл
            transcription = await transcribe_audio(file_path)
            logger.info(f"[ТРАНСКРИБАЦИЯ ГОЛОСА] Получен текст: '{transcription}'")
            
            # Удаляем временный файл
            try:
                os.remove(file_path)
                logger.info(f"Temporary file {file_path} removed")
            except Exception as e:
                logger.warning(f"Failed to remove temporary file {file_path}: {e}")
            
            # Сохраняем транскрипцию в базе данных
            if transcription:
                try:
                    with SessionLocal() as session:
                        # Проверяем существующую транскрипцию
                        existing_transcription = session.query(UserTranscription).filter(
                            UserTranscription.user_id == user_id,
                            UserTranscription.media_type == "voice"
                        ).first()
                        
                        if existing_transcription:
                            # Обновляем существующую запись
                            existing_transcription.transcription_text = transcription
                            existing_transcription.media_file_id = file_id
                            logger.info(f"Updated existing transcription for user {user_id}")
                        else:
                            # Создаем новую запись
                            new_transcription = UserTranscription(
                                user_id=user_id,
                                transcription_text=transcription,
                                media_type="voice",
                                media_file_id=file_id
                            )
                            session.add(new_transcription)
                            logger.info(f"Created new transcription record for user {user_id}")
                        
                        session.commit()
                        logger.info(f"Transcription saved to database for user {user_id}")
                except Exception as db_error:
                    logger.error(f"Error saving transcription to database: {db_error}")
            
            # Save transcription to state if available (for backward compatibility)
            if state and transcription:
                # Получаем текущие данные из состояния
                current_data = await state.get_data()
                logger.info(f"[ДЕБАГ] Текущие данные состояния до сохранения транскрипции: {current_data}")
                
                # Сохраняем транскрипцию
                await state.update_data(voice_transcription=transcription)
                logger.info(f"Transcription saved to user state for user {user_id}")
                
                # Проверяем, что транскрипция действительно сохранилась
                updated_data = await state.get_data()
                logger.info(f"[ДЕБАГ] Данные состояния после сохранения транскрипции: {updated_data}")
                logger.info(f"[ДЕБАГ] voice_transcription в состоянии: '{updated_data.get('voice_transcription')}'")
            
            return transcription
        else:
            logger.error(f"Error: Could not download voice message {file_id}")
            return None
    except Exception as e:
        logger.error(f"Error transcribing voice message: {e}")
        return None

async def transcribe_video_note(message: types.Message, state: FSMContext = None):
    """
    Транскрибирует видеозаметку и сохраняет транскрипцию в базе данных.
    
    Args:
        message (types.Message): Сообщение с видеозаметкой
        state (FSMContext, optional): Состояние пользователя
    
    Returns:
        str: Текст транскрибации или None в случае ошибки
    """
    try:
        # Проверяем, что сообщение содержит видео
        if not message.video_note:
            logger.error(f"No video note found in the message from user {message.from_user.id}")
            return None
        
        # Получаем информацию о файле
        file_id = message.video_note.file_id
        duration = message.video_note.duration
        user_id = message.from_user.id
        logger.info(f"Video note with file_id {file_id}, duration {duration}s from user {user_id}")
        
        # Скачиваем видеозаметку
        video_file = await message.bot.get_file(file_id)
        if video_file:
            # Создаем временную директорию, если её нет
            os.makedirs(TEMP_DIR, exist_ok=True)
            
            # Формируем имя файла и путь для сохранения
            file_path = os.path.join(TEMP_DIR, f"{file_id}.mp4")
            
            # Скачиваем файл
            await message.bot.download_file(video_file.file_path, file_path)
            logger.info(f"Video file downloaded to {file_path}")
            
            # Транскрибируем аудио из видео
            transcription = await transcribe_video(file_path)
            logger.info(f"[ТРАНСКРИБАЦИЯ ВИДЕО] Получен текст: '{transcription}'")
            
            # Удаляем временный файл
            try:
                os.remove(file_path)
                logger.info(f"Temporary file {file_path} removed")
            except Exception as e:
                logger.warning(f"Failed to remove temporary file {file_path}: {e}")
            
            # Сохраняем транскрипцию в базе данных
            if transcription:
                try:
                    with SessionLocal() as session:
                        # Проверяем существующую транскрипцию
                        existing_transcription = session.query(UserTranscription).filter(
                            UserTranscription.user_id == user_id,
                            UserTranscription.media_type == "video_note"
                        ).first()
                        
                        if existing_transcription:
                            # Обновляем существующую запись
                            existing_transcription.transcription_text = transcription
                            existing_transcription.media_file_id = file_id
                            logger.info(f"Updated existing video transcription for user {user_id}")
                        else:
                            # Создаем новую запись
                            new_transcription = UserTranscription(
                                user_id=user_id,
                                transcription_text=transcription,
                                media_type="video_note",
                                media_file_id=file_id
                            )
                            session.add(new_transcription)
                            logger.info(f"Created new video transcription record for user {user_id}")
                        
                        session.commit()
                        logger.info(f"Video transcription saved to database for user {user_id}")
                except Exception as db_error:
                    logger.error(f"Error saving video transcription to database: {db_error}")
            
            # Save transcription to state if available (for backward compatibility)
            if state and transcription:
                await state.update_data(video_note_transcription=transcription)
                logger.info(f"Transcription saved to user state for user {user_id}")
            
            return transcription
        else:
            logger.error(f"Error: Could not download video note {file_id}")
            return None
    except Exception as e:
        logger.error(f"Error transcribing video note: {e}")
        return None

def get_user_transcription(user_id: int, media_type: str = None):
    """
    Получает транскрипцию пользователя из базы данных.
    
    Args:
        user_id (int): ID пользователя
        media_type (str, optional): Тип медиа (voice, video_note). Если None, возвращает любой тип.
    
    Returns:
        str: Текст транскрипции или None, если транскрипция не найдена
    """
    try:
        with SessionLocal() as session:
            query = session.query(UserTranscription).filter(UserTranscription.user_id == user_id)
            
            if media_type:
                query = query.filter(UserTranscription.media_type == media_type)
            
            # Получаем самую свежую транскрипцию
            transcription = query.order_by(UserTranscription.created_at.desc()).first()
            
            if transcription:
                logger.info(f"Found transcription in database for user {user_id}, type: {transcription.media_type}")
                return transcription.transcription_text
            else:
                logger.info(f"No transcription found in database for user {user_id}")
                return None
    except Exception as e:
        logger.error(f"Error retrieving transcription from database: {e}")
        return None

def delete_user_transcriptions(user_id: int):
    """
    Удаляет все транскрипции пользователя из базы данных.
    
    Args:
        user_id (int): ID пользователя
    
    Returns:
        bool: True если транскрипции были удалены, False в случае ошибки
    """
    try:
        with SessionLocal() as session:
            result = session.query(UserTranscription).filter(
                UserTranscription.user_id == user_id
            ).delete()
            session.commit()
            
            logger.info(f"Deleted {result} transcription(s) for user {user_id}")
            return True
    except Exception as e:
        logger.error(f"Error deleting transcriptions for user {user_id}: {e}")
        return False 