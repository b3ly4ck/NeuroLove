from aiogram import Router, types, F
from aiogram.fsm.context import FSMContext
from db.users_db import SessionLocal, User, Message as DBMessage, ActiveUser, ActiveMatch, MatchHistory, UserRating
from utils.message_cleaner import clean_messages
from handlers.shared import UserForm, profile_completion_keyboard, main_menu_keyboard, search_mode_keyboard
from bot import TOKEN, logger
import logging
import os
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
import asyncio
import random
from sqlalchemy import func
import traceback
import datetime
from asyncio import Semaphore
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.state import State, StatesGroup
from db.users_db import get_user, get_random_profile, get_user_by_id
from utils.bot_responses import (
    PROFILE_VIEW_OWN,
    PROFILE_VIEW_ACTIONS,
    PROFILE_VIEW_NO_MATCHES,
    PROFILE_VIEW_NO_MORE,
    PROFILE_VIEW_QUESTION,
    BUTTON_SKIP,
    BUTTON_DELETE_PROFILE,
    BUTTON_BACK_TO_MENU,
    BUTTON_VIEW_PROFILES,
    BUTTON_EDIT_PROFILE,
    BUTTON_CHAT,
    BUTTON_END_COMMUNICATION,
    RATING_MESSAGE,
    RATING_MESSAGE_MATCHED,
    ERROR_NO_USERNAME,
    ERROR_GENERAL,
    PROFILE_INFO,
    COMMUNICATION_ENDED,
    COMMUNICATION_ENDED_PARTNER,
    COMMUNICATION_ENDED_ERROR,
    MATCH_FOUND,
    MATCH_FOUND_PARTNER,
    MENU_ACTION_MESSAGE,
    INTEREST_SEARCH_MESSAGE,
    INTEREST_SEARCH_WAITING_MESSAGE,
    RATING_END_INITIATOR,
    RATING_END_PARTNER,
    RATING_THANK_YOU
)
from handlers.default import escape_md
from typing import Optional
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)
router = Router()

# Глобальный семафор для контроля количества одновременных матчингов
MATCH_SEMAPHORE = Semaphore(4)  # Ограничение в 4 потока (по числу ядер процессора)

