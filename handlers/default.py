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

@router.message(Command("start"))
async def start_command_handler(message: types.Message, state: FSMContext):
    """Обработчик команды /start"""
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Сохраняем сообщение пользователя
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()
    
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
        
        # Сбрасываем состояние
        await state.clear()
        
        # Не продолжаем регистрацию
        return
    
    name = message.text.strip()
    
    # Проверяем, что имя не содержит цифр и имеет минимальную длину
    if len(name) < 2 or re.search(r'\d', name):
        await send_error_message(
            message, 
            "Пожалуйста, введите корректное имя (минимум 2 символа, без цифр)"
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
    await send_error_message(message, "Пожалуйста, введите ваше имя текстом (не голосовое сообщение)")

# Обработчик видеосообщений в состоянии ввода имени
@router.message(UserForm.name, F.video_note)
async def video_note_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Пожалуйста, введите ваше имя текстом (не видеосообщение)")

# Обработчик фото в состоянии ввода имени
@router.message(UserForm.name, F.photo)
async def photo_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Пожалуйста, введите ваше имя текстом (не фотография)")

# Общий обработчик для всех остальных типов сообщений в состоянии ввода имени
@router.message(UserForm.name)
async def any_message_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Пожалуйста, введите ваше имя текстом")

@router.message(UserForm.media)
async def media_handler(message: types.Message, state: FSMContext):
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
        
        # Сбрасываем состояние
        await state.clear()
        
        # Не продолжаем регистрацию
        return
    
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
        await handle_voice(message)
        await state.update_data(voice_file_id=message.voice.file_id)
        
        # Просим пользователя отправить фото
        sent_message = await message.answer("Great! Now please send me a photo to create your profile video.")
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        await state.set_state(UserForm.photo)
        return
    elif message.video_note:
        # Сохраняем ID оригинального видеосообщения пользователя
        user_video_message_id = message.message_id
        logger.info(f"Получено видеосообщение от пользователя с ID: {user_video_message_id}")
        
        # Сохраняем данные о видео
        await state.update_data(
            media_type="video_note", 
            media_file_id=message.video_note.file_id,
            user_video_message_id=user_video_message_id  # Сохраняем ID оригинального сообщения
        )
        
        # Пытаемся удалить оригинальное видеосообщение пользователя
        try:
            await message.delete()
            logger.info(f"Удалено оригинальное видеосообщение пользователя с ID: {user_video_message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении оригинального видеосообщения: {e}")
        
        # Продолжаем обработку
        await show_completion(message, state, "video_note", message.video_note.file_id)
        return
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
            logger.error(f"Ошибка при удалении сообщения: {e}")
        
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
        
        # Сбрасываем состояние
        await state.clear()
        
        # Не продолжаем регистрацию
        return
    
    # Сохраняем сообщение пользователя
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()
    
    # Обрабатываем фото
    await handle_photo(message)
    
    data = await state.get_data()
    user_id = data.get('user_id', message.from_user.id)
    
    # Пути к файлам
    image_path = os.path.join(PICTURES_DIR, f"{user_id}.jpg")
    voice_path = os.path.join(VOICES_DIR, f"{user_id}.ogg")
    output_path = os.path.join(OUTPUT_DIR, f"{user_id}.mp4")
    
    # Проверяем наличие файлов
    if not os.path.exists(image_path):
        error_message = await message.answer("Изображение не найдено. Пожалуйста, отправьте фото снова.")
        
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
            logger.info(f"Удалено фото пользователя: {message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении фото пользователя: {e}")
        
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
        
        return
    
    if not os.path.exists(voice_path):
        error_message = await message.answer("Голосовое сообщение не найдено. Пожалуйста, отправьте голосовое сообщение снова.")
        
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
            logger.info(f"Удалено фото пользователя: {message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении фото пользователя: {e}")
        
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
        
        return
    
    # Создаем видео
    try:
        # Удаляем фото пользователя
        try:
            await message.delete()
            logger.info(f"Удалено фото пользователя: {message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении фото пользователя: {e}")
        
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
        await process_video(image_path, voice_path, output_path)
        
        # Проверяем, что видео создано
        if os.path.exists(output_path):
            # Удаляем сообщение "Creating your video message..."
            try:
                await processing_message.delete()
                # Удаляем запись из БД
                with SessionLocal() as session:
                    session.query(DBMessage).filter(
                        DBMessage.user_id == message.chat.id,
                        DBMessage.message_id == processing_message.message_id
                    ).delete()
                    session.commit()
                logger.info(f"Удалено сообщение о создании видео: {processing_message.message_id}")
            except Exception as e:
                logger.error(f"Ошибка при удалении сообщения о создании видео: {e}")
            
            # Теперь можно очистить старые сообщения, так как видео уже создано
            await clean_messages(message.bot, message.chat.id, message.message_id)
            
            # Отправляем видео как видеозаметку
            video_file = FSInputFile(output_path)
            video_message = await message.answer_video_note(video_file)
            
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
                
            # Очищаем временные файлы
            for path in [image_path, voice_path, output_path]:
                if os.path.exists(path):
                    os.remove(path)
                    
            # Отправляем финальное сообщение с клавиатурой вместо сводки профиля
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
            
    except Exception as e:
        logger.error(f"Ошибка при создании видео: {e}")
        error_message = await message.answer("Произошла ошибка при создании видео. Пожалуйста, попробуйте еще раз.")
        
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
            logger.info(f"Удалено фото пользователя: {message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении фото пользователя: {e}")
        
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

async def show_completion(message: types.Message, state: FSMContext, file_type: str, file_id: str):
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    data = await state.get_data()
    
    # Если user_id отсутствует, используем ID из сообщения
    if 'user_id' not in data:
        data['user_id'] = message.from_user.id
        await state.update_data(user_id=message.from_user.id)
    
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
        
        # Сбрасываем состояние
        await state.clear()
        
        # Не продолжаем регистрацию
        return
    
    # Если username отсутствует, используем username из сообщения
    if 'username' not in data:
        data['username'] = message.from_user.username
        await state.update_data(username=message.from_user.username)
    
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
    

       