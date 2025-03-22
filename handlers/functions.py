from aiogram import types, Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import asyncio
import os
from moviepy.video.VideoClip import ImageClip
from moviepy.audio.io.AudioFileClip import AudioFileClip
import tempfile
from db.users_db import SessionLocal, Message as DBMessage
import logging
import random
from aiogram.types import (
    KeyboardButton, ReplyKeyboardMarkup, InlineKeyboardButton,
    InlineKeyboardMarkup, ReplyKeyboardRemove
)
from PIL import Image
from utils.speech_utils import transcribe_voice_message, transcribe_video_note

logger = logging.getLogger(__name__)
router = Router()

class UserForm(StatesGroup):
    # Account info
    username = State()
    user_id = State()

    # User info 
    age = State()
    gender = State()
    name = State()
    media = State()
    photo = State()
    is_adult = State()
   

# Create the gender keyboard once at the module level
gender_keyboard = types.ReplyKeyboardMarkup(
    keyboard=[
        [types.KeyboardButton(text="Female")],
        [types.KeyboardButton(text="Male")]
    ],
    resize_keyboard=True,
    one_time_keyboard=True
)

@router.message(Command('start'))
async def start_command_handler(message: types.Message, state: FSMContext):
    # Get user id and username and save to state
    user_id = message.from_user.id
    username = message.from_user.username
    await state.update_data(user_id=user_id)
    await state.update_data(username=username)

    # Output hello message
    hello_message = f"Welcome to NeuroLove, {username} 😍\n\nI'll help you find a partner or just friends 👫"
    await message.answer(hello_message)

    # Prompt for age 
    await asyncio.sleep(2)  # Sleep for 2 seconds
    await message.answer('What is your age?')
    await state.set_state(UserForm.age)

# Age prompt handler 
@router.message(UserForm.age)
async def age_handler(message: types.Message, state: FSMContext):
    # Check if message is a number (age)
    if message.text.isdigit():
        age = int(message.text)
        if age < 18:
            await message.answer("You're too young!")
            await state.clear()
        else:
            await state.update_data(age=age)
            await asyncio.sleep(2) # Sleep for 2 seconds
            await message.answer('Great! Now tell me your gender?', reply_markup=gender_keyboard)
            await state.set_state(UserForm.gender)
    else:
        await message.answer("Please enter a valid age (numbers only).")