# Клавиатуры для рейтинга собеседника
# Функция для создания клавиатуры рейтинга с разными ID пользователей
heart_id = "\U0001FA77"
def create_rating_keyboard(user_id: int, rated_user_id: int) -> InlineKeyboardMarkup:
    """Создает клавиатуру для оценки собеседника"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⭐ 1", callback_data=f"rate_{user_id}_{rated_user_id}_1"),
                InlineKeyboardButton(text="⭐ 2", callback_data=f"rate_{user_id}_{rated_user_id}_2"),
                InlineKeyboardButton(text="⭐ 3", callback_data=f"rate_{user_id}_{rated_user_id}_3"),
                InlineKeyboardButton(text="⭐ 4", callback_data=f"rate_{user_id}_{rated_user_id}_4"),
                InlineKeyboardButton(text="⭐ 5", callback_data=f"rate_{user_id}_{rated_user_id}_5")
            ]
        ]
    )

# Клавиатура для действий с профилем
profile_actions_keyboard = types.InlineKeyboardMarkup(
    inline_keyboard=[
        [types.InlineKeyboardButton(text="Skip", callback_data="skip_profile")],
        [types.InlineKeyboardButton(text="Back to Menu", callback_data="back_to_menu")]
    ]
)

async def delete_match_notification_after_delay(
    bot, 
    liker_id, liker_message_id, liked_video_message_id,
    liked_id, liked_message_id, liker_video_message_id,
    delay_seconds
):
    """Удаляет уведомления о взаимном лайке и видеосообщения после указанной задержки"""
    try:
        # Ждем указанное количество секунд
        await asyncio.sleep(delay_seconds)
        
        # Удаляем текстовое сообщение у лайкера
        try:
            if liker_message_id:
                await bot.delete_message(liker_id, liker_message_id)
                logger.info(f"Удалено текстовое уведомление о взаимном лайке у пользователя {liker_id}")
                
                # Удаляем запись из БД
                with SessionLocal() as session:
                    session.query(DBMessage).filter(
                        DBMessage.user_id == liker_id,
                        DBMessage.message_id == liker_message_id
                    ).delete()
                    session.commit()
        except Exception as e:
            logger.error(f"Ошибка при удалении текстового уведомления у лайкера {liker_id}: {e}")
        
        # Удаляем видеосообщение у лайкера
        try:
            if liked_video_message_id:
                await bot.delete_message(liker_id, liked_video_message_id)
                logger.info(f"Удалено видеосообщение у пользователя {liker_id}")
                
                # Удаляем запись из БД
                with SessionLocal() as session:
                    session.query(DBMessage).filter(
                        DBMessage.user_id == liker_id,
                        DBMessage.message_id == liked_video_message_id
                    ).delete()
                    session.commit()
        except Exception as e:
            logger.error(f"Ошибка при удалении видеосообщения у лайкера {liker_id}: {e}")
        
        # Удаляем текстовое сообщение у лайкнутого пользователя
        try:
            if liked_message_id:
                await bot.delete_message(liked_id, liked_message_id)
                logger.info(f"Удалено текстовое уведомление о взаимном лайке у пользователя {liked_id}")
                
                # Удаляем запись из БД
                with SessionLocal() as session:
                    session.query(DBMessage).filter(
                        DBMessage.user_id == liked_id,
                        DBMessage.message_id == liked_message_id
                    ).delete()
                    session.commit()
        except Exception as e:
            logger.error(f"Ошибка при удалении текстового уведомления у лайкнутого пользователя {liked_id}: {e}")
        
        # Удаляем видеосообщение у лайкнутого пользователя
        try:
            if liker_video_message_id:
                await bot.delete_message(liked_id, liker_video_message_id)
                logger.info(f"Удалено видеосообщение у пользователя {liked_id}")
                
                # Удаляем запись из БД
                with SessionLocal() as session:
                    session.query(DBMessage).filter(
                        DBMessage.user_id == liked_id,
                        DBMessage.message_id == liker_video_message_id
                    ).delete()
                    session.commit()
        except Exception as e:
            logger.error(f"Ошибка при удалении видеосообщения у лайкнутого пользователя {liked_id}: {e}")
            
    except Exception as e:
        logger.error(f"Ошибка в функции удаления уведомлений о взаимном лайке: {e}")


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
        text=escape_md(MENU_ACTION_MESSAGE, ignore_chars="*_"),
        reply_markup=main_menu_keyboard,
        parse_mode='MarkdownV2'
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
    """Обработчик текстовой команды возврата в меню"""
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Отправляем новое сообщение с меню
    sent_message = await message.answer(
        text=escape_md(MENU_ACTION_MESSAGE, ignore_chars="*_"),
        reply_markup=main_menu_keyboard,
        parse_mode='MarkdownV2'
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние редактирования профиля
    await state.set_state(UserForm.edit_profile)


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
        
        # Получаем рейтинг пользователя
        user_rating = await get_user_rating(message.from_user.id)
        rating_stars = "⭐" * int(user_rating) if user_rating > 0 else "No ratings yet"
        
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
            escape_md(PROFILE_VIEW_OWN.format(user.name, user.gender), ignore_chars="*_"),
            reply_markup=profile_actions_keyboard, parse_mode="MarkdownV2"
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
        
        # 2. Удаляем сообщения пользователя
        with SessionLocal() as session:
            session.query(DBMessage).filter(DBMessage.user_id == user_id).delete()
            session.commit()
            
        # 3.5 Удаляем эмбединги пользователя
        try:
            from utils.embeddings import get_embedding_manager
            embedding_manager = get_embedding_manager()
            result = embedding_manager.delete_user_embedding(user_id)
            logger.info(f"[ЭМБЕДИНГ] Удаление эмбединга для пользователя {user_id}: {'успешно' if result else 'не найден'}")
        except Exception as e:
            logger.error(f"[ЭМБЕДИНГ] Ошибка при удалении эмбединга: {e}")
            
        # 3.6 Удаляем транскрипции пользователя
        try:
            from utils.speech_utils import delete_user_transcriptions
            result = delete_user_transcriptions(user_id)
            logger.info(f"[ТРАНСКРИПЦИЯ] Удаление транскрипций для пользователя {user_id}: {'успешно' if result else 'ошибка'}")
        except Exception as e:
            logger.error(f"[ТРАНСКРИПЦИЯ] Ошибка при удалении транскрипций: {e}")
        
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
                logger.info(f"Удалено видеосообщение бота: {video_message_id}")
                
                # Удаляем запись из БД
                with SessionLocal() as session:
                    session.query(DBMessage).filter(
                        DBMessage.user_id == callback.message.chat.id,
                        DBMessage.message_id == video_message_id
                    ).delete()
                    session.commit()
                    logger.info(f"Удалена запись о видеосообщении из БД: {video_message_id}")
            except Exception as e:
                logger.error(f"Ошибка при удалении видеосообщения бота: {e}")
        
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
        
        # Получаем рейтинг пользователя
        user_rating = await get_user_rating(callback.from_user.id)
        rating_stars = "⭐" * int(user_rating) if user_rating > 0 else "No ratings yet"
        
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
            f"👤 Your Profile:\nName: {user.name}\nGender: {user.gender}",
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

@router.message(UserForm.edit_profile, F.text == "Match by Interests")
async def find_match_by_interests_handler(message: types.Message, state: FSMContext):
    """Обработчик кнопки поиска матча по интересам"""
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Активируем режим поиска для пользователя с типом "interests"
    activated = await activate_search_mode(message.from_user.id, "interests")
    if not activated:
        sent_message = await message.answer(
            "Error activating search mode. Please try again.",
            reply_markup=main_menu_keyboard
        )
        
        # Сохраняем сообщение об ошибке
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        return
    
    # Отправляем сообщение о начале поиска
    search_message = await message.answer(
        text=escape_md(INTEREST_SEARCH_MESSAGE, ignore_chars="*_"),
        reply_markup=search_mode_keyboard,
        parse_mode='MarkdownV2'
    )
    
    # Сохраняем сообщение о поиске
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=search_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Ищем матч используя новую функцию match_by_interests
    matched_id = await match_by_interests(message.from_user.id)
    
    if not matched_id:
        # Создаем inline клавиатуру для отмены поиска
        cancel_search_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="Cancel Search", callback_data="cancel_search")]
            ]
        )
        
        # Если матч не найден, отправляем сообщение об ожидании
        waiting_message = await message.answer(
            text=escape_md(INTEREST_SEARCH_WAITING_MESSAGE, ignore_chars="*_"),
            parse_mode='MarkdownV2',
            reply_markup=cancel_search_keyboard
        )
        
        # Сохраняем сообщение об ожидании
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=waiting_message.message_id
            )
            session.add(bot_message)
            session.commit()
    else:
        # Если матч найден, создаем его
        match_created = await create_instant_match(message.from_user.id, matched_id)
        
        if not match_created:
            # Если не удалось создать матч, отправляем сообщение об ошибке
            error_message = await message.answer(
                "Error creating match. Please try again.",
                reply_markup=main_menu_keyboard
            )
            
            # Сохраняем сообщение об ошибке
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=error_message.message_id
                )
                session.add(bot_message)
                session.commit()
                
            # Деактивируем режим поиска
            await deactivate_search_mode(message.from_user.id)

@router.callback_query(F.data == "cancel_search")
async def cancel_search_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик кнопки отмены поиска"""
    # Деактивируем режим поиска
    await deactivate_search_mode(callback.from_user.id)
    
    # Удаляем сообщение с кнопкой отмены поиска
    await callback.message.delete()
    
    # Отправляем сообщение о возврате в главное меню
    menu_message = await callback.message.answer(
        text=escape_md(MENU_ACTION_MESSAGE, ignore_chars="*_"),
        reply_markup=main_menu_keyboard,
        parse_mode='MarkdownV2'
    )
    
    # Сохраняем сообщение
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=callback.message.chat.id,
            message_id=menu_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Отвечаем на callback
    await callback.answer()
    
    # Возвращаемся в состояние редактирования профиля
    await state.set_state(UserForm.edit_profile)

