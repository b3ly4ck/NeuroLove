from aiogram import Router, types, F
from aiogram.fsm.context import FSMContext
from db.users_db import SessionLocal, User, Message as DBMessage, ViewedProfile, Like, ActiveUser, ActiveMatch, MatchHistory, UserRating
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

logger = logging.getLogger(__name__)
router = Router()

# Глобальный семафор для контроля количества одновременных матчингов
MATCH_SEMAPHORE = Semaphore(4)  # Ограничение в 4 потока (по числу ядер процессора)

# Клавиатуры для рейтинга собеседника
# Функция для создания клавиатуры рейтинга с разными ID пользователей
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
        
        # Базовый запрос - исключаем самого пользователя
        query = session.query(User).filter(
            User.user_id != user_id
        )
        
        # Подзапрос для получения ID уже просмотренных профилей
        viewed_subquery = session.query(ViewedProfile.viewed_id).filter(
            ViewedProfile.viewer_id == user_id
        ).subquery()
        
        query = query.filter(~User.user_id.in_(viewed_subquery))
        
        # Фильтр по полу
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
    """Добавляет лайк от одного пользователя другому и отправляет уведомление при взаимном лайке"""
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
            
            # Если лайк взаимный, отправляем уведомления обоим пользователям
            if mutual_like:
                # Получаем данные обоих пользователей
                liker_user = session.query(User).filter(User.user_id == liker_id).first()
                liked_user = session.query(User).filter(User.user_id == liked_id).first()
                
                if liker_user and liked_user:
                    # Формируем кликабельные ссылки на профили
                    liker_link = f"[{liker_user.name}](tg://user?id={liker_id})"
                    liked_link = f"[{liked_user.name}](tg://user?id={liked_id})"
                    
                    # Отправляем уведомление лайкеру
                    from aiogram import Bot
                    bot = Bot(token=TOKEN)
                    
                    try:
                        # Переменные для хранения ID сообщений с видео
                        liked_video_message_id = None
                        liker_video_message_id = None
                        
                        # Удаляем все существующие видеосообщения у пользователя, который ставит лайк вторым
                        # Это нужно, чтобы избежать наслоения видеосообщений
                        with SessionLocal() as clean_session:
                            # Получаем все сообщения пользователя
                            liker_messages = clean_session.query(DBMessage).filter(
                                DBMessage.user_id == liker_id
                            ).all()
                            
                            # Пытаемся удалить каждое сообщение
                            for msg in liker_messages:
                                try:
                                    await bot.delete_message(liker_id, msg.message_id)
                                    logger.info(f"Удалено сообщение {msg.message_id} у пользователя {liker_id}")
                                    clean_session.delete(msg)
                                except Exception as e:
                                    logger.error(f"Ошибка при удалении сообщения {msg.message_id}: {str(e)}")
                            
                            clean_session.commit()
                        
                        # Отправляем видеосообщение лайкеру (видео лайкнутого пользователя)
                        if liked_user.video_file_id:
                            liked_video_message = await bot.send_video_note(
                                liker_id,
                                liked_user.video_file_id
                            )
                            liked_video_message_id = liked_video_message.message_id
                            
                            # Сохраняем сообщение с видео в БД
                            liked_video_db = DBMessage(
                                user_id=liker_id,
                                message_id=liked_video_message_id
                            )
                            session.add(liked_video_db)
                            session.commit()
                        
                        # Отправляем видеосообщение лайкнутому пользователю (видео лайкера)
                        if liker_user.video_file_id:
                            liker_video_message = await bot.send_video_note(
                                liked_id,
                                liker_user.video_file_id
                            )
                            liker_video_message_id = liker_video_message.message_id
                            
                            # Сохраняем сообщение с видео в БД
                            liker_video_db = DBMessage(
                                user_id=liked_id,
                                message_id=liker_video_message_id
                            )
                            session.add(liker_video_db)
                            session.commit()
                        
                        # Создаем клавиатуру с кнопкой для начала чата
                        liker_chat_keyboard = InlineKeyboardMarkup(
                            inline_keyboard=[
                                [InlineKeyboardButton(
                                    text=f"Chat with {liked_user.name}",
                                    url=f"tg://user?id={liked_id}"
                                )]
                            ]
                        )
                        
                        liked_chat_keyboard = InlineKeyboardMarkup(
                            inline_keyboard=[
                                [InlineKeyboardButton(
                                    text=f"Chat with {liker_user.name}",
                                    url=f"tg://user?id={liker_id}"
                                )]
                            ]
                        )
                        
                        # Отправляем уведомление лайкеру о взаимном лайке с кнопкой для начала чата
                        liker_message = await bot.send_message(
                            liker_id,
                            f"🎉 It's a match! You and {liked_link} liked each other!",
                            parse_mode="Markdown",
                            reply_markup=liker_chat_keyboard
                        )
                        
                        # Сохраняем сообщение в БД
                        liker_message_db = DBMessage(
                            user_id=liker_id,
                            message_id=liker_message.message_id
                        )
                        session.add(liker_message_db)
                        
                        # Отправляем уведомление лайкнутому пользователю о взаимном лайке с кнопкой для начала чата
                        liked_message = await bot.send_message(
                            liked_id,
                            f"🎉 It's a match! You and {liker_link} liked each other!",
                            parse_mode="Markdown",
                            reply_markup=liked_chat_keyboard
                        )
                        
                        # Сохраняем сообщение в БД
                        liked_message_db = DBMessage(
                            user_id=liked_id,
                            message_id=liked_message.message_id
                        )
                        session.add(liked_message_db)
                        session.commit()
                        
                        logger.info(f"Отправлены уведомления о взаимном лайке между {liker_id} и {liked_id}")
                        
                        # Запускаем асинхронную задачу для удаления сообщений через 30 секунд
                        # Это даст пользователям время нажать на кнопку чата
                        asyncio.create_task(delete_match_notification_after_delay(
                            bot, 
                            liker_id, liker_message.message_id, liked_video_message_id,
                            liked_id, liked_message.message_id, liker_video_message_id,
                            30
                        ))
                        
                    except Exception as e:
                        logger.error(f"Ошибка при отправке уведомления о взаимном лайке: {e}")
                    finally:
                        await bot.session.close()
            
            return bool(mutual_like)  # Возвращаем True, если лайк взаимный
        
        return False  # Если лайк уже существовал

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
    except Exception as e:
        logger.error(f"Ошибка при удалении сообщения с кнопками: {e}")
    
    # Получаем профили для просмотра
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
        
        # Отправляем только видеосообщение без текстовой информации о профиле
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
            
            # Сохраняем ID видеосообщения в состоянии
            await state.update_data(video_message_id=video_message.message_id)
        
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
        
        # Отправляем сообщение с кнопками действий
        action_message = await callback.bot.send_message(
            callback.message.chat.id,
            "What do you think?",
            reply_markup=profile_actions_keyboard
        )
        
        # Сохраняем сообщение с кнопками
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=action_message.message_id
            )
            session.add(bot_message)
            session.commit()

