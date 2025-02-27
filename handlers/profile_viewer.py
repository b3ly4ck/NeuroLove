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

@router.message(F.text == "Meet New People")
async def view_profiles_handler(message: types.Message, state: FSMContext):
    """Обработчик просмотра профилей"""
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
        # Если профилей нет, отправляем сообщение
        sent_message = await message.answer(
            "No more profiles to view today. Come back tomorrow!",
            reply_markup=profile_completion_keyboard
        )
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Устанавливаем состояние редактирования профиля
        await state.set_state(UserForm.edit_profile)
        return
    
    # Берем первый профиль из списка
    profile = profiles[0]
    
    # Сохраняем ID текущего профиля в состоянии
    await state.update_data(current_profile_id=profile.user_id)
    
    # Отмечаем профиль как просмотренный
    await mark_profile_as_viewed(message.from_user.id, profile.user_id)
    
    # Отправляем информацию о профиле
    profile_text = f"Name: {profile.name}\nAge: {profile.age}\nGender: {profile.gender}"
    
    # Отправляем видео-кружок
    if profile.video_file_id:
        video_message = await message.answer_video_note(profile.video_file_id)
    
    # Отправляем текстовую информацию
    text_message = await message.answer(profile_text)
    
    # Отправляем сообщение с действиями
    action_message = await message.answer(
        "What do you think about this profile?",
        reply_markup=profile_actions_keyboard
    )
    
    # Сохраняем сообщения в БД
    with SessionLocal() as session:
        for msg in [text_message, action_message]:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=msg.message_id
            )
            session.add(bot_message)
        if profile.video_file_id:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=video_message.message_id
            )
            session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние просмотра профилей
    await state.set_state(UserForm.viewing_profiles)

@router.message(UserForm.viewing_profiles, F.text == "Like")
async def like_profile_handler(message: types.Message, state: FSMContext):
    """Обработчик лайка профиля"""
    data = await state.get_data()
    liker_id = message.from_user.id
    liked_id = data.get("current_profile_id")
    
    if not liked_id:
        return
        
    with SessionLocal() as session:
        # Сохраняем лайк
        new_like = Like(
            liker_id=liker_id,
            liked_id=liked_id
        )
        try:
            session.add(new_like)
            session.commit()
            
            # Проверяем взаимный лайк
            mutual_like = session.query(Like).filter(
                Like.liker_id == liked_id,
                Like.liked_id == liker_id
            ).first()
            
            if mutual_like:
                # Получаем информацию о пользователях для уведомлений
                liker = session.query(User).filter(User.user_id == liker_id).first()
                liked = session.query(User).filter(User.user_id == liked_id).first()
                
                # Формируем ссылки на пользователей
                def get_user_link(user: User) -> str:
                    if user.username:
                        return f"@{user.username}"
                    else:
                        return f"[{user.name}](tg://user?id={user.user_id})"
                
                liker_link = get_user_link(liker)
                liked_link = get_user_link(liked)
                
                # Формируем сообщения для обоих пользователей
                liker_message = f"🎉 *Match!* You and {liked_link} liked each other!"
                liked_message = f"🎉 *Match!* You and {liker_link} liked each other!"
                
                # Отправляем уведомления обоим пользователям
                await message.bot.send_message(
                    liker_id, 
                    liker_message, 
                    parse_mode="Markdown"
                )
                await message.bot.send_message(
                    liked_id, 
                    liked_message, 
                    parse_mode="Markdown"
                )
                
                # Сохраняем сообщения в БД
                for msg_id in [liker_id, liked_id]:
                    bot_message = DBMessage(
                        user_id=msg_id,
                        message_id=message.message_id
                    )
                    session.add(bot_message)
                session.commit()
        except Exception as e:
            logger.error(f"Error saving like: {e}")
            session.rollback()
    
    # Сразу переходим к следующему профилю без сообщения о лайке
    await view_profiles_handler(message, state)

@router.message(UserForm.viewing_profiles, F.text == "Skip")
async def skip_profile_handler(message: types.Message, state: FSMContext):
    """Обработчик пропуска профиля"""
    # Сохраняем сообщение пользователя
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()
    
    # Переходим к следующему профилю
    await view_profiles_handler(message, state)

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