@router.message(F.text == "✨ Cancel Search")
async def cancel_search_text_handler(message: types.Message, state: FSMContext):
    """Обработчик текстовой кнопки отмены поиска"""
    # Деактивируем режим поиска
    await deactivate_search_mode(message.from_user.id)
    
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Отправляем сообщение о возврате в главное меню
    menu_message = await message.answer(
        text=escape_md(MENU_ACTION_MESSAGE, ignore_chars="*_"),
        reply_markup=main_menu_keyboard,
        parse_mode='MarkdownV2'
    )
    
    # Сохраняем сообщение
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=menu_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Возвращаемся в состояние редактирования профиля
    await state.set_state(UserForm.edit_profile)

async def activate_search_mode(user_id: int, search_type: str = "random") -> bool:
    """Активирует режим поиска для пользователя с указанным типом поиска"""
    with SessionLocal() as session:
        try:
            # Проверяем, существует ли пользователь
            user = session.query(User).filter(User.user_id == user_id).first()
            if not user:
                logger.error(f"Пользователь {user_id} не найден при активации режима поиска")
                return False
            
            # Проверяем, есть ли уже запись в таблице активных пользователей
            active_user = session.query(ActiveUser).filter(ActiveUser.user_id == user_id).first()
            
            if active_user:
                # Обновляем существующую запись
                active_user.is_searching = True
                active_user.search_type = search_type
                active_user.activated_at = datetime.now(timezone.utc)
            else:
                # Создаем новую запись
                active_user = ActiveUser(
                    user_id=user_id,
                    is_searching=True,
                    search_type=search_type
                )
                session.add(active_user)
            
            session.commit()
            logger.info(f"Пользователь {user_id} активировал режим поиска типа {search_type}")
            return True
        except Exception as e:
            logger.error(f"Ошибка при активации режима поиска для пользователя {user_id}: {e}")
            traceback.print_exc()
            return False

async def deactivate_search_mode(user_id: int) -> bool:
    """Деактивирует режим поиска для пользователя"""
    with SessionLocal() as session:
        try:
            # Находим запись активного пользователя
            active_user = session.query(ActiveUser).filter(
                ActiveUser.user_id == user_id
            ).first()
            
            if active_user:
                # Либо удаляем запись, либо устанавливаем флаг в False
                active_user.is_searching = False
                session.commit()
                logger.info(f"Пользователь {user_id} деактивировал режим поиска")
            
            return True
        except Exception as e:
            logger.error(f"Ошибка при деактивации режима поиска для пользователя {user_id}: {e}")
            traceback.print_exc()
            return False

