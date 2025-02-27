from aiogram import Router, types, F
from aiogram.fsm.context import FSMContext
from db.users_db import SessionLocal, User, Message as DBMessage, ViewedProfile, Like
from utils.message_cleaner import clean_messages
from handlers.shared import UserForm, profile_completion_keyboard, main_menu_keyboard
import logging
import os
from aiogram.filters import Command

logger = logging.getLogger(__name__)
router = Router()

# Клавиатура для действий с профилем
profile_actions_keyboard = types.ReplyKeyboardMarkup(
    keyboard=[
        [types.KeyboardButton(text="Like"), types.KeyboardButton(text="Skip")],
        [types.KeyboardButton(text="Back to Menu")]
    ],
    resize_keyboard=True
)

async def get_matching_profiles(user_id: int, limit: int = 10):
    """Получает список подходящих профилей для пользователя (противоположного пола)"""
    with SessionLocal() as session:
        # Получаем пол текущего пользователя
        current_user = session.query(User).filter(User.user_id == user_id).first()
        if not current_user:
            return []
        
        # Определяем противоположный пол
        target_gender = "Female" if current_user.gender == "Male" else "Male"
        
        # Если пользователь выбрал HELICOPTER, показываем всех
        if current_user.gender == "HELICOPTER":
            target_gender = None
        
        # Базовый запрос - исключаем самого пользователя
        query = session.query(User).filter(
            User.user_id != user_id
        )
        
        # Подзапрос для получения ID уже просмотренных профилей
        viewed_subquery = session.query(ViewedProfile.viewed_id).filter(
            ViewedProfile.viewer_id == user_id
        ).subquery()
        
        query = query.filter(~User.user_id.in_(viewed_subquery))
        
        # Если нужен определенный пол, добавляем фильтр
        if target_gender:
            query = query.filter(User.gender == target_gender)
        
        # Получаем профили
        matching_profiles = query.limit(limit).all()
        
        return matching_profiles

async def mark_profile_as_viewed(viewer_id: int, viewed_id: int):
    """Отмечает профиль как просмотренный"""
    with SessionLocal() as session:
        existing = session.query(ViewedProfile).filter(
            ViewedProfile.viewer_id == viewer_id,
            ViewedProfile.viewed_id == viewed_id
        ).first()
        
        if not existing:
            new_view = ViewedProfile(
                viewer_id=viewer_id,
                viewed_id=viewed_id
            )
            session.add(new_view)
            session.commit()
            return True
        return False

async def add_like(liker_id: int, liked_id: int):
    """Добавляет лайк от одного пользователя другому"""
    with SessionLocal() as session:
        # Проверяем, существует ли уже такой лайк
        existing_like = session.query(Like).filter(
            Like.liker_id == liker_id,
            Like.liked_id == liked_id
        ).first()
        
        if not existing_like:
            # Создаем новый лайк
            new_like = Like(
                liker_id=liker_id,
                liked_id=liked_id
            )
            session.add(new_like)
            session.commit()
            
            # Проверяем взаимность (есть ли лайк в обратную сторону)
            mutual_like = session.query(Like).filter(
                Like.liker_id == liked_id,
                Like.liked_id == liker_id
            ).first()
            
            return bool(mutual_like)  # Возвращаем True, если лайк взаимный
        
        return False  # Если лайк уже существовал

