from aiogram import Router, types, F
from db.users_db import SessionLocal, User, Message as DBMessage, ActiveMatch
from utils.message_cleaner import clean_messages
from aiogram.fsm.context import FSMContext
from .default import start_command_handler, UserForm, profile_completion_keyboard, main_menu_keyboard
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
import logging

logger = logging.getLogger(__name__)
router = Router()

async def check_user_exists(user_id: int) -> bool:
    """Проверяет, зарегистрирован ли пользователь в базе данных"""
    with SessionLocal() as session:
        try:
            user = session.query(User).filter(
                User.user_id == user_id
            ).first()
            return user is not None
        except Exception as e:
            logger.error(f"Ошибка при проверке существования пользователя: {e}")
            return False

async def get_active_match(user_id: int) -> tuple[bool, dict]:
    """Проверяет наличие активного матча у пользователя"""
    with SessionLocal() as session:
        try:
            # Ищем активный матч
            active_match = session.query(ActiveMatch).filter(
                ((ActiveMatch.user1_id == user_id) | (ActiveMatch.user2_id == user_id)),
                ActiveMatch.ended_at.is_(None)
            ).first()
            
            if not active_match:
                return False, {}
            
            # Определяем, кто из пользователей matched_id
            matched_id = active_match.user2_id if active_match.user1_id == user_id else active_match.user1_id
            
            # Получаем данные обоих пользователей
            current_user = session.query(User).filter(User.user_id == user_id).first()
            matched_user = session.query(User).filter(User.user_id == matched_id).first()
            
            if not current_user or not matched_user:
                return False, {}
            
            return True, {
                'current_user': current_user,
                'matched_user': matched_user,
                'matched_id': matched_id
            }
        except Exception as e:
            logger.error(f"Ошибка при проверке активного матча: {e}")
            return False, {}

@router.message(F.text == "/start")
async def check_registration(message: types.Message, state: FSMContext):
    """Обработчик команды /start для проверки регистрации пользователя"""
    # Удаляем предыдущие сообщения (кроме команды /start)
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
    
    # Проверяем наличие активного матча
    has_active_match, match_data = await get_active_match(message.from_user.id)
    
    if has_active_match:
        # Отправляем видеосообщение пользователя, с которым матч
        if match_data['matched_user'].video_file_id:
            video_message = await message.answer_video_note(
                match_data['matched_user'].video_file_id
            )
            # Сохраняем сообщение в БД
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=video_message.message_id
                )
                session.add(bot_message)
                session.commit()
        
        # Создаем клавиатуру с кнопками для чата и прекращения общения
        chat_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(
                    text=f"Chat with {match_data['matched_user'].name}",
                    url=f"tg://user?id={match_data['matched_id']}"
                )],
                [InlineKeyboardButton(
                    text="End Communication",
                    callback_data=f"end_communication_{match_data['matched_id']}"
                )]
            ]
        )
        
        # Отправляем сообщение о матче
        sent_message = await message.answer(
            f"🎉 You have an active match with {match_data['matched_user'].name}!",
            reply_markup=chat_keyboard
        )
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        await state.set_state(UserForm.edit_profile)
        return
    
    # Проверяем, существует ли пользователь
    is_registered = await check_user_exists(message.from_user.id)
    
    # Если пользователь существует, показываем приветствие
    if is_registered:
        sent_message = await message.answer(
            "🧠 Welcome back to NeuroLove! 💜\n\n"
            "Choose your matching type:\n"
            "- Random Match 🖤\n"
            "- Match by Interests 💜\n\n"
            "Both options will instantly connect you with active users! ⚡\n\n"
        "💜 For Interest-Based Matching: The quality of your match depends on how well you expressed yourself during registration. The more you shared about your interests and personality, the better your neural match will be!\n\n"
        "🖤 Our AI analyzes voice patterns that predict relationship success 3x better than visual attraction alone.\n\n"
        "💜 Be respectful and engaging in your conversations - users who receive positive ratings get priority in future matches!\n\n",
            reply_markup=main_menu_keyboard  # Используем клавиатуру с обычными кнопками
        )
        # Сохраняем ответ бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        await state.set_state(UserForm.edit_profile)
        return True
    else:
        # Перенаправляем на регистрацию
        return await start_command_handler(message, state)