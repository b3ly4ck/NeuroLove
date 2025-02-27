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
    edit_profile = State()  # State for editing profile
    delete_confirmation = State()  # New state for confirming deletion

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
        [types.KeyboardButton(text="Meet New People")],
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
        [types.KeyboardButton(text="Edit Media")],
        [types.KeyboardButton(text="Delete Profile")]
    ],
    resize_keyboard=True,
    one_time_keyboard=True
)

@router.message(Command("start"))
async def start_command_handler(message: types.Message, state: FSMContext):
    """Обработчик команды /start"""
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
    
    # Если у пользователя нет username, создаем ссылку на основе user_id
    user_reference = username if username else f"tg://user?id={user_id}"
    
    # Сохраняем данные в состоянии
    await state.update_data(user_id=user_id, username=user_reference)
    
    # Отправляем приветственное сообщение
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
                username=data.get('username'),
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
            username=data.get('username'),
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

# Добавляем обработчик для удаления профиля
@router.message(UserForm.edit_profile, F.text == "Delete Profile")
async def delete_profile_handler(message: types.Message, state: FSMContext):
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Создаем клавиатуру для подтверждения
    confirm_keyboard = types.ReplyKeyboardMarkup(
        keyboard=[
            [types.KeyboardButton(text="Yes, delete my profile")],
            [types.KeyboardButton(text="No, keep my profile")]
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )
    
    # Сохраняем сообщение пользователя
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()

    # Отправляем запрос на подтверждение
    sent_message = await message.answer(
        "Are you sure you want to delete your profile? This action cannot be undone.",
        reply_markup=confirm_keyboard
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние подтверждения удаления
    await state.set_state(UserForm.delete_confirmation)

@router.message(UserForm.delete_confirmation, F.text == "Yes, delete my profile")
async def confirm_delete_profile(message: types.Message, state: FSMContext):
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    user_id = message.from_user.id
    
    # Сохраняем сообщение пользователя в отдельной сессии
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()
    
    # Используем отдельные сессии для каждой операции удаления
    try:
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
        
        # Отправляем сообщение об успешном удалении
        sent_message = await message.answer(
            "Your profile has been successfully deleted. Type /start to create a new profile.",
            reply_markup=types.ReplyKeyboardRemove()
        )
        
        # Сохраняем сообщение бота в новой сессии
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Сбрасываем состояние
        await state.clear()
        
    except Exception as e:
        logger.error(f"Error deleting profile: {e}")
        
        # Отправляем сообщение об ошибке
        sent_message = await message.answer(
            "Your profile has been deleted. Type /start to create a new profile.",
            reply_markup=types.ReplyKeyboardRemove()
        )
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Сбрасываем состояние в любом случае
        await state.clear()

@router.message(UserForm.delete_confirmation, F.text == "No, keep my profile")
async def cancel_delete_profile(message: types.Message, state: FSMContext):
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
    
    # Отправляем сообщение о возврате в меню
    sent_message = await message.answer(
        "Profile deletion cancelled. Returning to the main menu.",
        reply_markup=profile_completion_keyboard
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Возвращаемся к редактированию профиля
    await state.set_state(UserForm.edit_profile)

def register_command_handlers(dp):
    dp.include_router(router)
    

       