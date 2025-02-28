import os
from aiogram import Router, types, F
from moviepy.audio.io.AudioFileClip import AudioFileClip
from moviepy.video.VideoClip import ImageClip
from moviepy.video.compositing.CompositeVideoClip import CompositeVideoClip
import logging
from aiogram.types import FSInputFile
from db.users_db import SessionLocal, Message as DBMessage
from utils.message_cleaner import clean_messages
from aiogram.fsm.context import FSMContext
import asyncio

logger = logging.getLogger(__name__)
router = Router()

# Директории для файлов
BASE_DIR = "data/note_processing"
PICTURES_DIR = os.path.join(BASE_DIR, "pictures")
VOICES_DIR = os.path.join(BASE_DIR, "voices")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

# Создаем директории
for dir_path in [PICTURES_DIR, VOICES_DIR, OUTPUT_DIR]:
    os.makedirs(dir_path, exist_ok=True)

async def process_video(image_path: str, voice_path: str, output_path: str):
    """Создает видео из изображения и аудио файла"""
    try:
        # Создаем клипы
        audio_clip = AudioFileClip(voice_path)
        image_clip = ImageClip(image_path)
        
        # Устанавливаем длительность изображения равной длительности аудио
        image_clip = image_clip.with_duration(audio_clip.duration)
        
        # Создаем видео
        video = CompositeVideoClip([image_clip])
        video = video.with_audio(audio_clip)

        # Сохраняем видео с нужными параметрами
        video.write_videofile(
            output_path,
            fps=30,
            codec="libx264",
            preset="medium",
            bitrate="4000k",
            audio_bitrate="100k",
            threads=2,
            logger=None
        )

        # Закрываем клипы
        audio_clip.close()
        image_clip.close()
        video.close()
        
        return True
    except Exception as e:
        logger.error(f"Ошибка при создании видео: {e}")
        return False

@router.message(F.text == "/create_video")
async def create_video(message: types.Message):
    try:
        # Очищаем старые сообщения
        await clean_messages(message.bot, message.chat.id, message.message_id)
        
        user_id = message.from_user.id
        
        # Проверяем наличие файлов пользователя
        image_path = os.path.join(PICTURES_DIR, f"{user_id}.jpg")
        voice_path = os.path.join(VOICES_DIR, f"{user_id}.ogg")
        
        if not (os.path.exists(image_path) and os.path.exists(voice_path)):
            sent_message = await message.answer(
                "Не найдены необходимые файлы. "
                "Пожалуйста, отправьте изображение и голосовое сообщение."
            )
            # Сохраняем сообщение об ошибке
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=sent_message.message_id
                )
                session.add(bot_message)
                session.commit()
            return

        # Сохраняем команду пользователя
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=message.chat.id,
                message_id=message.message_id
            )
            session.add(new_message)
            session.commit()

        # Формируем имя выходного файла
        output_filename = f"video_{user_id}.mp4"
        output_path = os.path.join(OUTPUT_DIR, output_filename)
        
        processing_message = await message.answer("Начинаю создание видео...")
        
        # Создаем видео
        success = await process_video(image_path, voice_path, output_path)
        
        # Удаляем сообщение о создании видео
        try:
            await processing_message.delete()
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения о создании: {e}")
        
        if success:
            # Отправляем как видеосообщение (кружок)
            video_message = await message.answer_video_note(
                video_note=FSInputFile(output_path),
                duration=10,
                length=640
            )
            # Сохраняем видеосообщение
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=video_message.message_id
                )
                session.add(bot_message)
                session.commit()
                
            logger.info(f"Видео успешно создано для пользователя {user_id}")
            
            # Удаляем исходные файлы и видео
            try:
                os.remove(image_path)
                os.remove(voice_path)
                os.remove(output_path)
                logger.info(f"Файлы пользователя {user_id} успешно удалены")
            except Exception as e:
                logger.error(f"Ошибка при удалении файлов пользователя {user_id}: {e}")
        else:
            sent_message = await message.answer("Произошла ошибка при создании видео.")
            # Сохраняем сообщение об ошибке
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=sent_message.message_id
                )
                session.add(bot_message)
                session.commit()
            
    except Exception as e:
        logger.error(f"Ошибка при обработке запроса на создание видео: {e}")
        sent_message = await message.answer("Произошла ошибка при создании видео.")
        # Сохраняем сообщение об ошибке
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()

# Удаляем декоратор @router.message, чтобы функция не перехватывала все видео сообщения
# @router.message(F.video_note)
async def handle_video_note(message: types.Message, state: FSMContext = None):
    try:
        # Получаем текущее состояние пользователя, если state передан
        current_state = None
        if state:
            current_state = await state.get_state()
        
        # Если пользователь находится в процессе регистрации, не удаляем видеосообщение
        if current_state in ["UserForm:media", "UserForm:voice", "UserForm:photo"]:
            logger.info(f"Пользователь {message.from_user.id} в процессе регистрации, пропускаем удаление видео")
            return
        
        # Удаляем ТОЛЬКО текущее видеосообщение, а не всю переписку
        try:
            await message.delete()
            logger.info(f"Удалено видео-сообщение от пользователя {message.from_user.id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении видео-сообщения: {e}")
        
        # Отправляем сообщение пользователю, что видеосообщения обрабатываются только в контексте регистрации
        sent_message = await message.answer(
            "Видеосообщения обрабатываются только в процессе регистрации или редактирования профиля."
        )
        
        # Сохраняем сообщение бота в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Ждем 2 секунды и удаляем информационное сообщение
        await asyncio.sleep(2)
        try:
            await sent_message.delete()
            # Удаляем запись из БД
            with SessionLocal() as session:
                session.query(DBMessage).filter(
                    DBMessage.user_id == message.chat.id,
                    DBMessage.message_id == sent_message.message_id
                ).delete()
                session.commit()
        except Exception as e:
            logger.error(f"Ошибка при удалении информационного сообщения: {e}")
            
        logger.info(f"Видеокружок обработан от пользователя {message.from_user.id}")
        
    except Exception as e:
        logger.error(f"Ошибка при обработке видеокружка: {e}") 