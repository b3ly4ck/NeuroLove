from aiogram import types, Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import asyncio
import os
from aiogram.types import PhotoSize
import logging
from PIL import Image
from db.users_db import SessionLocal, Message as DBMessage, User, ViewedProfile, Like
from utils.message_cleaner import clean_messages
from .voice_handler import handle_voice
from .image_handler import handle_photo
from handlers.video_processor import (
    process_video, 
    PICTURES_DIR, 
    VOICES_DIR, 
    OUTPUT_DIR
)
from aiogram.types import FSInputFile
from handlers.shared import UserForm, profile_completion_keyboard, main_menu_keyboard
import re  # Добавьте этот импорт в начало файла, если его еще нет
import tempfile
from utils.face_detection import detect_faces_in_video

# В начало файла после импортов добавляем создание временных директорий
# Создаем временные директории
TEMP_DIR = tempfile.gettempdir()
VOICES_DIR = os.path.join(TEMP_DIR, 'voices')
PICTURES_DIR = os.path.join(TEMP_DIR, 'pictures')
OUTPUT_DIR = os.path.join(TEMP_DIR, 'output')

# Создаем директории если их нет
for dir_path in [VOICES_DIR, PICTURES_DIR, OUTPUT_DIR]:
    os.makedirs(dir_path, exist_ok=True)

logger = logging.getLogger(__name__)
router = Router()

# Клавиатура для подтверждения совершеннолетия
is_adult_keyboard = types.InlineKeyboardMarkup(
    inline_keyboard=[
        [types.InlineKeyboardButton(text="Yes, I am 18+", callback_data="adult_yes")],
        [types.InlineKeyboardButton(text="No, I am under 18", callback_data="adult_no")]
    ]
)

# Клавиатура для выбора пола
gender_keyboard = types.InlineKeyboardMarkup(
    inline_keyboard=[
        [types.InlineKeyboardButton(text="Female", callback_data="gender_female")],
        [types.InlineKeyboardButton(text="Male", callback_data="gender_male")]
    ]
)

# Клавиатура для редактирования профиля
edit_profile_keyboard = types.InlineKeyboardMarkup(
    inline_keyboard=[
        [types.InlineKeyboardButton(text="Edit Name", callback_data="edit_name")],
        [types.InlineKeyboardButton(text="Edit Gender", callback_data="edit_gender")],
        [types.InlineKeyboardButton(text="Edit Media", callback_data="edit_media")],
        [types.InlineKeyboardButton(text="Delete Profile", callback_data="delete_profile")],
        [types.InlineKeyboardButton(text="Back to Menu", callback_data="back_to_menu")]
    ]
)

# Функция для отправки сообщения с подтверждением возраста
async def show_age_confirmation(message: types.Message, state: FSMContext):
    """Отправляет сообщение с подтверждением возраста"""
    # Отправляем сообщение с запросом о возрасте
    sent_message = await message.answer(
        "Are you 18 years or older?",
        reply_markup=is_adult_keyboard
    )
    
    # Сохраняем сообщение бота в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    logger.info(f"Отправлено сообщение с подтверждением возраста пользователю {message.from_user.id}")