async def find_instant_match(user_id: int, search_type: str = "random") -> int:
    """
    Ищет мгновенный матч для пользователя среди активных пользователей противоположного пола
    и того же типа поиска
    Возвращает ID подходящего пользователя или None, если матч не найден
    """
    with SessionLocal() as session:
        try:
            # Проверяем, есть ли у пользователя активный матч
            active_match = session.query(ActiveMatch).filter(
                ((ActiveMatch.user1_id == user_id) | (ActiveMatch.user2_id == user_id)),
                ActiveMatch.ended_at.is_(None)
            ).first()
            
            if active_match:
                logger.info(f"Пользователь {user_id} уже имеет активный матч")
                return None
            
            # Получаем данные текущего пользователя
            current_user = session.query(User).filter(User.user_id == user_id).first()
            if not current_user:
                logger.error(f"Пользователь {user_id} не найден при поиске матча")
                return None
            
            # Определяем противоположный пол
            target_gender = "Female" if current_user.gender == "Male" else "Male"
            
            # Время 90 секунд назад
            ninety_secs_ago = datetime.now(timezone.utc) - timedelta(seconds=90)
            
            # Получаем ID пользователей с недавними матчами
            recent_matches_ids = []
            
            # Получаем записи где пользователь был user1_id
            recent_matches_as_user1 = session.query(MatchHistory).filter(
                MatchHistory.user1_id == user_id,
                MatchHistory.ended_at > ninety_secs_ago
            ).all()
            
            # Получаем записи где пользователь был user2_id
            recent_matches_as_user2 = session.query(MatchHistory).filter(
                MatchHistory.user2_id == user_id,
                MatchHistory.ended_at > ninety_secs_ago
            ).all()
            
            # Собираем ID других пользователей из полученных записей
            for match in recent_matches_as_user1:
                recent_matches_ids.append(match.user2_id)
                
            for match in recent_matches_as_user2:
                recent_matches_ids.append(match.user1_id)
            
            # Получаем список активных пользователей противоположного пола и того же типа поиска
            query = session.query(ActiveUser, User).join(
                User, ActiveUser.user_id == User.user_id
            ).filter(
                ActiveUser.user_id != user_id,  # Исключаем самого пользователя
                ActiveUser.is_searching == True,  # Только в активном поиске
                ActiveUser.search_type == search_type,  # Только с тем же типом поиска
                User.gender == target_gender  # Только противоположный пол
            )
            
            # Добавляем фильтр для исключения недавних матчей
            if recent_matches_ids:
                query = query.filter(~ActiveUser.user_id.in_(recent_matches_ids))
                
            # Получаем результаты запроса
            active_users = query.all()
            
            if not active_users:
                logger.info(f"Активные пользователи для матча с {user_id} (тип поиска: {search_type}) не найдены")
                return None
            
            # Выбираем случайного пользователя из списка
            matched_user = random.choice(active_users)
            logger.info(f"Найден мгновенный матч для {user_id} (тип поиска: {search_type}): {matched_user[0].user_id}")
            
            return matched_user[0].user_id
        except Exception as e:
            logger.error(f"Ошибка при поиске мгновенного матча для пользователя {user_id}: {e}")
            traceback.print_exc()
            return None

