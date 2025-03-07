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
    """Упрощенный обработчик фотографий для диагностики"""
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
        
        # Пока пропускаем обработку файла
        # Это будем добавлять постепенно после выявления проблемы
        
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