@router.message(Command("start"))
async def start_command_handler(message: types.Message, state: FSMContext):
    """Обработчик команды /start"""
    # Очищаем старые сообщения (кроме команды /start)
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Проверяем наличие username
    if not message.from_user.username:
        # Если username отсутствует, отправляем сообщение с инструкцией
        sent_message = await message.answer(
            "⚠️ To use this bot, you need to set a username in your Telegram settings.\n\n"
            "1. Go to Settings → Edit Profile\n"
            "2. Set a username\n"
            "3. Return to this chat and type /start again\n\n"
            "A username is required for other users to be able to contact you."
        )
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Не продолжаем регистрацию
        return
    
    # Отправляем приветственное сообщение
    sent_message = await message.answer(
        "Welcome to the Dating Bot! Let's create your profile.\n\nAre you 18 years or older?",
        reply_markup=is_adult_keyboard
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние для ожидания ответа о возрасте
    await state.set_state(UserForm.is_adult)

@router.callback_query(UserForm.is_adult, F.data == "adult_yes")
async def process_adult_yes(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик подтверждения совершеннолетия"""
    # Проверяем наличие username
    if not callback.from_user.username:
        # Если username отсутствует, отправляем сообщение с инструкцией
        await callback.message.edit_text(
            "⚠️ To use this bot, you need to set a username in your Telegram settings.\n\n"
            "1. Go to Settings → Edit Profile\n"
            "2. Set a username\n"
            "3. Return to this chat and type /start again\n\n"
            "A username is required for other users to be able to contact you."
        )
        
        # Сбрасываем состояние
        await state.clear()
        
        # Отвечаем на callback, чтобы убрать часы загрузки
        await callback.answer()
        return
    
    # Сохраняем ID пользователя и имя пользователя
    user_id = callback.from_user.id
    username = callback.from_user.username
    
    # Обновляем данные пользователя
    await state.update_data(is_adult=True, age=18, user_id=user_id, username=username)
    
    # Редактируем сообщение
    await callback.message.edit_text(
        "Great! Now, please select your gender:",
        reply_markup=gender_keyboard
    )
    
    # Устанавливаем состояние для ожидания выбора пола
    await state.set_state(UserForm.gender)
    
    # Отвечаем на callback, чтобы убрать часы загрузки
    await callback.answer()

@router.callback_query(UserForm.is_adult, F.data == "adult_no")
async def process_adult_no(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик отказа от совершеннолетия"""
    # Редактируем сообщение
    await callback.message.edit_text(
        "Sorry, but you must be at least 18 years old to use this bot."
    )
    
    # Сбрасываем состояние
    await state.clear()
    
    # Отвечаем на callback, чтобы убрать часы загрузки
    await callback.answer()

@router.callback_query(UserForm.gender)
async def process_gender_selection(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик выбора пола"""
    # Получаем выбранный пол
    gender_data = callback.data.split("_")[1]
    gender_map = {
        "female": "Female",
        "male": "Male"
    }
    gender = gender_map.get(gender_data, "Other")
    
    # Обновляем данные пользователя
    await state.update_data(gender=gender)
    
    # Редактируем сообщение
    await callback.message.edit_text(
        f"You selected: {gender}\n\nNow, please enter your name:"
    )
    
    # Устанавливаем состояние для ожидания имени
    await state.set_state(UserForm.name)

    # Отвечаем на callback, чтобы убрать часы загрузки
    await callback.answer()

@router.message(UserForm.name, F.text)
async def name_handler(message: types.Message, state: FSMContext):
    name = message.text.strip()
    
    # Проверяем, что имя не содержит цифр и имеет минимальную длину
    if len(name) < 2 or re.search(r'\d', name):
        await send_error_message(
            message, 
            "Please enter a valid name (minimum 2 characters, no digits)"
        )
        return 
    
    # Если имя валидное, очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Сохраняем сообщение пользователя
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()
    
    await state.update_data(name=name)
    
    sent_message = await message.answer(
        f"Thank you, {name}! Now let's record a voice message or a circle video of yourself."
    )
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние для ожидания медиа
    await state.set_state(UserForm.media)

# Обработчик голосовых сообщений в состоянии ввода имени
@router.message(UserForm.name, F.voice)
async def voice_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Please enter your name textually (not voice message)")

# Обработчик видеосообщений в состоянии ввода имени
@router.message(UserForm.name, F.video_note)
async def video_note_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Please enter your name textually (not video message)")

# Обработчик фото в состоянии ввода имени
@router.message(UserForm.name, F.photo)
async def photo_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Please enter your name textually (not photo)")

# Общий обработчик для всех остальных типов сообщений в состоянии ввода имени
@router.message(UserForm.name)
async def any_message_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Please enter your name textually")

@router.message(UserForm.media)
async def media_handler(message: types.Message, state: FSMContext):
    # Сохраняем сообщение пользователя
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()

    if message.voice:
        # Используем существующий обработчик голосовых сообщений
        logger.info("Получено голосовое сообщение в media_handler")
        voice_processed = await handle_voice(message)
        
        if voice_processed:
            # Получаем данные состояния для проверки
            data = await state.get_data()
            current_state = await state.get_state()
            logger.info(f"Текущее состояние при обработке голоса: {current_state}, Данные состояния: {data}")
            
            # Сохраняем информацию о файле в состоянии
            await state.update_data(
                media_type="voice",
                media_file_id=message.voice.file_id
            )
            logger.info(f"Информация о голосовом сообщении добавлена в состояние")
            
            # Проверяем наличие всех необходимых данных для создания профиля
            if 'name' not in data or 'gender' not in data:
                logger.warning(f"Недостаточно данных для создания профиля: {data}")
                missing_fields = []
                if 'name' not in data:
                    missing_fields.append("имя")
                if 'gender' not in data:
                    missing_fields.append("пол")
                
                missing_fields_str = ", ".join(missing_fields)
                warning_message = f"Для завершения регистрации не хватает информации: {missing_fields_str}."
                
                await message.answer(warning_message + " Пожалуйста, пройдите регистрацию заново.")
                
                # Возвращаемся к вопросу о возрасте и продолжаем стандартный поток
                await state.set_state(UserForm.is_adult)
                await show_age_confirmation(message, state)
                return
            
            # Если все данные есть, показываем сообщение об успешном создании профиля
            logger.info(f"Создаем профиль с данными: {data}")
            
            # Вместо завершения регистрации переходим к шагу добавления фото
            await state.set_state(UserForm.photo)
            sent_message = await message.answer(
                "Great! Voice message received. Now, please send your photo to complete the registration."
            )
            
            # Сохраняем сообщение бота
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=sent_message.message_id
                )
                session.add(bot_message)
                session.commit()
            
            return
        else:
            # Если обработка голосового сообщения не удалась
            error_message = await message.answer("Error processing voice message. Please try again.")
            
            # Сохраняем сообщение об ошибке в БД
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=error_message.message_id
                )
                session.add(bot_message)
                session.commit()
            return
    elif message.video_note:
        # Обработка видеокружка
        logger.info(f"Получен видеокружок от пользователя {message.from_user.id}")
        
        # Получаем текущее состояние для логирования
        current_state = await state.get_state()
        logger.info(f"Текущее состояние при получении видеокружка: {current_state}")
        
        # Проверяем, находится ли пользователь в правильном состоянии
        if current_state != UserForm.media.state:
            logger.warning(f"Видеокружок получен в неожиданном состоянии: {current_state}")
            unexpected_state_message = await message.answer(
                "Видеокружок получен в неожиданном состоянии. "
                "Продолжаем процесс регистрации."
            )
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=unexpected_state_message.message_id
                )
                session.add(bot_message)
                session.commit()
        
        # Создаем временные директории
        TEMP_DIR = tempfile.gettempdir()
        VIDEO_DIR = os.path.join(TEMP_DIR, 'videos')
        os.makedirs(VIDEO_DIR, exist_ok=True)
        logger.info(f"Создана/проверена временная директория: {VIDEO_DIR}")
        
        # Скачиваем видео
        try:
            video_note = message.video_note
            logger.info(f"Получен видеокружок: ID={video_note.file_id}, Duration={video_note.duration} сек")
            
            file = await message.bot.get_file(video_note.file_id)
            logger.info(f"Получен файл: {file.file_id}")
            
            user_id = message.from_user.id
            video_path = os.path.join(VIDEO_DIR, f"{user_id}_video_note.mp4")
            logger.info(f"Путь для сохранения видео: {video_path}")
            
            await message.bot.download_file(file.file_path, video_path)
            logger.info(f"Видеокружок скачан в {video_path}")
            
            # Проверяем наличие файла
            if not os.path.exists(video_path):
                logger.error(f"Файл не создан после скачивания")
                await message.answer("Error: Could not save the video. Please try again.")
                return
            
            file_size = os.path.getsize(video_path)
            logger.info(f"Файл успешно создан, размер: {file_size} байт")
            
            # Проверяем наличие лица на видео
            processing_message = await message.answer("Обрабатываю ваше видео... Пожалуйста, подождите.")
            logger.info("Начинаю анализ лиц в видео")
            
            # Проверяем видео на наличие лица каждые 5 секунд
            all_intervals_have_faces, intervals, avg_confidence = detect_faces_in_video(video_path, check_interval=5)
            
            if not all_intervals_have_faces:
                # Находим интервалы без лица
                missing_face_intervals = [t for t, has_face, conf in intervals if not has_face]
                
                # Собираем сообщение об ошибке
                if len(missing_face_intervals) == 1:
                    error_text = f"Ваше лицо не видно в видео на отметке {missing_face_intervals[0]} секунд."
                else:
                    error_text = f"Ваше лицо не видно в видео на отметках: {', '.join(str(t) for t in missing_face_intervals[:3])}"
                    if len(missing_face_intervals) > 3:
                        error_text += f" и еще {len(missing_face_intervals) - 3} отметках."
                    else:
                        error_text += "."
                
                # Добавляем информацию об уверенности, если лицо было обнаружено, но с низкой уверенностью
                intervals_with_low_confidence = [(t, conf) for t, has_face, conf in intervals if not has_face and conf > 0]
                if intervals_with_low_confidence:
                    avg_low_conf = sum(conf for _, conf in intervals_with_low_confidence) / len(intervals_with_low_confidence)
                    error_text += f"\n\nНа некоторых кадрах лицо было обнаружено, но с низкой уверенностью ({avg_low_conf:.2%})."
                    error_text += f" Пожалуйста, запишите видео, где ваше лицо занимает большую часть кадра и хорошо освещено."
                
                error_text += "\n\nПожалуйста, запишите видео, где ваше лицо хорошо видно на протяжении всей записи."
                
                logger.warning(f"Лицо не обнаружено на видео пользователя {user_id}: {error_text}")
                error_message = await message.answer(error_text)
                
                # Сохраняем сообщение об ошибке в БД
                with SessionLocal() as session:
                    bot_message = DBMessage(
                        user_id=message.chat.id,
                        message_id=error_message.message_id
                    )
                    session.add(bot_message)
                    session.commit()
                
                # Удаляем сообщение о процессе
                try:
                    await processing_message.delete()
                except Exception as e:
                    logger.error(f"Ошибка при удалении сообщения о процессе: {e}")
                
                return
            
            logger.info(f"Лицо обнаружено во всех проверенных интервалах видео")
            
            # Удаляем сообщение о процессе
            try:
                await processing_message.delete()
            except Exception as e:
                logger.error(f"Ошибка при удалении сообщения о процессе: {e}")
            
            # Получаем текущие данные состояния
            data = await state.get_data()
            current_state = await state.get_state()
            logger.info(f"Текущее состояние: {current_state}, Данные состояния: {data}")
            
            # Сохраняем информацию о видео в состоянии в любом случае
            await state.update_data(
                media_type="video_note",
                media_file_id=video_note.file_id,
                media_file_path=video_path
            )
            logger.info(f"Информация о видео добавлена в состояние")
            
            # Проверяем состояние и содержимое данных
            if current_state != UserForm.media.state:
                logger.warning(f"Неожиданное состояние: {current_state}, ожидалось UserForm.media")
            
            # Определяем, нужно ли завершить регистрацию или вернуться к вопросу о возрасте
            if 'name' not in data or 'gender' not in data:
                logger.warning(f"Недостаточно данных для создания профиля: {data}")
                missing_fields = []
                if 'name' not in data:
                    missing_fields.append("имя")
                if 'gender' not in data:
                    missing_fields.append("пол")
                
                missing_fields_str = ", ".join(missing_fields)
                warning_message = f"Для завершения регистрации не хватает информации: {missing_fields_str}."
                
                await message.answer(warning_message + " Пожалуйста, пройдите регистрацию заново.")
                
                # Возвращаемся к вопросу о возрасте и продолжаем стандартный поток
                await state.set_state(UserForm.is_adult)
                await show_age_confirmation(message, state)
                return
            
            # Если все данные есть, показываем сообщение об успешном создании профиля
            logger.info(f"Создаем профиль с данными: {data}")
            await show_completion(message, state, "video_note", video_note.file_id)
            return
        except Exception as e:
            logger.error(f"Ошибка при обработке видеокружка: {e}")
            error_message = await message.answer(f"Ошибка при обработке видео: {str(e)}")
            
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=error_message.message_id
                )
                session.add(bot_message)
                session.commit()
            return
    
    elif message.text:
        # Сбрасываем состояние если это текстовое сообщение
        error_message = await message.answer("Please send a voice message or a circle video.")
        
        # Сохраняем сообщение об ошибке в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Удаляем сообщение пользователя
        try:
            await message.delete()
            logger.info(f"Удалено текстовое сообщение пользователя: {message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении текстового сообщения: {e}")
        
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
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения об ошибке: {e}")
    else:
        # Отправляем сообщение об ошибке
        error_message = await message.answer(
            "Please send either a voice message or a circle video."
        )
        
        # Сохраняем сообщение об ошибке в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Удаляем сообщение пользователя
        try:
            await message.delete()
            logger.info(f"Удалено сообщение пользователя: {message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения пользователя: {e}")
        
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
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения об ошибке: {e}")

@router.message(UserForm.photo, F.photo)
async def process_photo_and_create_video(message: types.Message, state: FSMContext):
    # Сохраняем сообщение пользователя
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()
    
    # Обрабатываем фото
    logger.info("Получено фото в process_photo_and_create_video")
    photo_processed = await handle_photo(message)
    
    if not photo_processed:
        logger.warning("Фото не было обработано успешно")
        return
        
    data = await state.get_data()
    user_id = data.get('user_id', message.from_user.id)
    logger.info(f"Получены данные пользователя: user_id={user_id}")
    
    # Пути к файлам во временных директориях
    image_path = os.path.join(PICTURES_DIR, f"{user_id}.jpg")
    voice_path = os.path.join(VOICES_DIR, f"{user_id}.ogg")
    output_path = os.path.join(OUTPUT_DIR, f"{user_id}.mp4")
    
    logger.info(f"Пути к файлам: image={image_path}, voice={voice_path}, output={output_path}")
    
    # Проверяем наличие файлов
    if not os.path.exists(image_path):
        logger.error(f"Файл изображения не найден: {image_path}")
        error_message = await message.answer("Image file not found. Please send the photo again.")
        
        # Сохраняем сообщение об ошибке в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        return
    
    if not os.path.exists(voice_path):
        logger.error(f"Аудиофайл не найден: {voice_path}")
        error_message = await message.answer("Voice file not found. Please send the voice message again.")
        
        # Сохраняем сообщение об ошибке в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        return
    
    # Удаляем фотографию пользователя перед отправкой сообщения о создании видео
    try:
        await message.delete()
        logger.info(f"Удалено фото пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении фото пользователя: {e}")
    
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Отправляем сообщение о начале обработки
    processing_message = await message.answer("Creating your video message...")
    
    # Сохраняем сообщение о начале обработки
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=processing_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Создаем видео
    logger.info("Начинаю создание видео")
    video_created = await process_video(image_path, voice_path, output_path)
    
    if video_created and os.path.exists(output_path):
        logger.info(f"Видео успешно создано: {output_path}")
        
        # Удаляем сообщение "Creating your video message..."
        try:
            await processing_message.delete()
            logger.info(f"Удалено сообщение о создании видео: {processing_message.message_id}")
            
            # Удаляем запись из БД
            with SessionLocal() as session:
                session.query(DBMessage).filter(
                    DBMessage.user_id == message.chat.id,
                    DBMessage.message_id == processing_message.message_id
                ).delete()
                session.commit()
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения о создании видео: {e}")
        
        # Отправляем видео как видеозаметку
        try:
            logger.info(f"Отправляю видео пользователю")
            video_file = FSInputFile(output_path)
            video_message = await message.answer_video_note(video_file)
            logger.info(f"Видео успешно отправлено")
            
            # Сохраняем ID видеосообщения в состоянии пользователя
            await state.update_data(video_message_id=video_message.message_id)
            
            # Сохраняем пользователя и сообщения в БД
            with SessionLocal() as session:
                # Сохраняем пользователя
                new_user = User(
                    user_id=data['user_id'],
                    username=data.get('username'),
                    name=data['name'],
                    age=data['age'],
                    gender=data['gender'],
                    video_file_id=video_message.video_note.file_id
                )
                session.add(new_user)
                
                # Сохраняем видеосообщение
                video_msg_db = DBMessage(
                    user_id=message.chat.id,
                    message_id=video_message.message_id
                )
                session.add(video_msg_db)
                session.commit()
                logger.info(f"Данные пользователя сохранены в БД")
                
            # Отправляем финальное сообщение с клавиатурой
            final_message = await message.answer(
                "✅ Your profile has been successfully created! You can now edit your profile or start meeting new people.", 
                reply_markup=profile_completion_keyboard
            )
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=final_message.message_id
                )
                session.add(bot_message)
                session.commit()
                
            await state.set_state(UserForm.edit_profile)
            logger.info(f"Процесс регистрации успешно завершен")
            
        except Exception as e:
            logger.error(f"Ошибка при отправке видео: {e}")
            error_message = await message.answer(f"Error sending video: {str(e)}")
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=error_message.message_id
                )
                session.add(bot_message)
                session.commit()
    else:
        logger.error(f"Ошибка при создании видео или файл не существует: {output_path}")
        error_message = await message.answer("An error occurred while creating video. Please try again.")
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()

async def show_completion(message: types.Message, state: FSMContext, file_type: str, file_id: str):
    """
    Завершает регистрацию пользователя, сохраняет профиль и отправляет подтверждение.
    
    Проверяет наличие всех необходимых данных и создает профиль пользователя.
    Если данные неполные, отправляет сообщение об ошибке и сбрасывает состояние.
    """
    # Логируем начало завершения регистрации
    current_state = await state.get_state()
    logger.info(f"Завершение регистрации для пользователя {message.from_user.id}, тип файла: {file_type}, текущее состояние: {current_state}")
    
    # Получаем данные состояния
    data = await state.get_data()
    logger.info(f"Данные состояния при завершении регистрации: {data}")
    
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Если user_id отсутствует, используем ID из сообщения
    if 'user_id' not in data:
        data['user_id'] = message.from_user.id
        await state.update_data(user_id=message.from_user.id)
        logger.info(f"Добавлен user_id в состояние: {message.from_user.id}")
    
    # Проверяем наличие username
    if not message.from_user.username:
        # Если username отсутствует, отправляем сообщение с инструкцией
        logger.warning(f"У пользователя {message.from_user.id} отсутствует username")
        sent_message = await message.answer(
            "⚠️ To use this bot, you need to set a username in your Telegram settings.\n\n"
            "1. Go to Settings → Edit Profile\n"
            "2. Set a username\n"
            "3. Return to this chat and type /start again\n\n"
            "A username is required for other users to be able to contact you."
        )
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Сбрасываем состояние
        await state.clear()
        logger.info(f"Состояние сброшено из-за отсутствия username")
        
        # Не продолжаем регистрацию
        return
    
    # Если username отсутствует в данных, используем username из сообщения
    if 'username' not in data:
        data['username'] = message.from_user.username
        await state.update_data(username=message.from_user.username)
        logger.info(f"Добавлен username в состояние: {message.from_user.username}")
    
    # Проверяем наличие обязательных полей
    required_fields = ['name', 'gender', 'user_id', 'username']
    missing_fields = [field for field in required_fields if field not in data]
    
    if missing_fields:
        missing_fields_str = ", ".join(missing_fields)
        logger.error(f"Отсутствуют обязательные поля для создания профиля: {missing_fields}")
        
        # Отправляем подробное сообщение об ошибке
        error_message = await message.answer(
            f"⚠️ Registration error: Missing required information: {missing_fields_str}.\n\n"
            f"Current data: {', '.join([f'{k}={v}' for k, v in data.items() if k in required_fields and k in data])}\n\n"
            f"Please start over with /start"
        )
        
        # Сохраняем сообщение об ошибке
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Сбрасываем состояние
        await state.clear()
        logger.info(f"Состояние сброшено из-за отсутствия полей: {missing_fields_str}")
        return
    
    # Сохраняем пользователя в базу данных
    with SessionLocal() as session:
        new_user = User(
            user_id=data['user_id'],
            username=data.get('username'),
            name=data['name'],
            age=data['age'],
            gender=data['gender'],
            video_file_id=file_id
        )
        session.add(new_user)
        session.commit()
    
    # Отправляем видеосообщение пользователю
    video_message = await message.answer_video_note(file_id)
    
    # Сохраняем ID видеосообщения в состоянии пользователя
    await state.update_data(video_message_id=video_message.message_id)
    
    # Сохраняем сообщение бота в базе данных
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=video_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Отправляем сообщение об успешном создании с inline кнопками
    completion_message = await message.answer(
        "✅ Your profile has been successfully created! You can now edit your profile or start meeting new people.",
        reply_markup=profile_completion_keyboard
    )
    
    # Сохраняем сообщение бота в базе данных, чтобы потом его можно было удалить
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=completion_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние редактирования профиля
    await state.set_state(UserForm.edit_profile)

# Обновляем обработчик редактирования профиля
@router.callback_query(F.data == "edit_profile")
async def edit_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    # Редактируем сообщение
    await callback.message.edit_text(
        "What would you like to edit?", 
        reply_markup=edit_profile_keyboard
    )
    
    # Устанавливаем состояние редактирования профиля
    await state.set_state(UserForm.edit_profile)

    # Отвечаем на callback
    await callback.answer()

# Обработчик для удаления профиля
@router.callback_query(UserForm.edit_profile, F.data == "delete_profile")
async def delete_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    # Создаем клавиатуру для подтверждения
    confirm_keyboard = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="Yes, delete my profile", callback_data="confirm_delete")],
            [types.InlineKeyboardButton(text="No, keep my profile", callback_data="cancel_delete")]
        ]
    )
    
    # Редактируем сообщение
    await callback.message.edit_text(
        "Are you sure you want to delete your profile? This action cannot be undone.",
        reply_markup=confirm_keyboard
    )
    
    # Устанавливаем состояние подтверждения удаления
    await state.set_state(UserForm.delete_confirmation)
    
    # Отвечаем на callback
    await callback.answer()

# Обработчик подтверждения удаления профиля
@router.callback_query(UserForm.delete_confirmation, F.data == "confirm_delete")
async def confirm_delete_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик подтверждения удаления профиля"""
    user_id = callback.from_user.id
    
    try:
        # Очищаем все сообщения бота в чате перед удалением профиля
        await clean_messages(callback.bot, callback.message.chat.id)
        
        # 1. Удаляем просмотры профилей
        with SessionLocal() as session:
            session.query(ViewedProfile).filter(ViewedProfile.viewer_id == user_id).delete()
            session.commit()
        
        with SessionLocal() as session:
            session.query(ViewedProfile).filter(ViewedProfile.viewed_id == user_id).delete()
            session.commit()
        
        # 2. Удаляем лайки
        with SessionLocal() as session:
            session.query(Like).filter(Like.liker_id == user_id).delete()
            session.commit()
        
        with SessionLocal() as session:
            session.query(Like).filter(Like.liked_id == user_id).delete()
            session.commit()
        
        # 3. Удаляем сообщения пользователя
        with SessionLocal() as session:
            session.query(DBMessage).filter(DBMessage.user_id == user_id).delete()
            session.commit()
        
        # 4. Удаляем профиль пользователя
        with SessionLocal() as session:
            session.query(User).filter(User.user_id == user_id).delete()
            session.commit()
        
        # Отправляем новое сообщение вместо редактирования
        sent_message = await callback.bot.send_message(
            callback.message.chat.id,
            "Your profile has been successfully deleted. Type /start to create a new profile."
        )
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        # Сбрасываем состояние
        await state.clear()
        
    except Exception as e:
        logger.error(f"Error deleting profile: {e}")
        
        # Отправляем новое сообщение вместо редактирования
        sent_message = await callback.bot.send_message(
            callback.message.chat.id,
            "Your profile has been deleted. Type /start to create a new profile."
        )
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Сбрасываем состояние в любом случае
        await state.clear()
    
    # Отвечаем на callback
    await callback.answer()

# Обработчик отмены удаления профиля
@router.callback_query(UserForm.delete_confirmation, F.data == "cancel_delete")
async def cancel_delete_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    # Редактируем сообщение
    await callback.message.edit_text(
        "Profile deletion cancelled. Returning to the main menu.",
        reply_markup=profile_completion_keyboard
    )
    
    # Возвращаемся к редактированию профиля
    await state.set_state(UserForm.edit_profile)
    
    # Отвечаем на callback
    await callback.answer()

async def send_error_message(message: types.Message, error_text: str):
    """Отправляет сообщение об ошибке, удаляет его через 2 секунды и удаляет сообщение пользователя"""
    # Удаляем сообщение пользователя с невалидной информацией
    try:
        await message.delete()
        logger.info(f"Удалено сообщение пользователя с невалидной информацией: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении сообщения пользователя: {e}")
    
    # Отправляем сообщение об ошибке
    error_message = await message.answer(error_text)
    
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
    except Exception as e:
        logger.error(f"Ошибка при удалении сообщения об ошибке: {e}")

def register_command_handlers(dp):
    dp.include_router(router)
    

       