async def match_by_interests(user_id: int) -> Optional[int]:
    """Find a match for user based on interest similarity and rating"""
    try:
        with SessionLocal() as session:
            # Get current user
            current_user = session.query(User).filter(User.user_id == user_id).first()
            if not current_user:
                logger.error(f"User {user_id} not found")
                return None
                
            # Check if user already has active match
            active_match = session.query(ActiveMatch).filter(
                ((ActiveMatch.user1_id == user_id) | (ActiveMatch.user2_id == user_id)),
                ActiveMatch.ended_at.is_(None)
            ).first()
            
            if active_match:
                logger.info(f"User {user_id} already has active match")
                return None
            
            # Get recent matches for this user (within last 90 seconds)
            ninety_secs_ago = datetime.now(timezone.utc) - timedelta(seconds=90)
            recent_matches = session.query(MatchHistory).filter(
                ((MatchHistory.user1_id == user_id) | (MatchHistory.user2_id == user_id)),
                MatchHistory.matched_at > ninety_secs_ago
            ).all()
            
            # Get IDs of users that current user has matched with
            recent_matches_ids = []
            for match in recent_matches:
                if match.user1_id == user_id:
                    recent_matches_ids.append(match.user2_id)
                else:
                    recent_matches_ids.append(match.user1_id)
                    
            # Get all active users looking for match
            active_users_query = session.query(User).join(
                ActiveUser, ActiveUser.user_id == User.user_id
            ).filter(
                ActiveUser.is_searching == True,
                User.user_id != user_id
            )
            
            if recent_matches_ids:
                active_users_query = active_users_query.filter(~User.user_id.in_(recent_matches_ids))
            
            active_users = active_users_query.all()
            
            if not active_users:
                logger.info(f"No active users found for {user_id}")
                return None
                
            # Get user ratings
            ratings = {}
            for user in active_users:
                avg_rating = session.query(func.avg(UserRating.rating)).filter(
                    UserRating.user_id == user.user_id  # Используем user_id вместо rated_user_id
                ).scalar() or 5.0
                ratings[user.user_id] = avg_rating
                
            # Filter users by gender and rating
            filtered_users = []
            target_gender = "Female" if current_user.gender == "Male" else "Male"
            
            for user in active_users:
                if (
                    user.gender == target_gender and
                    ratings.get(user.user_id, 5.0) >= 3.0  # Minimum rating threshold
                ):
                    filtered_users.append(user)
                    
            if not filtered_users:
                logger.info(f"No matching users found for {user_id} after filtering")
                return None
                
            # Find similar users based on interests
            from utils.embeddings import get_embedding_manager
            embedding_manager = get_embedding_manager()
            similar_users = embedding_manager.find_similar_users(
                user_id,
                top_k=len(filtered_users),
                min_similarity=0.4
            )
            
            if not similar_users:
                # If no similar users found, return random user from filtered list
                random_user = random.choice(filtered_users)
                return random_user.user_id
                
            # Get most similar user that passes all filters
            for similar_user_id, similarity in similar_users:
                similar_user = next(
                    (u for u in filtered_users if u.user_id == similar_user_id),
                    None
                )
                if similar_user:
                    logger.info(
                        f"Found match for {user_id}: {similar_user_id} "
                        f"(similarity: {similarity:.2f})"
                    )
                    return similar_user.user_id
                    
            # If no similar users found in filtered list, return random user
            random_user = random.choice(filtered_users)
            return random_user.user_id
            
    except Exception as e:
        logger.error(f"Error in match_by_interests: {e}")
        return None

async def create_instant_match(user_id: int, matched_id: int) -> bool:
    """Создает мгновенный матч между двумя пользователями"""
    # Деактивируем режим поиска для обоих пользователей
    await deactivate_search_mode(user_id)
    await deactivate_search_mode(matched_id)
    
    with SessionLocal() as session:
        try:
            # Получаем данные обоих пользователей
            user = session.query(User).filter(User.user_id == user_id).first()
            matched_user = session.query(User).filter(User.user_id == matched_id).first()
            
            if not user or not matched_user:
                logger.error(f"Один из пользователей не найден при создании матча: {user_id} - {matched_id}")
                return False
            
            # Получаем тип поиска
            active_user = session.query(ActiveUser).filter(ActiveUser.user_id == user_id).first()
            search_type = active_user.search_type if active_user else "random"
            search_type_text = "by interests" if search_type == "interests" else "random"
            
            # Создаем запись о матче
            active_match = ActiveMatch(
                user1_id=user_id,
                user2_id=matched_id
            )
            session.add(active_match)
            session.commit()
            
            # Удаляем предыдущие сообщения о поиске для обоих пользователей
            try:
                # Получаем последние сообщения бота для обоих пользователей
                search_messages = session.query(DBMessage).filter(
                    DBMessage.user_id.in_([user_id, matched_id])
                ).all()
                
                # Создаем экземпляр бота для отправки сообщений
                from aiogram import Bot
                bot = Bot(token=TOKEN)
                
                # Удаляем все найденные сообщения
                for msg in search_messages:
                    try:
                        await bot.delete_message(msg.user_id, msg.message_id)
                    except Exception as e:
                        logger.error(f"Ошибка при удалении сообщения {msg.message_id}: {e}")
                
                session.commit()
                
            except Exception as e:
                logger.error(f"Ошибка при удалении сообщений о поиске: {e}")
            
            # Получаем рейтинги пользователей
            user_rating = await get_user_rating(user_id)
            matched_user_rating = await get_user_rating(matched_id)
            
            # Формируем кликабельные ссылки на профили с рейтингами
            user_link = f"[{escape_md(user.name)}](tg://user?id={user_id})"
            matched_link = f"[{escape_md(matched_user.name)}](tg://user?id={matched_id})"
            
            try:
                # Создаем клавиатуры с кнопками для чата и прекращения общения
                user_chat_keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(
                            text=f"Chat with {matched_user.name}",
                            url=f"tg://user?id={matched_id}"
                        )],
                        [InlineKeyboardButton(
                            text="End Communication",
                            callback_data=f"end_communication_{matched_id}"
                        )]
                    ]
                )
                
                matched_chat_keyboard = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(
                            text=f"Chat with {user.name}",
                            url=f"tg://user?id={user_id}"
                        )],
                        [InlineKeyboardButton(
                            text="End Communication",
                            callback_data=f"end_communication_{user_id}"
                        )]
                    ]
                )
                
                # Отправляем видеосообщение первому пользователю
                if matched_user.video_file_id:
                    matched_video_message = await bot.send_video_note(
                        user_id,
                        matched_user.video_file_id
                    )
                    # Сохраняем сообщение в БД
                    user_video_db = DBMessage(
                        user_id=user_id,
                        message_id=matched_video_message.message_id
                    )
                    session.add(user_video_db)
                    session.commit()
                
                # Отправляем видеосообщение второму пользователю
                if user.video_file_id:
                    user_video_message = await bot.send_video_note(
                        matched_id,
                        user.video_file_id
                    )
                    # Сохраняем сообщение в БД
                    matched_video_db = DBMessage(
                        user_id=matched_id,
                        message_id=user_video_message.message_id
                    )
                    session.add(matched_video_db)
                    session.commit()
                
                # Отправляем сообщение о матче первому пользователю
                user_message = await bot.send_message(
                    user_id,
                    escape_md(MATCH_FOUND.format(matched_user.name), ignore_chars="*_"),
                    parse_mode="MarkdownV2",
                    reply_markup=user_chat_keyboard
                )
                
                # Сохраняем сообщение в БД
                user_message_db = DBMessage(
                    user_id=user_id,
                    message_id=user_message.message_id
                )
                session.add(user_message_db)
                
                # Отправляем сообщение о матче второму пользователю
                matched_message = await bot.send_message(
                    matched_id,
                    escape_md(MATCH_FOUND_PARTNER.format(user.name), ignore_chars="*_"),
                    parse_mode="MarkdownV2",
                    reply_markup=matched_chat_keyboard
                )
                
                # Сохраняем сообщение в БД
                matched_message_db = DBMessage(
                    user_id=matched_id,
                    message_id=matched_message.message_id
                )
                session.add(matched_message_db)
                session.commit()
                
                session.commit()
                logger.info(f"Создан мгновенный матч между пользователями {user_id} и {matched_id}")
                return True
            
            except Exception as e:
                logger.error(f"Ошибка при отправке сообщений о матче: {e}")
                traceback.print_exc()
                return False
            finally:
                await bot.session.close()
                
        except Exception as e:
            logger.error(f"Ошибка при создании мгновенного матча: {e}")
            traceback.print_exc()
            return False

