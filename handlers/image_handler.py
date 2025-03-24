import os
from aiogram import Router, types, F
from aiogram.types import PhotoSize
import logging
from PIL import Image
from db.users_db import SessionLocal, Message as DBMessage
from utils.message_cleaner import clean_messages
from aiogram.fsm.context import FSMContext
import tempfile
from utils.face_detection import detect_face_in_image
from utils.nudity_detection import detect_nudity_in_image
import traceback
import asyncio
logger = logging.getLogger(__name__)
router = Router()

# Создаем директории для временных файлов
BASE_DIR = "data/note_processing"
PICTURES_DIR = os.path.join(BASE_DIR, "pictures")
VOICES_DIR = os.path.join(BASE_DIR, "voices")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

# Создаем все необходимые директории
os.makedirs(PICTURES_DIR, exist_ok=True)
os.makedirs(VOICES_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

def resize_to_square(image_path: str, size: int = 640):
    """Открывает изображение, делает его квадратным и масштабирует до указанного размера"""
    try:
        # Открываем изображение
        img = Image.open(image_path)
        
        # Проверяем размеры
        logger.info(f"Оригинальный размер изображения: {img.width}x{img.height}")
        if img.width < 100 or img.height < 100:
            logger.warning(f"Изображение слишком маленькое: {img.width}x{img.height}")
            return False
            
        # Находим минимальную сторону
        min_side = min(img.width, img.height)
        
        # Вычисляем координаты для обрезки
        left = (img.width - min_side) // 2
        top = (img.height - min_side) // 2
        right = left + min_side
        bottom = top + min_side
        
        # Обрезаем изображение до квадрата
        img_cropped = img.crop((left, top, right, bottom))
        logger.info(f"Обрезанный размер изображения: {img_cropped.width}x{img_cropped.height}")
        
        # Масштабируем до нужного размера
        img_resized = img_cropped.resize((size, size), Image.Resampling.LANCZOS)
        logger.info(f"Итоговый размер изображения: {img_resized.width}x{img_resized.height}")
        
        # Сохраняем результат
        img_resized.save(image_path, quality=95)
        logger.info(f"Изображение сохранено в: {image_path}")
        
        # Закрываем изображения
        img.close()
        img_cropped.close()
        img_resized.close()
        
        return True
    except Exception as e:
        logger.error(f"Ошибка при обработке изображения: {e}")
        traceback.print_exc()
        return False

async def handle_photo(message: types.Message, state: FSMContext = None):
    """Обработчик фотографий"""
    original_photo_message = message
    
    try:
        logger.info("Начинаю обработку фотографии")
        
        # Проверяем, что есть фото
        if not message.photo:
            logger.error("Фотография отсутствует")
            await message.answer("No photo detected.")
            return False
        
        # Выводим информацию о фото
        photo = message.photo[-1]  # Берем последнее (самое качественное) фото
        logger.info(f"Получено фото: ID={photo.file_id}, Size={photo.width}x{photo.height}")
        
        # Создаем временную директорию для фотографий
        temp_dir = os.path.join(tempfile.gettempdir(), 'pictures')
        os.makedirs(temp_dir, exist_ok=True)
        logger.info(f"Создана/проверена временная директория: {temp_dir}")
        
        # Создаем путь к файлу для конкретного пользователя
        user_id = message.from_user.id
        file_path = os.path.join(temp_dir, f"{user_id}.jpg")
        logger.info(f"Путь для сохранения фото: {file_path}")
        
        # Скачиваем фото
        try:
            file = await message.bot.get_file(photo.file_id)
            logger.info(f"Получен файл: {file.file_id}")
            await message.bot.download_file(file.file_path, file_path)
            logger.info(f"Фото скачано в {file_path}")
            
            # Проверяем, что файл действительно создан
            if os.path.exists(file_path):
                logger.info(f"Файл успешно создан, размер: {os.path.getsize(file_path)} байт")
            else:
                logger.error(f"Файл не создан после скачивания")
                await message.answer("Error: Could not save the photo. Please try again.")
                return False
        except Exception as e:
            logger.error(f"Ошибка при скачивании фото: {e}")
            await message.answer(f"Error downloading photo: {str(e)}")
            return False
        
        # Сначала проверяем на неприемлемый контент
        is_safe, nsfw_confidence, detections = detect_nudity_in_image(file_path)
        
        if not is_safe:
            logger.warning(f"Обнаружен неприемлемый контент в фото пользователя {user_id}")
            
            # Удаляем фотографию пользователя
            try:
                await original_photo_message.delete()
                logger.info("Фото с неприемлемым контентом удалено из чата")
            except Exception as e:
                logger.error(f"Ошибка при удалении фото: {e}")
            
            # Отправляем временное сообщение об ошибке
            error_msg = await message.answer("This type of content is not allowed. Please send an appropriate photo.")
            
            # Ждем 3 секунды и удаляем сообщение об ошибке
            await asyncio.sleep(3)
            try:
                await error_msg.delete()
                logger.info("Сообщение об ошибке удалено")
            except Exception as e:
                logger.error(f"Ошибка при удалении сообщения об ошибке: {e}")
            
            return False
            
        # Только если фото безопасно, проверяем наличие лица
        face_detected, face_count, confidence = detect_face_in_image(file_path)
        
        if not face_detected:
            logger.warning(f"Лицо не обнаружено на фотографии пользователя {user_id}")
            
            # Формируем сообщение об ошибке
            error_message = "No face detected in the photo."
            # Если лицо было обнаружено, но с низкой уверенностью
            if face_count > 0 and confidence > 0:
                error_message += f" A face was detected but with low confidence ({confidence:.2%})."
                error_message += " Please ensure your face occupies a larger portion of the image and is well lit."
            else:
                error_message += " Please send a photo with a clearly visible face."
            
            # Удаляем фотографию пользователя
            try:
                await original_photo_message.delete()
                logger.info("Фото без лица удалено из чата")
            except Exception as e:
                logger.error(f"Ошибка при удалении фото без лица: {e}")
            
            # Отправляем временное сообщение об ошибке
            error_msg = await message.answer(error_message)
            
            # Ждем 3 секунды и удаляем сообщение об ошибке
            await asyncio.sleep(3)
            try:
                await error_msg.delete()
                logger.info("Сообщение об ошибке удалено")
            except Exception as e:
                logger.error(f"Ошибка при удалении сообщения об ошибке: {e}")
            
            return False
        
        logger.info(f"Обнаружено лиц на фото: {face_count}, уверенность: {confidence:.4f}")
        
        # Обрабатываем фото (меняем размер)
        try:
            if not resize_to_square(file_path):
                logger.error("Ошибка при изменении размера фото")
                await message.answer("Error processing image. Please send a clearer photo.")
                return False
        except Exception as e:
            logger.error(f"Ошибка при обработке фото: {e}")
            await message.answer(f"Error processing photo: {str(e)}")
            return False
        
        # Проверяем, что файл все еще существует после обработки
        if not os.path.exists(file_path):
            logger.error(f"Файл не найден после обработки: {file_path}")
            await message.answer("Error: Photo file was lost during processing. Please try again.")
            return False
        
        # Логируем информацию о готовом файле
        try:
            file_size = os.path.getsize(file_path)
            logger.info(f"Обработанный файл: {file_path}, размер: {file_size} байт")
        except Exception as e:
            logger.error(f"Не удалось получить информацию о файле: {e}")
        
        # Сохраняем сообщение пользователя в БД
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=message.chat.id,
                message_id=message.message_id
            )
            session.add(new_message)
            session.commit()
            logger.info("Сообщение сохранено в БД")
        
        logger.info("Фото успешно обработано")
        return True
        
    except Exception as e:
        logger.error(f"Error processing photo: {e}")
        error_message = await message.answer(f"Error processing photo: {str(e)}")
        
        # Сохраняем сообщение об ошибке в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        return False

def register_image_handlers(dp):
    dp.include_router(router)
