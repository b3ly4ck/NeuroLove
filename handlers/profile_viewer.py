from aiogram import Router, types, F
from aiogram.fsm.context import FSMContext
from db.users_db import SessionLocal, User, Message as DBMessage, ViewedProfile, Like
from utils.message_cleaner import clean_messages
from handlers.shared import UserForm, profile_completion_keyboard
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

@router.callback_query(F.data == "meet_people")
async def view_profiles_callback(callback: types.CallbackQuery, state: FSMContext):
    # Очищаем старые сообщения
    await clean_messages(callback.bot, callback.message.chat.id, callback.message.message_id)
    
    # Получаем профили для просмотра
    profiles = await get_matching_profiles(callback.from_user.id)
    
    if not profiles:
        # Если профилей нет, отправляем новое сообщение
        sent_message = await callback.bot.send_message(
            callback.message.chat.id,
            "No more profiles to view today. Come back tomorrow!",
            reply_markup=profile_completion_keyboard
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
        
        # Устанавливаем состояние просмотра профилей
        await state.set_state(UserForm.viewing_profiles)
    
    # Отвечаем на callback
    await callback.answer()

@router.callback_query(UserForm.viewing_profiles, F.data == "like_profile")
async def like_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик лайка профиля через callback"""
    # Получаем данные из состояния
    data = await state.get_data()
    current_profile_id = data.get('current_profile_id')
    
    # Очищаем старые сообщения
    await clean_messages(callback.bot, callback.message.chat.id, callback.message.message_id)
    
    # Явно удаляем сообщение с клавиатурой
    try:
        await callback.message.delete()
    except Exception as e:
        logger.error(f"Error deleting message: {e}")
    
    if current_profile_id:
        # Сохраняем лайк в базе данных
        with SessionLocal() as session:
            try:
                # Проверяем, существует ли уже такой лайк
                existing_like = session.query(Like).filter(
                    Like.liker_id == callback.from_user.id,
                    Like.liked_id == current_profile_id
                ).first()
                
                if not existing_like:
                    # Создаем новый лайк
                    new_like = Like(
                        liker_id=callback.from_user.id,
                        liked_id=current_profile_id
                    )
                    session.add(new_like)
                    session.commit()
                    
                    # Проверяем взаимный лайк
                    mutual_like = session.query(Like).filter(
                        Like.liker_id == current_profile_id,
                        Like.liked_id == callback.from_user.id
                    ).first()
                    
                    if mutual_like:
                        # Получаем информацию о пользователях
                        liker_id = callback.from_user.id
                        liked_id = current_profile_id
                        
                        liker = session.query(User).filter(User.user_id == liker_id).first()
                        liked = session.query(User).filter(User.user_id == liked_id).first()
                        
                        # Функция для создания ссылки на пользователя
                        def get_user_link(user):
                            if user:
                                return f"[{user.name}](tg://user?id={user.user_id})"
                            return "Unknown user"
                        
                        liker_link = get_user_link(liker)
                        liked_link = get_user_link(liked)
                        
                        # Формируем сообщения для обоих пользователей
                        liker_message = f"🎉 *Match!* You and {liked_link} liked each other!"
                        liked_message = f"🎉 *Match!* You and {liker_link} liked each other!"
                        
                        # Отправляем уведомления обоим пользователям
                        await callback.bot.send_message(
                            liker_id, 
                            liker_message, 
                            parse_mode="Markdown"
                        )
                        await callback.bot.send_message(
                            liked_id, 
                            liked_message, 
                            parse_mode="Markdown"
                        )
            except Exception as e:
                logger.error(f"Error saving like: {e}")
                session.rollback()
    
    # Отправляем новое сообщение вместо редактирования старого
    sent_message = await callback.bot.send_message(
        callback.message.chat.id,
        "You liked this profile! Loading next profile..."
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=callback.message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Переходим к следующему профилю
    await view_profiles_callback(callback, state)

@router.callback_query(UserForm.viewing_profiles, F.data == "skip_profile")
async def skip_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик пропуска профиля через callback"""
    # Очищаем старые сообщения
    await clean_messages(callback.bot, callback.message.chat.id, callback.message.message_id)
    
    # Явно удаляем сообщение с клавиатурой
    try:
        await callback.message.delete()
    except Exception as e:
        logger.error(f"Error deleting message: {e}")
    
    # Отправляем новое сообщение вместо редактирования старого
    sent_message = await callback.bot.send_message(
        callback.message.chat.id,
        "Profile skipped. Loading next profile..."
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=callback.message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Переходим к следующему профилю
    await view_profiles_callback(callback, state)

@router.callback_query(UserForm.viewing_profiles, F.data == "back_to_menu")
async def back_to_menu_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик возврата в меню через callback"""
    # Очищаем старые сообщения
    await clean_messages(callback.bot, callback.message.chat.id, callback.message.message_id)
    
    # Явно удаляем сообщение с клавиатурой
    try:
        await callback.message.delete()
    except Exception as e:
        logger.error(f"Error deleting message: {e}")
    
    # Отправляем новое сообщение с меню
    sent_message = await callback.bot.send_message(
        callback.message.chat.id,
        "Main Menu", 
        reply_markup=profile_completion_keyboard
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
    """Обработчик возврата в меню"""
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
        reply_markup=profile_completion_keyboard
    )
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=menu_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние редактирования профиля
    await state.set_state(UserForm.edit_profile) 