# Добавляем обработчик для кнопки прекращения общения
@router.callback_query(F.data.startswith("end_communication_"))
async def end_communication_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик кнопки прекращения общения"""
    try:
        # Получаем ID пользователя, с которым прекращается общение
        matched_id = int(callback.data.split("_")[2])
        
        with SessionLocal() as session:
            # Находим активный матч
            active_match = session.query(ActiveMatch).filter(
                ((ActiveMatch.user1_id == callback.from_user.id) & (ActiveMatch.user2_id == matched_id)) |
                ((ActiveMatch.user1_id == matched_id) & (ActiveMatch.user2_id == callback.from_user.id)),
                ActiveMatch.ended_at.is_(None)
            ).first()
            
            if not active_match:
                await callback.answer("This match has already ended.")
                return
            
            # Обновляем запись о матче
            active_match.ended_by_user_id = callback.from_user.id
            active_match.ended_at = datetime.now(timezone.utc)
            
            # Сохраняем матч в историю
            match_history = MatchHistory(
                user1_id=active_match.user1_id,
                user2_id=active_match.user2_id,
                matched_at=active_match.created_at,
                ended_by_user_id=callback.from_user.id,
                ended_at=datetime.now(timezone.utc)
            )
            session.add(match_history)
            session.commit()
            
            # Получаем данные пользователей
            current_user = session.query(User).filter(User.user_id == callback.from_user.id).first()
            matched_user = session.query(User).filter(User.user_id == matched_id).first()
            
            if not current_user or not matched_user:
                await callback.answer("Error: User not found.")
                return
            
            # Получаем все сообщения бота для обоих пользователей
            bot_messages = session.query(DBMessage).filter(
                DBMessage.user_id.in_([callback.from_user.id, matched_id])
            ).all()
            
            # Создаем экземпляр бота для удаления сообщений
            from aiogram import Bot
            bot = Bot(token=TOKEN)
            
            try:
                # Удаляем все сообщения бота у обоих пользователей
                for msg in bot_messages:
                    try:
                        await bot.delete_message(msg.user_id, msg.message_id)
                    except Exception as e:
                        logger.error(f"Error deleting message {msg.message_id} for user {msg.user_id}: {e}")
                
                session.commit()
                
                # Отправляем сообщение о завершении общения инициатору разрыва коммуникации
                user_message = await callback.bot.send_message(
                    callback.from_user.id,
                    RATING_MESSAGE.format(matched_user.name),
                    reply_markup=create_rating_keyboard(callback.from_user.id, matched_id)
                )
                
                # Сохраняем сообщение в БД
                user_message_db = DBMessage(
                    user_id=callback.from_user.id,
                    message_id=user_message.message_id
                )
                session.add(user_message_db)
                
                matched_message = await callback.bot.send_message(
                    matched_id,
                    RATING_MESSAGE_MATCHED.format(current_user.name),
                    reply_markup=create_rating_keyboard(matched_id, callback.from_user.id)
                )
                
                # Сохраняем сообщение в БД
                matched_message_db = DBMessage(
                    user_id=matched_id,
                    message_id=matched_message.message_id
                )
                session.add(matched_message_db)
                session.commit()
                
            finally:
                await bot.session.close()
            
            # Отвечаем на callback
            await callback.answer()
            
            # Возвращаемся в состояние редактирования профиля
            await state.set_state(UserForm.edit_profile)
            
    except Exception as e:
        logger.error(f"Ошибка при прекращении общения: {e}")
        traceback.print_exc()
        await callback.answer("An error occurred. Please try again.")

async def get_user_rating(user_id: int) -> float:
    """Получает средний рейтинг пользователя"""
    with SessionLocal() as session:
        try:
            # Получаем все рейтинги пользователя
            ratings = session.query(UserRating.rating).filter(
                UserRating.user_id == user_id
            ).all()
            
            if not ratings:
                return 0.0
            
            # Вычисляем среднее значение
            total_sum = sum(rating[0] for rating in ratings)
            return round(total_sum / len(ratings), 1)  # Округляем до 1 десятичного знака
        except Exception as e:
            logger.error(f"Ошибка при получении рейтинга пользователя {user_id}: {e}")
            return 0.0

async def save_user_rating(user_id: int, rated_by_id: int, rating: int) -> bool:
    """Сохраняет рейтинг пользователя"""
    with SessionLocal() as session:
        try:
            # Проверяем, существует ли уже оценка от этого пользователя
            existing_rating = session.query(UserRating).filter(
                UserRating.user_id == user_id,
                UserRating.rated_by_id == rated_by_id
            ).first()
            
            if existing_rating:
                # Обновляем существующую оценку
                existing_rating.rating = rating
                existing_rating.created_at = datetime.now(timezone.utc)
            else:
                # Создаем новую запись рейтинга
                new_rating = UserRating(
                    user_id=user_id,
                    rated_by_id=rated_by_id,
                    rating=rating
                )
                session.add(new_rating)
            
            session.commit()
            logger.info(f"Пользователь {rated_by_id} поставил рейтинг {rating} пользователю {user_id}")
            return True
        except Exception as e:
            logger.error(f"Ошибка при сохранении рейтинга: {e}")
            traceback.print_exc()
            return False

@router.callback_query(F.data.startswith("rate_"))
async def rate_user_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик кнопок рейтинга после завершения общения"""
    try:
        # Получаем данные из callback_data: rate_USER_ID_RATING
        parts = callback.data.split("_")
        rated_user_id = int(parts[2])
        rating = int(parts[3])
        
        logger.info(f"Пользователь {callback.from_user.id} оценил пользователя {rated_user_id} на {rating}")
        
        # Сохраняем рейтинг в базу данных
        await save_user_rating(rated_user_id, callback.from_user.id, rating)
        
        # Удаляем сообщение с кнопками рейтинга
        await callback.message.delete()
        
        # Отправляем сообщение с благодарностью за оценку и новым средним рейтингом оцененного пользователя
        avg_rating = await get_user_rating(rated_user_id)
        
        thank_message = await callback.bot.send_message(
            callback.message.chat.id,
            text=escape_md(RATING_THANK_YOU, ignore_chars="*_"),
            reply_markup=main_menu_keyboard,
            parse_mode='MarkdownV2'
        )
        
        # Сохраняем сообщение в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=thank_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        await callback.answer(f"Rating saved! Current average rating: {avg_rating}")
        
        # Устанавливаем состояние редактирования профиля
        await state.set_state(UserForm.edit_profile)
        
    except Exception as e:
        logger.error(f"Ошибка при обработке рейтинга: {e}")
        traceback.print_exc()
        await callback.answer("An error occurred while saving your rating.")

