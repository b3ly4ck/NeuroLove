from aiogram import types, Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import asyncio
import os
from aiogram.types import PhotoSize
import logging
from PIL import Image
from db.users_db import SessionLocal, Message as DBMessage, User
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
    edit_profile = State()  # New state for editing profile

# Create the gender keyboard once at the module level
gender_keyboard = types.ReplyKeyboardMarkup(
    keyboard=[
        [types.KeyboardButton(text="Female")],
        [types.KeyboardButton(text="Male")],
        [types.KeyboardButton(text="HELICOPTER")]
    ],
    resize_keyboard=True,
    one_time_keyboard=True
)

# Create the profile completion keyboard
profile_completion_keyboard = types.ReplyKeyboardMarkup(
    keyboard=[
        [types.KeyboardButton(text="Edit Profile")],
        [types.KeyboardButton(text="Meet New People")]
    ],
    resize_keyboard=True,
    one_time_keyboard=True
)

# Create the edit profile keyboard
edit_profile_keyboard = types.ReplyKeyboardMarkup(
    keyboard=[
        [types.KeyboardButton(text="Edit Name")],
        [types.KeyboardButton(text="Edit Age")],
        [types.KeyboardButton(text="Edit Gender")],
        [types.KeyboardButton(text="Edit Media")]
    ],
    resize_keyboard=True,
    one_time_keyboard=True
)

@router.message(Command('start'))
async def start_command_handler(message: types.Message, state: FSMContext):
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Сохраняем команду пользователя
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()
    
    # Get user id and username and save to state
    user_id = message.from_user.id
    username = message.from_user.username
    await state.update_data(user_id=user_id)
    await state.update_data(username=username)

    # Output hello message
    sent_message = await message.answer(
        f"Welcome to NeuroLove, {username} 😍\n\nI'll help you find a partner or just friends 👫"
    )
    # Сохраняем ответ бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()

    # Prompt for age 
    await asyncio.sleep(2)
    sent_message = await message.answer('What is your age?')
    # Сохраняем вопрос про возраст
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
        
    await state.set_state(UserForm.age)

# Age prompt handler 
@router.message(UserForm.age)
async def age_handler(message: types.Message, state: FSMContext):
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

    if message.text.isdigit():
        age = int(message.text)
        if age < 18:
            sent_message = await message.answer("You're too young!")
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=sent_message.message_id
                )
                session.add(bot_message)
                session.commit()
            await state.clear()
        else:
            await state.update_data(age=age)
            await asyncio.sleep(2)
            sent_message = await message.answer(
                'Great! Now tell me your gender?', 
                reply_markup=gender_keyboard
            )
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=sent_message.message_id
                )
                session.add(bot_message)
                session.commit()
            await state.set_state(UserForm.gender)
    else:
        sent_message = await message.answer("Please enter a valid age (numbers only).")
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()

# Gender prompt handler 
@router.message(UserForm.gender)
async def gender_handler(message: types.Message, state: FSMContext):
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

    if message.text in ["Female", "Male", "HELICOPTER"]:
        await state.update_data(gender=message.text)
        await asyncio.sleep(2)
        sent_message = await message.answer(f"Got it! Finally, what is your name?")
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        await state.set_state(UserForm.name)
    else:
        sent_message = await message.answer(
            "Please select your gender:", 
            reply_markup=gender_keyboard
        )
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()

# Name prompt handler
@router.message(UserForm.name)
async def name_handler(message: types.Message, state: FSMContext):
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

    name = message.text.strip()
    
    if len(name) < 2:
        sent_message = await message.answer("Please enter a valid name (at least 2 characters)")
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        return 
    
    await state.update_data(name=name)
    await asyncio.sleep(2)
    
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
    await state.set_state(UserForm.media)

@router.message(UserForm.media)
async def media_handler(message: types.Message, state: FSMContext):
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

    if message.voice:
        # Используем существующий обработчик голосовых сообщений
        await handle_voice(message)
        await state.update_data(voice_file_id=message.voice.file_id)
        
        # Очищаем старые сообщения
        await clean_messages(message.bot, message.chat.id, message.message_id)
        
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
        await state.update_data(media_type="video_note", media_file_id=message.video_note.file_id)
        await show_completion(message, state, "video_note", message.video_note.file_id)
        return
    else:
        sent_message = await message.answer("Please send either a voice message or a circle video.")
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
            

@router.message(UserForm.photo, F.photo)
async def process_photo_and_create_video(message: types.Message, state: FSMContext):
    await handle_photo(message)
    
    # Создаем и отправляем видео
    user_id = message.from_user.id
    image_path = os.path.join(PICTURES_DIR, f"{user_id}.jpg")
    voice_path = os.path.join(VOICES_DIR, f"{user_id}.ogg")
    output_path = os.path.join(OUTPUT_DIR, f"video_{user_id}.mp4")
    
    success = await process_video(image_path, voice_path, output_path)
    if success:
        # Получаем данные пользователя
        data = await state.get_data()
        
        # Формируем сообщение с профилем
        confirmation_message = (
            "Thank you! Here's your complete profile:\n\n"
            f"👤 Name: {data.get('name')}\n"
            f"🎂 Age: {data.get('age')}\n"
            f"🚻 Gender: {data.get('gender')}\n\n"
        )
        
        # Отправляем сообщение с профилем
        profile_message = await message.answer(confirmation_message)
        
        # Отправляем видео
        video_message = await message.answer_video_note(
            video_note=FSInputFile(output_path),
            duration=10,
            length=640
        )
        
        # Сохраняем пользователя и сообщения в БД
        with SessionLocal() as session:
            # Сохраняем пользователя
            new_user = User(
                user_id=data['user_id'],
                username=data['username'],
                name=data['name'],
                age=data['age'],
                gender=data['gender'],
                video_file_id=video_message.video_note.file_id
            )
            session.add(new_user)
            
            # Сохраняем сообщение с профилем
            profile_msg_db = DBMessage(
                user_id=message.chat.id,
                message_id=profile_message.message_id
            )
            session.add(profile_msg_db)
            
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
                
        # Отправляем финальное сообщение с клавиатурой
        final_message = await message.answer(
            "Your profile is now complete! 🎉", 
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

async def show_completion(message: types.Message, state: FSMContext, file_type: str, file_id: str):
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    data = await state.get_data()
    
    # Сохраняем пользователя в базу данных
    with SessionLocal() as session:
        new_user = User(
            user_id=data['user_id'],
            username=data['username'],
            name=data['name'],
            age=data['age'],
            gender=data['gender'],
            video_file_id=file_id
        )
        session.add(new_user)
        session.commit()
    
    confirmation_message = (
        "Thank you! Here's your complete profile:\n\n"
        f"👤 Name: {data.get('name')}\n"
        f"🎂 Age: {data.get('age')}\n"
        f"🚻 Gender: {data.get('gender')}\n\n"
    )
    
    sent_message = await message.answer(confirmation_message)
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    video_message = await message.answer_video_note(file_id)
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=video_message.message_id
        )
        session.add(bot_message)
        session.commit()

    final_message = await message.answer(
        "Your profile is now complete! 🎉", 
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

# EDIT недоделан 

@router.message(F.text == "Edit Profile")
async def edit_profile_handler(message: types.Message, state: FSMContext):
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

    sent_message = await message.answer(
        "What would you like to edit?", 
        reply_markup=edit_profile_keyboard
    )
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    await state.set_state(UserForm.edit_profile)

def register_command_handlers(dp):
    dp.include_router(router)
    

       