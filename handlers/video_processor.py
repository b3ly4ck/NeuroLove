import os
from aiogram import Router, types, F
from moviepy.audio.io.AudioFileClip import AudioFileClip
from moviepy.video.VideoClip import ImageClip
from moviepy.video.compositing.CompositeVideoClip import CompositeVideoClip
import logging
from aiogram.types import FSInputFile
from db.users_db import SessionLocal, Message as DBMessage, User
from utils.message_cleaner import clean_messages
from aiogram.fsm.context import FSMContext
import asyncio
import tempfile
import shutil
from moviepy.editor import VideoFileClip, AudioFileClip, CompositeVideoClip
from utils.audio_transcription import transcribe_video, transcribe_audio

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
    """Создаёт видео из изображения и аудио"""
    try:
        logger.info(f"Начинаю создание видео: image={image_path}, voice={voice_path}, output={output_path}")
        
        # Проверяем существование файлов и их размеры
        if not os.path.exists(image_path):
            logger.error(f"Файл изображения не найден: {image_path}")
            return False
        else:
            image_size = os.path.getsize(image_path)
            logger.info(f"Файл изображения найден, размер: {image_size} байт")
            
            # Проверка что файл не пустой
            if image_size == 0:
                logger.error(f"Файл изображения пустой: {image_path}")
                return False
        
        if not os.path.exists(voice_path):
            logger.error(f"Аудиофайл не найден: {voice_path}")
            return False
        else:
            voice_size = os.path.getsize(voice_path)
            logger.info(f"Аудиофайл найден, размер: {voice_size} байт")
            
            # Проверка что файл не пустой
            if voice_size == 0:
                logger.error(f"Аудиофайл пустой: {voice_path}")
                return False
        
        # Создаем временную директорию для выходных файлов
        temp_dir = os.path.join(tempfile.gettempdir(), 'output')
        os.makedirs(temp_dir, exist_ok=True)
        logger.info(f"Создана/проверена временная директория: {temp_dir}")
        
        # Создаем временный файл для выходного видео
        temp_output = os.path.join(temp_dir, f"temp_output_{os.path.basename(output_path)}")
        logger.info(f"Временный файл видео: {temp_output}")
        
        # Открываем изображение и аудио
        try:
            logger.info(f"Загружаю аудио: {voice_path}")
            audio = AudioFileClip(voice_path)
            logger.info(f"Аудио длительностью {audio.duration} сек загружено")
            
            logger.info(f"Загружаю изображение: {image_path}")
            image = ImageClip(image_path)
            logger.info(f"Изображение размером {image.size} загружено")
            
            # Устанавливаем длительность видео равной длительности аудио
            logger.info("Устанавливаю длительность видео")
            video = image.set_duration(audio.duration)
            
            # Добавляем аудио к видео
            logger.info("Добавляю аудио к видео")
            final_video = video.set_audio(audio)
            
            # Записываем результат
            logger.info(f"Создаю видеофайл: {temp_output}")
            final_video.write_videofile(
                temp_output,
                fps=1,
                codec='libx264',
                audio_codec='aac',
                temp_audiofile='temp-audio.m4a',
                remove_temp=True,
                verbose=False,
                logger=None  # Отключаем вывод moviepy
            )
            logger.info(f"Видеофайл создан: {temp_output}, размер: {os.path.getsize(temp_output)} байт")
            
            # Копируем результат в нужную директорию
            logger.info(f"Копирую из {temp_output} в {output_path}")
            shutil.copy2(temp_output, output_path)
            
            if os.path.exists(output_path):
                output_size = os.path.getsize(output_path)
                logger.info(f"Файл скопирован в {output_path}, размер: {output_size} байт")
            else:
                logger.error(f"Ошибка: файл не скопирован в {output_path}")
                return False
            
            # Закрываем клипы
            audio.close()
            video.close()
            final_video.close()
            
            return True
        except Exception as e:
            logger.error(f"Ошибка при создании видео: {e}")
            return False
        
    except Exception as e:
        logger.error(f"Ошибка при создании видео: {e}")
        return False
    finally:
        # Удаляем временные файлы
        try:
            if 'temp_output' in locals() and os.path.exists(temp_output):
                logger.info(f"Удаляем временный файл: {temp_output}")
                os.remove(temp_output)
        except Exception as e:
            logger.error(f"Ошибка при удалении временных файлов: {e}")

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
        
        processing_message = await message.answer("Creating video...")
        
        # Создаем видео
        success = await process_video(image_path, voice_path, output_path)
        
        # Удаляем сообщение о создании видео
        try:
            await processing_message.delete()
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения о создании: {e}")
        
        if success:
            # Транскрибируем аудио из видео перед отправкой
            try:
                transcription = await transcribe_audio(voice_path)
                logger.info(f"Транскрипция голосового сообщения для видео: {transcription}")
            except Exception as e:
                logger.error(f"Ошибка при транскрипции голосового сообщения: {e}")
                transcription = "Transcription failed"
            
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
            sent_message = await message.answer("An error occurred while creating the video.")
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
        sent_message = await message.answer("An error occurred while creating the video.")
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
        if current_state in ["UserForm:media", "UserForm:photo"]:
            logger.info(f"Пользователь {message.from_user.id} в процессе регистрации, пропускаем удаление видео")
            
            # Добавляем транскрипцию, если видео присутствует
            if message.video_note:
                try:
                    logger.info(f"Начинаем транскрипцию видео-заметки от пользователя {message.from_user.id}")
                    
                    # Создаем временную директорию для хранения видео
                    with tempfile.TemporaryDirectory() as temp_dir:
                        # Скачиваем видео
                        file_id = message.video_note.file_id
                        file = await message.bot.get_file(file_id)
                        file_path = os.path.join(temp_dir, f"{file_id}.mp4")
                        
                        # Загружаем файл
                        await message.bot.download_file(file.file_path, file_path)
                        
                        # Проверяем, что файл создан
                        if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                            logger.info(f"Видеозаметка загружена: {file_path}, размер: {os.path.getsize(file_path)} байт")
                            
                            # Транскрибируем видео
                            transcription = await transcribe_video(file_path)
                            
                            # Логируем результат, но не показываем пользователю
                            logger.info(f"Транскрипция видеозаметки: {transcription}")
                            
                            # Сохраняем транскрипцию в состоянии пользователя, если доступно
                            if state:
                                await state.update_data(video_note_transcription=transcription)
                                logger.info(f"Транскрипция сохранена в состоянии пользователя {message.from_user.id}")
                        else:
                            logger.error(f"Ошибка: не удалось загрузить видеозаметку {file_id}")
                except Exception as e:
                    logger.error(f"Ошибка при транскрипции видеозаметки: {e}")
            return
        
        # Удаляем ТОЛЬКО текущее видеосообщение, а не всю переписку
        try:
            await message.delete()
            logger.info(f"Удалено видео-сообщение от пользователя {message.from_user.id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении видео-сообщения: {e}")
        
        # Отправляем сообщение пользователю, что видеосообщения обрабатываются только в контексте регистрации
        sent_message = await message.answer(
            "Video messages are only processed during registration or profile editing."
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

def register_video_handlers(dp):
    dp.include_router(router) 