async def process_user_match(user_id, search_type):
    """
    Обрабатывает поиск матча для одного пользователя.
    Вынесено в отдельную функцию для запуска в отдельном потоке.
    """
    try:
        async with MATCH_SEMAPHORE:  # Используем семафор для ограничения параллельных выполнений
            logger.info(f"Начинаю обработку матча для пользователя {user_id} с типом поиска {search_type}")
            
            if search_type == "random":
                matched_id = await find_instant_match(user_id)
            elif search_type == "interests":
                matched_id = await match_by_interests(user_id)
            else:
                logger.error(f"Неизвестный тип поиска {search_type} для пользователя {user_id}")
                return None
                
            if matched_id:
                logger.info(f"Найден матч: {user_id} - {matched_id}")
                try:
                    await create_instant_match(user_id, matched_id)
                    logger.info(f"Создан активный матч: {user_id} - {matched_id}")
                except Exception as e:
                    logger.error(f"Ошибка при создании активного матча {user_id} - {matched_id}: {e}")
            else:
                logger.info(f"Не найден матч для пользователя {user_id}")
    except Exception as e:
        logger.error(f"Ошибка при обработке матча для пользователя {user_id}: {e}")
        import traceback
        traceback.print_exc()

async def check_for_new_matches():
    """Периодически проверяет и создает новые матчи между пользователями"""
    try:
        # Получаем всех активных пользователей, сгруппированных по типу поиска
        with SessionLocal() as session:
            # Получаем всех активных пользователей
            active_users = session.query(ActiveUser).filter(
                ActiveUser.is_searching == True
            ).all()
            
            if not active_users:
                logger.info("Нет активных пользователей для матчинга")
                return
                
            # Группируем пользователей по типу поиска
            users_by_search_type = {}
            for user in active_users:
                if user.search_type not in users_by_search_type:
                    users_by_search_type[user.search_type] = []
                users_by_search_type[user.search_type].append(user)
                
            # Создаем список задач для обработки каждого пользователя
            tasks = []
            
            # Обрабатываем пользователей с типом поиска "random"
            random_users = users_by_search_type.get("random", [])
            if len(random_users) >= 2:  # Для случайного матчинга нужно минимум 2 пользователя
                logger.info(f"Найдено {len(random_users)} пользователей с типом поиска 'random'")
                # Добавляем задачи для каждого пользователя с типом "random"
                for user in random_users:
                    tasks.append(process_user_match(user.user_id, "random"))
            
            # Обрабатываем пользователей с типом поиска "interests"
            interest_users = users_by_search_type.get("interests", [])
            if interest_users:
                logger.info(f"Найдено {len(interest_users)} пользователей с типом поиска 'interests'")
                # Сортируем пользователей по времени активации (сначала те, кто дольше в поиске)
                interest_users.sort(key=lambda x: x.activated_at)
                # Добавляем задачи для каждого пользователя с типом "interests"
                for user in interest_users:
                    tasks.append(process_user_match(user.user_id, "interests"))
            
            # Запускаем все задачи и ждем их завершения
            if tasks:
                await asyncio.gather(*tasks)
                logger.info(f"Завершена обработка {len(tasks)} задач на поиск матчей")
            
    except Exception as e:
        logger.error(f"Ошибка в check_for_new_matches: {e}")
        import traceback
        traceback.print_exc()