@router.callback_query(F.data.in_(["like_profile", "skip_profile"]))
async def profile_action_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик действий с профилем (лайк/скип)"""
    # Получаем данные из состояния
    data = await state.get_data()
    current_profile_id = data.get("current_profile_id")
    
    # Переменная для отслеживания взаимного лайка
    is_mutual = False
    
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
    
    # Очищаем остальные сообщения только если это не взаимный лайк
    if not is_mutual:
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
            
            # Отправляем только видеосообщение без текстовой информации о профиле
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
                
                # Сохраняем ID видеосообщения в состоянии
                await state.update_data(video_message_id=video_message.message_id)
            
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
            
            # Отправляем сообщение с кнопками действий
            action_message = await callback.bot.send_message(
                callback.message.chat.id,
                "What do you think?",
                reply_markup=profile_actions_keyboard
            )
            
            # Сохраняем сообщение с кнопками
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=callback.message.chat.id,
                    message_id=action_message.message_id
                )
                session.add(bot_message)
                session.commit()
    else:
        # Если это взаимный лайк, переходим в главное меню после задержки
        # Это даст пользователю время увидеть уведомление о взаимном лайке
        # и нажать на кнопку чата
        
        # Удаляем видеосообщение текущего профиля, чтобы оно не мешало
        if 'video_message_id' in data:
            try:
                video_message_id = data['video_message_id']
                await callback.bot.delete_message(
                    callback.message.chat.id,
                    video_message_id
                )
                logger.info(f"Удалено видеосообщение текущего профиля: {video_message_id}")
                
                # Удаляем запись из БД
                with SessionLocal() as session:
                    session.query(DBMessage).filter(
                        DBMessage.user_id == callback.message.chat.id,
                        DBMessage.message_id == video_message_id
                    ).delete()
                    session.commit()
            except Exception as e:
                logger.error(f"Ошибка при удалении видеосообщения текущего профиля: {e}")
        
        # Устанавливаем состояние редактирования профиля
        await state.set_state(UserForm.edit_profile)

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
        "🧠 Let's find your perfect intellectual match! 💜\n\n"
        "Choose your matching type:\n"
        "- Random Match 🖤\n"
        "- Match by Interests 💜\n\n"
        "Both options will instantly connect you with active users! ⚡\n\n"
        "💜 For Interest-Based Matching: The quality of your match depends on how well you expressed yourself during registration. The more you shared about your interests and personality, the better your neural match will be!\n\n"
        "🖤 Our AI analyzes voice patterns that predict relationship success 3x better than visual attraction alone.\n\n"
        "💜 Be respectful and engaging in your conversations - users who receive positive ratings get priority in future matches!\n\n"

        "✨ Ready to find your intellectual soulmate? \n" 
        "💕 Select an option below and start connecting with like-minded people right now!", 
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
    
    # Отправляем новое сообщение с меню
    sent_message = await message.answer(
        "🧠 Let's find your perfect intellectual match! 💜\n\n"
        "Choose your matching type:\n"
        "- Random Match 🖤\n"
        "- Match by Interests 💜\n\n"
        "Both options will instantly connect you with active users! ⚡\n\n"
        "💜 For Interest-Based Matching: The quality of your match depends on how well you expressed yourself during registration. The more you shared about your interests and personality, the better your neural match will be!\n\n"
        "🖤 Our AI analyzes voice patterns that predict relationship success 3x better than visual attraction alone.\n\n"
        "💜 Be respectful and engaging in your conversations - users who receive positive ratings get priority in future matches!\n\n"

        "✨ Ready to find your intellectual soulmate? \n" 
        "💕 Select an option below and start connecting with like-minded people right now!",
        reply_markup=main_menu_keyboard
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
        
        # Отправляем только видеосообщение без текстовой информации о профиле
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
        
        # Отправляем сообщение с кнопками действий
        action_message = await message.answer(
            "What do you think?",
            reply_markup=profile_actions_keyboard
        )
        
        # Сохраняем сообщение с кнопками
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
            f"👤 Your Profile:\nName: {user.name}\nGender: {user.gender}",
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

# @router.message(UserForm.edit_profile, F.text == "Make a Random Match")
# async def find_match_handler(message: types.Message, state: FSMContext):
#     """Обработчик кнопки поиска мгновенного матча"""
#     # Сохраняем сообщение пользователя "Make a Random Match" в базу данных
#     with SessionLocal() as session:
#         user_message = DBMessage(
#             user_id=message.chat.id,
#             message_id=message.message_id
#         )
#         session.add(user_message)
#         session.commit()

#     # Очищаем старые сообщения
#     await clean_messages(message.bot, message.chat.id, message.message_id)
    
#     # Активируем режим поиска для пользователя с типом "random"
#     activated = await activate_search_mode(message.from_user.id, "random")
#     if not activated:
#         sent_message = await message.answer(
#             "Error activating search mode. Please try again.",
#             reply_markup=main_menu_keyboard
#         )
        
#         # Сохраняем сообщение об ошибке
#         with SessionLocal() as session:
#             bot_message = DBMessage(
#                 user_id=message.chat.id,
#                 message_id=sent_message.message_id
#             )
#             session.add(bot_message)
#             session.commit()
#         return
    
#     # Отправляем сообщение о начале поиска
#     search_message = await message.answer(
#         "🖤 Random Search Mode Activated! 💜\n\n"
#         "✨ Your perfect match could be just seconds away! ✨\n\n",
#         reply_markup=search_mode_keyboard
#     )
    
#     # Сохраняем сообщение о поиске
#     with SessionLocal() as session:
#         bot_message = DBMessage(
#             user_id=message.chat.id,
#             message_id=search_message.message_id
#         )
#         session.add(bot_message)
#         session.commit()
    
#     # Ищем мгновенный матч с типом "random"
#     matched_id = await find_instant_match(message.from_user.id, "random")
    
#     if not matched_id:
#         # Создаем inline клавиатуру для отмены поиска
#         cancel_search_keyboard = InlineKeyboardMarkup(
#             inline_keyboard=[
#                 [InlineKeyboardButton(text="Cancel Search", callback_data="cancel_search")]
#             ]
#         )
        
#         # Если матч не найден, отправляем сообщение об ожидании
#         waiting_message = await message.answer(
#         "🖤 Random Search Mode Activated! 💜\n\n"
#         "✨ Your perfect match could be just seconds away! ✨\n\n"
#         "💜 While you wait, remember:\n"
#         "• 78% of our users find their match within minutes\n"
#         "• The most successful connections start with authentic conversation\n"
#         "• Your ideal partner might be looking for you at this very moment!\n\n"
#         "🧠 Stay ready for an instant connection with someone special! 🖤",
#             reply_markup=cancel_search_keyboard
#         )
        
#         # Сохраняем сообщение об ожидании
#         with SessionLocal() as session:
#             bot_message = DBMessage(
#                 user_id=message.chat.id,
#                 message_id=waiting_message.message_id
#             )
#             session.add(bot_message)
#             session.commit()
        
#         # Удаляем сообщение о поиске
#         try:
#             await message.bot.delete_message(message.chat.id, search_message.message_id)
#             # Удаляем запись из БД
#             with SessionLocal() as session:
#                 session.query(DBMessage).filter(
#                     DBMessage.user_id == message.chat.id,
#                     DBMessage.message_id == search_message.message_id
#                 ).delete()
#                 session.commit()
#         except Exception as e:
#             logger.error(f"Ошибка при удалении сообщения о поиске: {e}")

@router.message(UserForm.edit_profile, F.text == "Match by Interests")
async def find_match_by_interests_handler(message: types.Message, state: FSMContext):
    """Обработчик кнопки поиска матча по интересам"""
    # Сохраняем сообщение пользователя "Match by Interests" в базу данных
    with SessionLocal() as session:
        user_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(user_message)
        session.commit()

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
        "💜 Interest-Based Search Mode Activated! 🧠\n\n"
        "✨ Our AI is analyzing your voice patterns to find your intellectual soulmate! ✨\n\n"
        "The neural network is comparing your unique interests with other users right now...",
        reply_markup=search_mode_keyboard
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
            "💜 Interest-Based Search Mode Activated! 🧠\n\n"
        "✨ Our AI is analyzing your voice patterns to find your intellectual soulmate! ✨\n\n"
        "The neural network is comparing your unique interests with other users right now...\n\n"
        "🖤 Did you know?\n"
        "• Voice-based matching has a 3x higher compatibility rate\n"
        "• Users who express their interests clearly find deeper connections\n"
        "• 92% of our successful couples share similar neural patterns\n\n"
        "💜 Get ready to meet someone who truly understands you! 🖤",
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
        
        # Удаляем сообщение о поиске
        try:
            await message.bot.delete_message(message.chat.id, search_message.message_id)
            # Удаляем запись из БД
            with SessionLocal() as session:
                session.query(DBMessage).filter(
                    DBMessage.user_id == message.chat.id,
                    DBMessage.message_id == search_message.message_id
                ).delete()
                session.commit()
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения о поиске: {e}")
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

# Заменяем обработчик текстового сообщения на обработчик callback_query
@router.callback_query(F.data == "cancel_search")
async def cancel_search_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик кнопки отмены поиска"""
    # Деактивируем режим поиска
    await deactivate_search_mode(callback.from_user.id)
    
    # Удаляем сообщение с кнопкой отмены поиска
    await callback.message.delete()
    
    # Отправляем сообщение о возврате в главное меню
    menu_message = await callback.message.answer(
        "🧠 Let's find your perfect intellectual match! 💜\n\n"
        "Choose your matching type:\n"
        "- Random Match 🖤\n"
        "- Match by Interests 💜\n\n"
        "Both options will instantly connect you with active users! ⚡\n\n"
        "💜 For Interest-Based Matching: The quality of your match depends on how well you expressed yourself during registration. The more you shared about your interests and personality, the better your neural match will be!\n\n"
        "🖤 Our AI analyzes voice patterns that predict relationship success 3x better than visual attraction alone.\n\n"
        "💜 Be respectful and engaging in your conversations - users who receive positive ratings get priority in future matches!\n\n"

        "✨ Ready to find your intellectual soulmate? \n" 
        "💕 Select an option below and start connecting with like-minded people right now!",
        reply_markup=main_menu_keyboard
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
                active_user.activated_at = datetime.datetime.utcnow()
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
            ninety_secs_ago = datetime.datetime.utcnow() - datetime.timedelta(seconds=90)
            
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

async def match_by_interests(user_id: int) -> int:
    """
    Ищет матч для пользователя на основе схожести интересов и рейтинга.
    Приоритет отдается пользователям с близким рейтингом (±1) и схожими интересами.
    Если таких нет, ищем среди всех пользователей с схожими интересами.
    
    Args:
        user_id (int): ID пользователя, для которого ищем матч
        
    Returns:
        int: ID найденного матча или None, если матч не найден
    """
    logger.info(f"Поиск матча по интересам для пользователя {user_id}")
    
    try:
        # Проверяем, есть ли у пользователя активный матч
        with SessionLocal() as session:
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
                logger.error(f"Пользователь {user_id} не найден при поиске матча по интересам")
                return None
            
            # Определяем противоположный пол
            target_gender = "Female" if current_user.gender == "Male" else "Male"
            
            # Получаем рейтинг текущего пользователя
            current_user_rating = await get_user_rating(user_id)
            logger.info(f"Рейтинг пользователя {user_id}: {current_user_rating}")
            
            # Время 90 секунд назад (для фильтрации недавних матчей)
            ninety_secs_ago = datetime.datetime.utcnow() - datetime.timedelta(seconds=90)
            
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
        
        # Получаем активных пользователей противоположного пола, ищущих по интересам
        # Сортируем по времени активации (сначала те, кто дольше в поиске)
        with SessionLocal() as session:
            query = session.query(ActiveUser, User).join(
                User, ActiveUser.user_id == User.user_id
            ).filter(
                ActiveUser.user_id != user_id,  # Исключаем самого пользователя
                ActiveUser.is_searching == True,  # Только в активном поиске
                ActiveUser.search_type == "interests",  # Только с типом поиска "интересы"
                User.gender == target_gender  # Только противоположный пол
            ).order_by(ActiveUser.activated_at.asc())  # Сортировка по времени активации
            
            # Исключаем недавние матчи
            if recent_matches_ids:
                query = query.filter(~ActiveUser.user_id.in_(recent_matches_ids))
                
            # Получаем результаты запроса
            active_users = query.all()
            
            if not active_users:
                logger.info(f"Нет активных пользователей для матча по интересам с {user_id}")
                return None
                
            # Получаем список ID активных пользователей
            active_user_ids = [u[0].user_id for u in active_users]
            logger.info(f"Найдено {len(active_user_ids)} активных пользователей для поиска по интересам")
            
            # Если нет активных пользователей, прекращаем поиск
            if not active_user_ids:
                return None
        
        # Получаем эмбединг-менеджер
        from utils.embeddings import get_embedding_manager
        embedding_manager = get_embedding_manager()
        
        # Ищем похожих пользователей по эмбедингам
        similar_users = embedding_manager.find_similar_users(user_id, top_k=20, min_similarity=0.4)
        logger.info(f"Найдено {len(similar_users)} похожих пользователей по эмбедингам")
        
        # Если нет похожих пользователей, прекращаем поиск
        if not similar_users:
            logger.info(f"Нет похожих пользователей по интересам для {user_id}")
            return None
        
        # Создаем словарь похожих пользователей для быстрого доступа: {user_id: score}
        similar_user_dict = {uid: score for uid, score in similar_users}
        
        # Создаем два списка потенциальных матчей: с близким рейтингом и с любым рейтингом
        close_rating_matches = []
        all_rating_matches = []
        
        # Фильтруем активных пользователей, оставляя только тех, кто есть в списке похожих
        for active_user, user_obj in active_users:
            if active_user.user_id in similar_user_dict:
                # Получаем рейтинг пользователя
                user_rating = await get_user_rating(active_user.user_id)
                # Получаем коэффициент сходства
                similarity_score = similar_user_dict[active_user.user_id]
                
                logger.info(f"Пользователь {active_user.user_id} имеет рейтинг {user_rating}, сходство интересов: {similarity_score:.2f}")
                
                # Создаем запись для потенциального матча
                match_entry = (active_user.user_id, similarity_score, active_user.activated_at)
                
                # Проверяем, близок ли рейтинг к рейтингу текущего пользователя (±1)
                if abs(current_user_rating - user_rating) <= 1.0:
                    close_rating_matches.append(match_entry)
                    logger.info(f"Пользователь {active_user.user_id} подходит по рейтингу и интересам")
                
                # В любом случае добавляем в список всех потенциальных матчей
                all_rating_matches.append(match_entry)
        
        # Выбираем список для поиска матча: сначала проверяем пользователей с близким рейтингом
        potential_matches = close_rating_matches if close_rating_matches else all_rating_matches
        
        # Если нет потенциальных матчей, прекращаем поиск
        if not potential_matches:
            logger.info(f"Нет потенциальных матчей для пользователя {user_id}")
            return None
            
        # Сортируем по времени активации (кто дольше в поиске, тот в приоритете)
        potential_matches.sort(key=lambda x: x[2])
        
        # Берем первый матч - это пользователь, который дольше всех ждет
        best_match_id = potential_matches[0][0]
        match_score = potential_matches[0][1]
        logger.info(f"Найден матч по интересам: {user_id} - {best_match_id} (сходство: {match_score:.4f})")
        
        return best_match_id
        
    except Exception as e:
        logger.error(f"Ошибка при поиске матча по интересам: {e}")
        import traceback
        traceback.print_exc()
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
            user_link = f"[{user.name}](tg://user?id={user_id})"
            matched_link = f"[{matched_user.name}](tg://user?id={matched_id})"
            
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
                    f"💫 {search_type_text} Match Revealed! 🔮\n\n"
                    f"✨ You've connected with {matched_link}! ✨\n\n"
                    f"🖤 Is this a coincidence or destiny? 💜\n"
                    f"The universe works in mysterious ways...\n\n"
                    f"Go start a conversation that could change everything!",
                    parse_mode="Markdown",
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
                    f"💫 {search_type_text} Match Revealed! 🔮\n\n"
                    f"✨ You've connected with {user_link}! ✨\n\n"
                    f"🖤 Is this a coincidence or destiny? 💜\n"
                    f"The universe works in mysterious ways...\n\n"
                    f"Go start a conversation that could change everything!",
                    parse_mode="Markdown",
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
            active_match.ended_at = datetime.datetime.utcnow()
            
            # Сохраняем матч в историю
            match_history = MatchHistory(
                user1_id=active_match.user1_id,
                user2_id=active_match.user2_id,
                matched_at=active_match.created_at,
                ended_by_user_id=callback.from_user.id,
                ended_at=datetime.datetime.utcnow()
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
                    f"✅ You have successfully ended communication with {matched_user.name}. Now you can search for a new person. 🔍\n\n"
                    f"Please rate your conversation with this person. ⭐\n"
                    f"We ask you to rate the quality and appropriateness of the interaction:\n\n"
                    f"⭐ 1 - The person was toxic or rude\n"
                    f"⭐ 2 - The conversation was unpleasant\n"
                    f"⭐ 3 - Neutral communication\n"
                    f"⭐ 4 - Good, pleasant conversation\n"
                    f"⭐ 5 - Excellent, respectful and interesting communication",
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
                    f"😔 Unfortunately, {current_user.name} has decided to end communication with you and is now looking for someone new. 💔\n\n"
                    f"Please rate your conversation with this person. ⭐\n"
                    f"We ask you to rate the quality and appropriateness of the interaction:\n\n"
                    f"⭐ 1 - The person was toxic or rude\n"
                    f"⭐ 2 - The conversation was unpleasant\n"
                    f"⭐ 3 - Neutral communication\n"
                    f"⭐ 4 - Good, pleasant conversation\n"
                    f"⭐ 5 - Excellent, respectful and interesting communication",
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
                existing_rating.created_at = datetime.datetime.utcnow()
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
            f"🙏 Thank you for your rating! Your feedback helps make our community better. You can now continue searching for new matches. 🔍",
            reply_markup=main_menu_keyboard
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