@router.callback_query(F.data == "meet_people")
async def view_profiles_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик просмотра профилей через inline-кнопку"""
    # Удаляем сообщение с кнопками
    try:
        await callback.message.delete()
        logger.info(f"Удалено сообщение с кнопками: {callback.message.message_id}")
        
        # Получаем данные состояния
        data = await state.get_data()
        logger.info(f"Данные состояния пользователя при 'Meet New People': {data}")
        
        # Если есть ID видеосообщения бота, удаляем его
        if 'video_message_id' in data:
            video_message_id = data['video_message_id']
            logger.info(f"Найден ID видеосообщения бота в состоянии: {video_message_id}")
            
            try:
                await callback.bot.delete_message(
                    callback.message.chat.id,
                    video_message_id
                )
                logger.info(f"Успешно удалено видеосообщение бота с ID: {video_message_id}")
            except Exception as e:
                logger.error(f"Ошибка при удалении видеосообщения бота {video_message_id}: {e}")
            
            # Удаляем ID видеосообщения из состояния
            await state.update_data(video_message_id=None)
        
        # Если есть ID оригинального видеосообщения пользователя, удаляем его тоже
        if 'user_video_message_id' in data:
            user_video_id = data['user_video_message_id']
            logger.info(f"Найден ID оригинального видеосообщения пользователя: {user_video_id}")
            
            try:
                await callback.bot.delete_message(
                    callback.message.chat.id,
                    user_video_id
                )
                logger.info(f"Успешно удалено оригинальное видеосообщение пользователя с ID: {user_video_id}")
            except Exception as e:
                logger.error(f"Ошибка при удалении оригинального видеосообщения пользователя {user_video_id}: {e}")
            
            # Удаляем ID из состояния
            await state.update_data(user_video_message_id=None)
    except Exception as e:
        logger.error(f"Ошибка при удалении сообщения: {e}")
    
    # Получаем подходящие профили
    profiles = await get_matching_profiles(callback.from_user.id)
    
    if not profiles:
        # Если нет подходящих профилей, отправляем сообщение
        no_profiles_message = await callback.bot.send_message(
            callback.message.chat.id,
            "No matching profiles found. Please try again later.",
            reply_markup=main_menu_keyboard
        )
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=no_profiles_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Устанавливаем состояние редактирования профиля
        await state.set_state(UserForm.edit_profile)
    else:
        # Берем первый профиль из списка
        profile = profiles[0]
        
        # Сохраняем ID текущего профиля в состоянии
        await state.update_data(current_profile_id=profile.user_id)
        
        # Отмечаем профиль как просмотренный
        await mark_profile_as_viewed(callback.from_user.id, profile.user_id)
        
        # Отправляем новое сообщение с информацией о профиле
        profile_message = await callback.bot.send_message(
            callback.message.chat.id,
            f"Name: {profile.name}\nAge: {profile.age}\nGender: {profile.gender}",
            reply_markup=main_menu_keyboard
        )
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=profile_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Отправляем видео-кружок
        if profile.video_file_id:
            video_message = await callback.bot.send_video_note(
                callback.message.chat.id,
                profile.video_file_id
            )
            
            # Сохраняем сообщение с видео
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=callback.message.chat.id,
                    message_id=video_message.message_id
                )
                session.add(bot_message)
                session.commit()
        
        # Создаем клавиатуру для действий с профилем (inline кнопки)
        profile_actions_keyboard = types.InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    types.InlineKeyboardButton(text="Like", callback_data="like_profile"),
                    types.InlineKeyboardButton(text="Skip", callback_data="skip_profile")
                ],
                [types.InlineKeyboardButton(text="Back to Menu", callback_data="back_to_menu")]
            ]
        )
        
        # Отправляем сообщение с действиями
        action_message = await callback.bot.send_message(
            callback.message.chat.id,
            "What do you think about this profile?",
            reply_markup=profile_actions_keyboard
        )
        
        # Сохраняем сообщение с действиями
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=action_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Устанавливаем состояние просмотра профилей
        await state.set_state(UserForm.viewing_profiles)
    
    # Отвечаем на callback
    await callback.answer()

@router.callback_query(F.data.in_(["like_profile", "skip_profile"]))
async def profile_action_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик действий с профилем (лайк/скип)"""
    # Получаем данные из состояния
    data = await state.get_data()
    current_profile_id = data.get("current_profile_id")
    
    # Если это лайк, сохраняем его
    if callback.data == "like_profile":
        is_mutual = await add_like(callback.from_user.id, current_profile_id)
        if is_mutual:
            await callback.answer("It's a match! You both liked each other! 💕")
        else:
            await callback.answer("You liked this profile!")
    else:
        await callback.answer("You skipped this profile")
    
    # Сначала удаляем текущее сообщение с инструкцией и кнопками
    try:
        await callback.message.delete()
        logger.info(f"Удалено сообщение с инструкцией и кнопками: {callback.message.message_id}")
        
        # Удаляем запись из базы данных
        with SessionLocal() as session:
            session.query(DBMessage).filter(
                DBMessage.user_id == callback.message.chat.id,
                DBMessage.message_id == callback.message.message_id
            ).delete()
            session.commit()
    except Exception as e:
        logger.error(f"Ошибка при удалении сообщения с инструкцией: {e}")
    
    # Затем очищаем остальные сообщения
    await clean_messages(callback.bot, callback.message.chat.id, None)
    
    # Получаем следующий профиль
    profiles = await get_matching_profiles(callback.from_user.id)
    
    if not profiles:
        # Если профилей больше нет, отправляем сообщение и возвращаем основную клавиатуру
        sent_message = await callback.bot.send_message(
            callback.message.chat.id,
            "No more profiles to view today. Come back tomorrow!",
            reply_markup=main_menu_keyboard  # Возвращаем основную клавиатуру
        )
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Устанавливаем состояние редактирования профиля
        await state.set_state(UserForm.edit_profile)
    else:
        # Берем первый профиль из списка
        profile = profiles[0]
        
        # Сохраняем ID текущего профиля в состоянии
        await state.update_data(current_profile_id=profile.user_id)
        
        # Отмечаем профиль как просмотренный
        await mark_profile_as_viewed(callback.from_user.id, profile.user_id)
        
        # Отправляем новое сообщение с информацией о профиле
        profile_message = await callback.bot.send_message(
            callback.message.chat.id,
            f"Name: {profile.name}\nAge: {profile.age}\nGender: {profile.gender}"
        )
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=profile_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Отправляем видео-кружок
        if profile.video_file_id:
            video_message = await callback.bot.send_video_note(
                callback.message.chat.id,
                profile.video_file_id
            )
            
            # Сохраняем сообщение с видео
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=callback.message.chat.id,
                    message_id=video_message.message_id
                )
                session.add(bot_message)
                session.commit()
        
        # Создаем клавиатуру для действий с профилем
        profile_actions_keyboard = types.InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    types.InlineKeyboardButton(text="Like", callback_data="like_profile"),
                    types.InlineKeyboardButton(text="Skip", callback_data="skip_profile")
                ],
                [types.InlineKeyboardButton(text="Back to Menu", callback_data="back_to_menu")]
            ]
        )
        
        # Отправляем сообщение с действиями
        action_message = await callback.bot.send_message(
            callback.message.chat.id,
            "What do you think about this profile?",
            reply_markup=profile_actions_keyboard
        )
        
        # Сохраняем сообщение с действиями
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=action_message.message_id
            )
            session.add(bot_message)
            session.commit()

