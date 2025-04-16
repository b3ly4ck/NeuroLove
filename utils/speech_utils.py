import os
import logging
import asyncio
import tempfile
import json
from aiogram import types
from aiogram.fsm.context import FSMContext
from utils.audio_transcription import transcribe_audio, transcribe_video
from utils.embeddings import get_embedding_manager
from db.users_db import SessionLocal, UserTranscription
from asyncio import Semaphore

# Настройка логирования
logger = logging.getLogger(__name__)

# Константы для временных директорий
TEMP_DIR = os.path.join(tempfile.gettempdir(), 'neuro_love_media')

# Создаем директорию если её нет
os.makedirs(TEMP_DIR, exist_ok=True)

# Глобальный семафор для контроля количества одновременных транскрибаций
TRANSCRIPTION_SEMAPHORE = Semaphore(4)  # Ограничение в 4 потока (по числу ядер процессора)

async def transcribe_voice_message(message: types.Message, state: FSMContext = None):
    """
    Транскрибирует голосовое сообщение и сохраняет результат в состоянии и базе данных.
    
    Args:
        message (types.Message): Сообщение с голосовым сообщением.
        state (FSMContext, optional): Состояние пользователя. По умолчанию None.
        
    Returns:
        str или (str, bool): Результат транскрибации или (текст, флаг_короткого_сообщения) в случае успеха,
        None в случае ошибки.
    """
    # Используем семафор для ограничения количества одновременных транскрибаций
    async with TRANSCRIPTION_SEMAPHORE:
        logger.info(f"Начата транскрибация голосового сообщения для пользователя {message.from_user.id}")
        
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
            
            # Получаем файл
            file = await message.bot.get_file(file_id)
            file_path = file.file_path
            
            # Генерируем имя временного файла
            temp_voice_path = os.path.join(TEMP_DIR, f"{message.from_user.id}_voice.ogg")
            
            # Скачиваем файл
            await message.bot.download_file(file_path, temp_voice_path)
            
            # Транскрибируем голосовое сообщение
            transcription = await transcribe_audio(temp_voice_path)
            
            logger.info(f"Транскрибация завершена: {transcription}")
            
            if transcription:
                # Проверяем количество слов в транскрипции
                word_count = len(transcription.split())
                logger.info(f"Количество слов в транскрипции: {word_count}")
                
                if word_count < 10:
                    # Отправляем сообщение пользователю
                    await message.answer("You didn't say much... Tell us more!")
                    # Возвращаем транскрипцию с флагом короткого сообщения
                    return transcription, True
                
                # Сохраняем результат транскрибации в состоянии
                if state:
                    await state.update_data(voice_transcription=transcription)
                
                # Сохраняем результат транскрибации в базе данных
                save_user_transcription(user_id, 'voice', transcription)
                logger.info(f"Транскрипция сохранена в БД для пользователя {user_id}")
                
                # Возвращаем транскрипцию с флагом достаточного сообщения
                return transcription, False
            
            return None
            
        except Exception as e:
            logger.error(f"Ошибка при транскрибации голосового сообщения: {e}")
            import traceback
            traceback.print_exc()
            return None

async def transcribe_video_note(message: types.Message, state: FSMContext = None):
    """
    Транскрибирует видеосообщение и сохраняет результат в состоянии и базе данных.
    
    Args:
        message (types.Message): Сообщение с видеосообщением.
        state (FSMContext, optional): Состояние пользователя. По умолчанию None.
        
    Returns:
        str или (str, bool): Результат транскрибации или (текст, флаг_короткого_сообщения) в случае успеха,
        None в случае ошибки.
    """
    # Используем семафор для ограничения количества одновременных транскрибаций
    async with TRANSCRIPTION_SEMAPHORE:
        logger.info(f"Начата транскрибация видеосообщения для пользователя {message.from_user.id}")
        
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
            
            # Получаем файл
            file = await message.bot.get_file(file_id)
            file_path = file.file_path
            
            # Генерируем имя временного файла для видео
            temp_video_path = os.path.join(TEMP_DIR, f"{message.from_user.id}_video_note.mp4")
            
            # Генерируем имя временного файла для аудио
            temp_audio_path = os.path.join(TEMP_DIR, f"{message.from_user.id}_video_note_audio.mp3")
            
            # Скачиваем файл
            await message.bot.download_file(file_path, temp_video_path)
            
            # Извлекаем аудио из видео с помощью ffmpeg
            import subprocess
            cmd = [
                "ffmpeg", "-i", temp_video_path, 
                "-q:a", "0", "-map", "a", 
                "-y", temp_audio_path
            ]
            
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stdout, stderr = process.communicate()
            
            if process.returncode != 0:
                logger.error(f"Ошибка при извлечении аудио из видео: {stderr.decode()}")
                return None
            
            # Транскрибируем аудио
            transcription = await transcribe_audio(temp_audio_path)
            
            logger.info(f"Транскрибация завершена: {transcription}")
            
            if transcription:
                # Проверяем количество слов в транскрипции
                word_count = len(transcription.split())
                logger.info(f"Количество слов в транскрипции: {word_count}")
                
                if word_count < 10:
                    # Отправляем сообщение пользователю
                    await message.answer("You didn't say much... Tell us more!")
                    # Возвращаем транскрипцию с флагом короткого сообщения
                    return transcription, True
                
                # Сохраняем результат транскрибации в состоянии
                if state:
                    await state.update_data(video_note_transcription=transcription)
                
                # Сохраняем результат транскрибации в базе данных
                save_user_transcription(user_id, 'video_note', transcription)
                logger.info(f"Транскрипция сохранена в БД для пользователя {user_id}")
                
                # Возвращаем транскрипцию с флагом достаточного сообщения
                return transcription, False
            
            return None
            
        except Exception as e:
            logger.error(f"Ошибка при транскрибации видеосообщения: {e}")
            import traceback
            traceback.print_exc()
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

def save_user_transcription(user_id: int, media_type: str, transcription_text: str, media_file_id: str = None):
    """
    Сохраняет транскрипцию пользователя в базу данных.
    
    Args:
        user_id (int): ID пользователя
        media_type (str): Тип медиа ('voice' или 'video_note')
        transcription_text (str): Текст транскрипции
        media_file_id (str, optional): ID файла медиа. По умолчанию None.
        
    Returns:
        bool: True если успешно сохранено, False в случае ошибки
    """
    try:
        with SessionLocal() as session:
            # Проверяем существующую транскрипцию
            existing_transcription = session.query(UserTranscription).filter(
                UserTranscription.user_id == user_id,
                UserTranscription.media_type == media_type
            ).first()
            
            if existing_transcription:
                # Обновляем существующую запись
                existing_transcription.transcription_text = transcription_text
                if media_file_id:
                    existing_transcription.media_file_id = media_file_id
                logger.info(f"Обновлена существующая транскрипция для пользователя {user_id}")
            else:
                # Создаем новую запись
                new_transcription = UserTranscription(
                    user_id=user_id,
                    transcription_text=transcription_text,
                    media_type=media_type,
                    media_file_id=media_file_id
                )
                session.add(new_transcription)
                logger.info(f"Создана новая запись транскрипции для пользователя {user_id}")
            
            session.commit()
            logger.info(f"Транскрипция сохранена в базе данных для пользователя {user_id}")
            return True
    except Exception as e:
        logger.error(f"Ошибка сохранения транскрипции в базу данных: {e}")
        import traceback
        traceback.print_exc()
        return False 
