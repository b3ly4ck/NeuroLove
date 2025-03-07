import os
from aiogram import Router, types, F
from aiogram.types import PhotoSize
import logging
from PIL import Image
from db.users_db import SessionLocal, Message as DBMessage
from utils.message_cleaner import clean_messages
from aiogram.fsm.context import FSMContext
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

def resize_to_square(image_path: str, size: int = 640):
    """Преобразует изображение в квадрат нужного размера"""
    with Image.open(image_path) as img:
        # Определяем размеры для обрезки
        width, height = img.size
        new_size = min(width, height)
        
        # Вычисляем координаты для центральной обрезки
        left = (width - new_size) // 2
        top = (height - new_size) // 2
        right = left + new_size
        bottom = top + new_size
        
        # Обрезаем изображение до квадрата и изменяем размер
        img = img.crop((left, top, right, bottom))
        img = img.resize((size, size), Image.Resampling.LANCZOS)
        
        # Сохраняем обработанное изображение
        img.save(image_path, quality=95)

async def handle_photo(message: types.Message, state: FSMContext = None):
    """Обработчик фотографий"""
    # Создаем временную директорию для фотографий
    temp_dir = os.path.join(tempfile.gettempdir(), 'pictures')
    os.makedirs(temp_dir, exist_ok=True)
    
    # Создаем временный файл
    with tempfile.NamedTemporaryFile(suffix='.jpg', dir=temp_dir, delete=False) as temp_file:
        file_path = temp_file.name
        try:
            # Скачиваем файл
            await message.photo[-1].download(destination_file=file_path)
            
            # Открываем изображение для проверки
            with Image.open(file_path) as img:
                # Проверяем размеры
                if img.width < 640 or img.height < 640:
                    error_message = await message.answer("Image is too small. Please send a larger image (at least 640x640 pixels).")
                    
                    # Сохраняем сообщение об ошибке в БД
                    with SessionLocal() as session:
                        bot_message = DBMessage(
                            user_id=message.chat.id,
                            message_id=error_message.message_id
                        )
                        session.add(bot_message)
                        session.commit()
                    
                    return False
                
                # Обрезаем изображение до квадрата
                min_side = min(img.width, img.height)
                left = (img.width - min_side) // 2
                top = (img.height - min_side) // 2
                right = left + min_side
                bottom = top + min_side
                
                img_cropped = img.crop((left, top, right, bottom))
                img_resized = img_cropped.resize((640, 640))
                img_resized.save(file_path)
            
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
            logger.error(f"Error processing photo: {e}")
            error_message = await message.answer("Error processing photo. Please try again.")
            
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

def register_image_handlers(dp):
    dp.include_router(router)