@router.callback_query(F.data == "back_to_menu")
async def back_to_menu_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик возврата в меню через callback"""
    # Очищаем старые сообщения
    await clean_messages(callback.bot, callback.message.chat.id, callback.message.message_id)
    
    # Явно удаляем сообщение с клавиатурой
    try:
        await callback.message.delete()
    except Exception as e:
        logger.error(f"Error deleting message: {e}")
    
    # Отправляем новое сообщение с меню и возвращаем клавиатуру
    sent_message = await callback.bot.send_message(
        callback.message.chat.id,
        "Main Menu", 
        reply_markup=main_menu_keyboard  # Возвращаем клавиатуру с обычными кнопками
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=callback.message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние редактирования профиля
    await state.set_state(UserForm.edit_profile)
    
    # Отвечаем на callback
    await callback.answer()

@router.message(UserForm.viewing_profiles, F.text == "Back to Menu")
async def back_to_menu_handler(message: types.Message, state: FSMContext):
    """Обработчик возврата в меню через обычную кнопку"""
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
    
    # Отправляем сообщение с основным меню
    menu_message = await message.answer(
        "Main Menu", 
        reply_markup=main_menu_keyboard
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=menu_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние редактирования профиля
    await state.set_state(UserForm.edit_profile)

@router.message(UserForm.edit_profile, F.text == "Meet New People")
async def view_profiles_handler(message: types.Message, state: FSMContext):
    """Обработчик просмотра профилей через обычную кнопку"""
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
    
    # Получаем профили для просмотра
    profiles = await get_matching_profiles(message.from_user.id)
    
    if not profiles:
        # Если профилей нет, отправляем сообщение и возвращаем основную клавиатуру
        sent_message = await message.answer(
            "No more profiles to view today. Come back tomorrow!",
            reply_markup=main_menu_keyboard  # Возвращаем основную клавиатуру
        )
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
    else:
        # Берем первый профиль из списка
        profile = profiles[0]
        
        # Сохраняем ID текущего профиля в состоянии
        await state.update_data(current_profile_id=profile.user_id)
        
        # Отмечаем профиль как просмотренный
        await mark_profile_as_viewed(message.from_user.id, profile.user_id)
        
        # Создаем клавиатуру для скрытия кнопок (пустая клавиатура)
        remove_keyboard = types.ReplyKeyboardRemove()
        
        # Отправляем новое сообщение с информацией о профиле (скрываем клавиатуру)
        profile_message = await message.answer(
            f"Name: {profile.name}\nAge: {profile.age}\nGender: {profile.gender}",
            reply_markup=remove_keyboard  # Скрываем клавиатуру
        )
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=profile_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Отправляем видео-кружок
        if profile.video_file_id:
            video_message = await message.answer_video_note(
                profile.video_file_id
            )
            
            # Сохраняем сообщение с видео
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=video_message.message_id
                )
                session.add(bot_message)
                session.commit()
        
        # Создаем клавиатуру для действий с профилем (inline кнопки)
        profile_actions_keyboard = types.InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    types.InlineKeyboardButton(text="Like", callback_data="like_profile"),
                    types.InlineKeyboardButton(text="Skip", callback_data="skip_profile")
                ],
                [types.InlineKeyboardButton(text="Back to Menu", callback_data="back_to_menu")]
            ]
        )
        
        # Отправляем сообщение с действиями
        action_message = await message.answer(
            "What do you think about this profile?",
            reply_markup=profile_actions_keyboard
        )
        
        # Сохраняем сообщение с действиями
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=action_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Устанавливаем состояние просмотра профилей
        await state.set_state(UserForm.viewing_profiles)

@router.message(UserForm.edit_profile, F.text == "View My Profile")
async def view_own_profile(message: types.Message, state: FSMContext):
    """Обработчик просмотра собственного профиля"""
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
        
        # Получаем данные профиля пользователя
        user = session.query(User).filter(User.user_id == message.from_user.id).first()
        
        if not user:
            # Если профиль не найден
            profile_message = await message.answer(
                "Profile not found. Please create a profile first.",
                reply_markup=main_menu_keyboard
            )
            
            # Сохраняем сообщение бота
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=profile_message.message_id
            )
            session.add(bot_message)
            session.commit()
            return
        
        # Создаем клавиатуру для скрытия кнопок (пустая клавиатура)
        remove_keyboard = types.ReplyKeyboardRemove()
        
        # Отправляем видео-кружок профиля (скрываем клавиатуру)
        if user.video_file_id:
            video_message = await message.answer_video_note(
                user.video_file_id,
                reply_markup=remove_keyboard  # Скрываем клавиатуру
            )
            
            # Сохраняем сообщение с видео
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=video_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Создаем клавиатуру для действий с собственным профилем (inline кнопки)
        profile_actions_keyboard = types.InlineKeyboardMarkup(
            inline_keyboard=[
                [types.InlineKeyboardButton(text="Delete Profile", callback_data="delete_profile")],
                [types.InlineKeyboardButton(text="Back to Menu", callback_data="back_to_menu")]
            ]
        )
        
        # Отправляем информацию о профиле
        profile_info_message = await message.answer(
            f"👤 Your Profile:\nName: {user.name}\nAge: {user.age}\nGender: {user.gender}",
            reply_markup=profile_actions_keyboard
        )
        
        # Сохраняем сообщение с информацией
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=profile_info_message.message_id
        )
        session.add(bot_message)
        session.commit()

@router.message(F.text == "Delete Profile")
async def delete_profile_handler(message: types.Message, state: FSMContext):
    """Обработчик удаления профиля через обычную кнопку"""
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
    
    # Создаем клавиатуру для подтверждения
    confirm_keyboard = types.ReplyKeyboardMarkup(
        keyboard=[
            [types.KeyboardButton(text="Yes, delete my profile")],
            [types.KeyboardButton(text="No, keep my profile")]
        ],
        resize_keyboard=True
    )
    
    # Отправляем сообщение с подтверждением
    confirm_message = await message.answer(
        "Are you sure you want to delete your profile? This action cannot be undone.",
        reply_markup=confirm_keyboard
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=confirm_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние подтверждения удаления
    await state.set_state(UserForm.delete_confirmation)

@router.message(UserForm.delete_confirmation, F.text == "Yes, delete my profile")
async def confirm_delete_profile_handler(message: types.Message, state: FSMContext):
    """Обработчик подтверждения удаления профиля"""
    user_id = message.from_user.id
    
    try:
        # Очищаем старые сообщения перед удалением профиля
        await clean_messages(message.bot, message.chat.id, message.message_id)
        
        # Сохраняем текущее сообщение пользователя
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=message.chat.id,
                message_id=message.message_id
            )
            session.add(new_message)
            session.commit()
        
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
            "Your profile has been successfully deleted. Type /start to create a new profile."
        )
        
        # Сбрасываем состояние
        await state.clear()
        
    except Exception as e:
        logger.error(f"Error deleting profile: {e}")
        
        # Отправляем сообщение об ошибке
        sent_message = await message.answer(
            "Your profile has been deleted. Type /start to create a new profile."
        )
        
        # Сбрасываем состояние в любом случае
        await state.clear()

@router.message(UserForm.delete_confirmation, F.text == "No, keep my profile")
async def cancel_delete_profile_handler(message: types.Message, state: FSMContext):
    """Обработчик отмены удаления профиля"""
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
    menu_message = await message.answer(
        "Profile deletion cancelled. Returning to the main menu.",
        reply_markup=main_menu_keyboard
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=menu_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Возвращаемся к редактированию профиля
    await state.set_state(UserForm.edit_profile)

@router.callback_query(F.data == "view_profile")
async def view_own_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик просмотра собственного профиля через inline-кнопку"""
    # Удаляем сообщение с кнопками
    try:
        await callback.message.delete()
        
        # Получаем данные состояния
        data = await state.get_data()
        
        # Если есть ID видеосообщения бота, удаляем его
        if 'video_message_id' in data:
            video_message_id = data['video_message_id']
            logger.info(f"Найден ID видеосообщения бота в состоянии: {video_message_id}")
            
            try:
                await callback.bot.delete_message(
                    callback.message.chat.id,
                    video_message_id
                )
                logger.info(f"Успешно удалено видеосообщение бота с ID: {video_message_id}")
            except Exception as e:
                logger.error(f"Ошибка при удалении видеосообщения бота {video_message_id}: {e}")
            
            # Удаляем ID видеосообщения из состояния
            await state.update_data(video_message_id=None)
        
        # Если есть ID оригинального видеосообщения пользователя, удаляем его тоже
        if 'user_video_message_id' in data:
            user_video_id = data['user_video_message_id']
            logger.info(f"Найден ID оригинального видеосообщения пользователя: {user_video_id}")
            
            try:
                await callback.bot.delete_message(
                    callback.message.chat.id,
                    user_video_id
                )
                logger.info(f"Успешно удалено оригинальное видеосообщение пользователя с ID: {user_video_id}")
            except Exception as e:
                logger.error(f"Ошибка при удалении оригинального видеосообщения пользователя {user_video_id}: {e}")
            
            # Удаляем ID из состояния
            await state.update_data(user_video_message_id=None)
    except Exception as e:
        logger.error(f"Ошибка при удалении сообщения: {e}")
    
    # Получаем данные пользователя
    with SessionLocal() as session:
        user = session.query(User).filter(User.user_id == callback.from_user.id).first()
        
        if not user:
            # Если пользователь не найден, отправляем сообщение об ошибке
            sent_message = await callback.bot.send_message(
                callback.message.chat.id,
                "Profile not found. Please create a new profile with /start command.",
                reply_markup=types.ReplyKeyboardRemove()
            )
            
            # Сохраняем сообщение бота
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
            
            # Сбрасываем состояние
            await state.clear()
            return
        
        # 1. Сначала отправляем видео-кружок профиля
        if user.video_file_id:
            video_message = await callback.bot.send_video_note(
                callback.message.chat.id,
                user.video_file_id
            )
            
            # Сохраняем сообщение с видео
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=video_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # 2. Затем отправляем информацию о профиле
        profile_message = await callback.bot.send_message(
            callback.message.chat.id,
            f"👤 Your Profile:\nName: {user.name}\nAge: {user.age}\nGender: {user.gender}",
            reply_markup=main_menu_keyboard  # Возвращаем основную клавиатуру
        )
        
        # Сохраняем сообщение бота
        bot_message = DBMessage(
            user_id=callback.message.chat.id,
            message_id=profile_message.message_id
        )
        session.add(bot_message)
        session.commit()
        
        # 3. Создаем клавиатуру только с двумя опциями: удалить профиль или вернуться в меню
        profile_actions_keyboard = types.InlineKeyboardMarkup(
            inline_keyboard=[
                [types.InlineKeyboardButton(text="Delete Profile", callback_data="delete_profile")],
                [types.InlineKeyboardButton(text="Back to Menu", callback_data="back_to_menu")]
            ]
        )
        
        # 4. Отправляем сообщение с действиями
        action_message = await callback.bot.send_message(
            callback.message.chat.id,
            "What would you like to do with your profile?",
            reply_markup=profile_actions_keyboard
        )
        
        # Сохраняем сообщение с действиями
        bot_message = DBMessage(
            user_id=callback.message.chat.id,
            message_id=action_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние редактирования профиля
    await state.set_state(UserForm.edit_profile)
    
    # Отвечаем на callback
    await callback.answer() 