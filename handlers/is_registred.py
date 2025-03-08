from aiogram import Router, types, F
from db.users_db import SessionLocal, User, Message as DBMessage
from utils.message_cleaner import clean_messages
from aiogram.fsm.context import FSMContext
from .default import start_command_handler, UserForm, profile_completion_keyboard, main_menu_keyboard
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


@router.message(F.text == "/start")
async def check_registration(message: types.Message, state: FSMContext):
    """Обработчик команды /start для проверки регистрации пользователя"""
    # Проверяем, существует ли пользователь
    is_registered = await check_user_exists(message.from_user.id)
    
    # Если пользователь новый (не зарегистрирован), отправляем приветственное сообщение
    if not is_registered:
        # Отправляем приветственное сообщение "You are welcome"
        # Это сообщение НЕ сохраняем в БД и НЕ удаляем в дальнейшем
        await message.answer("You are welcome")
    
    # Пытаемся удалить текущее сообщение с командой /start
    try:
        await message.delete()
    except Exception as e:
        logger.error(f"Ошибка при удалении сообщения с командой /start: {e}")
    
    # Удаляем предыдущие сообщения (кроме приветственного "You are welcome")
    await clean_messages(message.bot, message.chat.id, None)
    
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
    
    # Если пользователь существует, показываем приветствие
    if is_registered:
        sent_message = await message.answer(
            "Welcome back! You are already registered.",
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