@router.message(Command("profile"))
async def view_own_profile(message: Message, state: FSMContext):
    try:
        user = await get_user(message.from_user.id)
        if not user:
            await message.answer("Please complete registration first using /start")
            return

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="View Profiles", callback_data="view_profiles")],
            [InlineKeyboardButton(text="Edit Profile", callback_data="edit_profile")]
        ])

        await message.answer(
            text=escape_md(PROFILE_VIEW_OWN.format(user.name, user.gender), ignore_chars="*_"),
            reply_markup=keyboard,
            parse_mode='MarkdownV2'
        )
        await message.answer(PROFILE_VIEW_ACTIONS)
    except Exception as e:
        logger.error(f"Error in view_own_profile: {e}")
        await message.answer("An error occurred. Please try again later.")


async def end_communication(user_id: int, partner_id: int):
    """Завершает общение между пользователями"""
    try:
        # Удаляем активный матч
        with SessionLocal() as session:
            match = session.query(ActiveMatch).filter(
                ((ActiveMatch.user1_id == user_id) & (ActiveMatch.user2_id == partner_id)) |
                ((ActiveMatch.user1_id == partner_id) & (ActiveMatch.user2_id == user_id))
            ).first()
            
            if match:
                session.delete(match)
                session.commit()
                logger.info(f"Удален активный матч между {user_id} и {partner_id}")
            
            # Отправляем сообщения пользователям
            await bot.send_message(user_id, COMMUNICATION_ENDED)
            await bot.send_message(partner_id, COMMUNICATION_ENDED_PARTNER)
            
            # Получаем информацию о пользователях для рейтинга
            user1 = session.query(User).filter(User.user_id == user_id).first()
            user2 = session.query(User).filter(User.user_id == partner_id).first()
            
            if user1 and user2:
                # Создаем клавиатуру для рейтинга
                rating_keyboard = create_rating_keyboard(user_id, partner_id)
                rating_keyboard_partner = create_rating_keyboard(partner_id, user_id)
                
                # Отправляем сообщения с рейтингом
                await bot.send_message(
                    user_id,
                    RATING_MESSAGE.format(user2.name),
                    reply_markup=rating_keyboard
                )
                await bot.send_message(
                    partner_id,
                    RATING_MESSAGE_MATCHED.format(user1.name),
                    reply_markup=rating_keyboard_partner
                )
            
    except Exception as e:
        logger.error(f"Ошибка при завершении общения: {e}")
        await bot.send_message(user_id, COMMUNICATION_ENDED_ERROR)
        await bot.send_message(partner_id, COMMUNICATION_ENDED_ERROR)
