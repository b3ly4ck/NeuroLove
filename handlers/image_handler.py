import os
from aiogram import Router, types, F
from aiogram.types import PhotoSize
import logging
from PIL import Image
from db.users_db import SessionLocal, Message as DBMessage
from utils.message_cleaner import clean_messages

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

@router.message(F.photo)
async def handle_photo(message: types.Message):
    """Обработчик фотографий"""
    try:
        # Очищаем старые сообщения
        await clean_messages(message.bot, message.chat.id, message.message_id)
        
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
        
        # Обрабатываем изображение
        resize_to_square(file_path)
        
        # Сохраняем сообщение пользователя в БД
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=message.chat.id,
                message_id=message.message_id
            )
            session.add(new_message)
            session.commit()
        
        # Отправляем ответ и сохраняем его в БД
        sent_message = await message.answer("Изображение получено и сохранено. Теперь отправьте голосовое сообщение.")
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
            
        logger.info(f"Изображение сохранено и обработано: {file_path}")
        
    except Exception as e:
        logger.error(f"Ошибка при обработке фото: {e}")
        await message.answer("Произошла ошибка при обработке фотографии.") 