# Gender prompt handler 
@router.message(UserForm.gender, F.text)
async def gender_handler(message: types.Message, state: FSMContext):
    # Check if the input is valid
    if message.text in ["Female", "Male"]:
        # Save gender and move to next state
        await state.update_data(gender=message.text)
        await asyncio.sleep(2) # Sleep for 2 seconds
        await message.answer(f"Got it! Finally, what is your name?")
        await state.set_state(UserForm.name)
    else:
        # Отправляем сообщение об ошибке без клавиатуры
        error_message = await message.answer(
            "Please select your gender using the keyboard buttons."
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
            logger.info(f"Удалено текстовое сообщение пользователя: {message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении текстового сообщения: {e}")
        
        # Ждем 5 секунд и удаляем сообщение об ошибке
        await asyncio.sleep(5)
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

# Обработчик голосовых сообщений в состоянии выбора гендера
@router.message(UserForm.gender, F.voice)
async def voice_in_gender_handler(message: types.Message, state: FSMContext):
    # Транскрибируем сообщение, но не используем результат на этом шаге
    await transcribe_voice_message(message, state)
    
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please select your gender using the keyboard buttons (not a voice message)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем голосовое сообщение пользователя
    try:
        await message.delete()
        logger.info(f"Удалено голосовое сообщение пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении голосового сообщения: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик видеосообщений в состоянии выбора гендера
@router.message(UserForm.gender, F.video_note)
async def video_note_in_gender_handler(message: types.Message, state: FSMContext):
    # Транскрибируем видеосообщение, но не используем результат на этом шаге
    await transcribe_video_note(message, state)
    
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please select your gender using the keyboard buttons (not a video message)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем видеосообщение пользователя
    try:
        await message.delete()
        logger.info(f"Удалено видеосообщение пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении видеосообщения: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Общий обработчик для всех остальных типов сообщений в состоянии выбора гендера
@router.message(UserForm.gender)
async def any_message_in_gender_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please select your gender using the keyboard buttons."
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
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Name prompt handler
@router.message(UserForm.name)
async def name_handler(message: types.Message, state: FSMContext):
    # Get the name from the message
    name = message.text.strip()
    
    # Basic validation
    if len(name) < 2:
        await message.answer("Please enter a valid name (at least 2 characters)")
        return 
    
    # Save the name and complete the form
    await state.update_data(name=name)
    await asyncio.sleep(2) # Sleep for 2 seconds
    await message.answer(f"Thank you, {name}! Now let's record a short voice message or a video of yourself.")
    await state.set_state(UserForm.media)

async def photo_handler(message: types.Message, state: FSMContext):
    # Этот обработчик больше не используется, так как мы добавили более специфичный обработчик в default.py
    # Оставляем его здесь для совместимости, но он не будет вызываться
    pass

async def create_circle_video(photo_path: str, audio_path: str, output_path: str):
    # Create a video from the photo with the voice message as audio
    photo_clip = ImageClip(photo_path)
    audio_clip = AudioFileClip(audio_path)
    
    # Set duration to match audio
    photo_clip = photo_clip.with_duration(audio_clip.duration)
    
    # Combine audio and video
    final_clip = photo_clip.with_audio(audio_clip)
    
    # Save the final video
    final_clip.write_videofile(output_path, fps=24, codec='libx264')

# Обработчик текстовых сообщений в состоянии ожидания медиа
@router.message(UserForm.media, F.text)
async def text_in_media_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send either a voice message or a circle video (not text)."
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
        logger.info(f"Удалено текстовое сообщение пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении текстового сообщения: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик фото в состоянии ожидания медиа
@router.message(UserForm.media, F.photo)
async def photo_in_media_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send either a voice message or a circle video (not a photo)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем фото пользователя
    try:
        await message.delete()
        logger.info(f"Удалено фото пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении фото: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик документов в состоянии ожидания медиа
@router.message(UserForm.media, F.document)
async def document_in_media_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send either a voice message or a circle video (not a document)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем документ пользователя
    try:
        await message.delete()
        logger.info(f"Удален документ пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении документа: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик стикеров в состоянии ожидания медиа
@router.message(UserForm.media, F.sticker)
async def sticker_in_media_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send either a voice message or a circle video (not a sticker)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем стикер пользователя
    try:
        await message.delete()
        logger.info(f"Удален стикер пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении стикера: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик анимаций в состоянии ожидания медиа
@router.message(UserForm.media, F.animation)
async def animation_in_media_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send either a voice message or a circle video (not an animation)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем анимацию пользователя
    try:
        await message.delete()
        logger.info(f"Удалена анимация пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении анимации: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик видео (не видеозаметок) в состоянии ожидания медиа
@router.message(UserForm.media, F.video)
async def video_in_media_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send either a voice message or a circle video (not a regular video)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем видео пользователя
    try:
        await message.delete()
        logger.info(f"Удалено видео пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении видео: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик голосовых сообщений в состоянии выбора совершеннолетия
@router.message(UserForm.is_adult, F.voice)
async def voice_in_adult_handler(message: types.Message, state: FSMContext):
    # Транскрибируем сообщение, но не используем результат на этом шаге
    await transcribe_voice_message(message, state)
    
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please confirm your age using the keyboard buttons (not a voice message)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем голосовое сообщение пользователя
    try:
        await message.delete()
        logger.info(f"Удалено голосовое сообщение пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении голосового сообщения: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик видеосообщений в состоянии выбора совершеннолетия
@router.message(UserForm.is_adult, F.video_note)
async def video_note_in_adult_handler(message: types.Message, state: FSMContext):
    # Транскрибируем видеосообщение, но не используем результат на этом шаге
    await transcribe_video_note(message, state)
    
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please confirm your age using the keyboard buttons (not a video message)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем видеосообщение пользователя
    try:
        await message.delete()
        logger.info(f"Удалено видеосообщение пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении видеосообщения: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик фото в состоянии выбора совершеннолетия
@router.message(UserForm.is_adult, F.photo)
async def photo_in_adult_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please use the buttons below to confirm your age (not a photo)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем фото пользователя
    try:
        await message.delete()
        logger.info(f"Удалено фото пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении фото: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик текстовых сообщений в состоянии выбора совершеннолетия
@router.message(UserForm.is_adult, F.text)
async def text_in_adult_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please use the buttons below to confirm your age."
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
        logger.info(f"Удалено текстовое сообщение пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении текстового сообщения: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик любых других сообщений в состоянии выбора совершеннолетия
@router.message(UserForm.is_adult)
async def other_message_in_adult_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please use the buttons below to confirm your age."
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
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик текстовых сообщений в состоянии ожидания фото
@router.message(UserForm.photo, F.text)
async def text_in_photo_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send a photo (not text)."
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
        logger.info(f"Удалено текстовое сообщение пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении текстового сообщения: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик голосовых сообщений в состоянии отправки фото
@router.message(UserForm.photo, F.voice)
async def voice_in_photo_handler(message: types.Message, state: FSMContext):
    # Транскрибируем сообщение, но не используем результат на этом шаге
    await transcribe_voice_message(message, state)
    
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send a photo to complete your profile (not a voice message)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем голосовое сообщение пользователя
    try:
        await message.delete()
        logger.info(f"Удалено голосовое сообщение пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении голосового сообщения: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик видеосообщений в состоянии отправки фото
@router.message(UserForm.photo, F.video_note)
async def video_note_in_photo_handler(message: types.Message, state: FSMContext):
    # Транскрибируем видеосообщение, но не используем результат на этом шаге
    await transcribe_video_note(message, state)
    
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send a photo to complete your profile (not a video message)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем видеосообщение пользователя
    try:
        await message.delete()
        logger.info(f"Удалено видеосообщение пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении видеосообщения: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик документов в состоянии ожидания фото
@router.message(UserForm.photo, F.document)
async def document_in_photo_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send a photo (not a document)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем документ пользователя
    try:
        await message.delete()
        logger.info(f"Удален документ пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении документа: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик стикеров в состоянии ожидания фото
@router.message(UserForm.photo, F.sticker)
async def sticker_in_photo_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send a photo (not a sticker)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем стикер пользователя
    try:
        await message.delete()
        logger.info(f"Удален стикер пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении стикера: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Обработчик видео в состоянии ожидания фото
@router.message(UserForm.photo, F.video)
async def video_in_photo_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send a photo (not a video)."
    )
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Удаляем видео пользователя
    try:
        await message.delete()
        logger.info(f"Удалено видео пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении видео: {e}")
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Общий обработчик для всех остальных типов сообщений в состоянии ожидания фото
@router.message(UserForm.photo)
async def any_message_in_photo_handler(message: types.Message, state: FSMContext):
    # Отправляем сообщение об ошибке
    error_message = await message.answer(
        "Please send a photo."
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
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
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

# Register echo handlers
def register_command_handlers(dp):
    dp.include_router(router)
