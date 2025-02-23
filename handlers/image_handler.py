import os
from aiogram import Router, types, F
from aiogram.types import PhotoSize
import logging
import time

logger = logging.getLogger(__name__)
router = Router()

# Создаем директории для временных файлов
BASE_DIR = "data/note_processing"
PICTURES_DIR = os.path.join(BASE_DIR, "pictures")
VOICES_DIR = os.path.join(BASE_DIR, "voices")

# Создаем все необходимые директории
os.makedirs(PICTURES_DIR, exist_ok=True)
os.makedirs(VOICES_DIR, exist_ok=True)

@router.message(F.photo)
async def handle_photo(message: types.Message):
    """Обработчик фотографий"""
    try:
        # Получаем фото максимального размера
        photo: PhotoSize = message.photo[-1]
        
        # Используем только ID пользователя для имени файла
        file_name = f"{message.from_user.id}.jpg"
        file_path = os.path.join(PICTURES_DIR, file_name)
        
        # Скачиваем файл
        await message.bot.download(
            photo.file_id,
            file_path
        )
        
        logger.info(f"Изображение сохранено: {file_path}")
        await message.answer("Изображение получено и сохранено. Теперь отправьте голосовое сообщение.")
        
    except Exception as e:
        logger.error(f"Ошибка при обработке фото: {e}")
        await message.answer("Произошла ошибка при обработке фотографии.") 