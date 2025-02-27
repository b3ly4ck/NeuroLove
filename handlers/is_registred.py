from aiogram import Router, types, F
from db.users_db import SessionLocal, User, Message as DBMessage
from utils.message_cleaner import clean_messages
from aiogram.fsm.context import FSMContext
from .default import start_command_handler, UserForm, profile_completion_keyboard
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
    # Удаляем предыдущие сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Сохраняем текущее сообщение
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()
    
    # Проверяем, существует ли пользователь
    is_registered = await check_user_exists(message.from_user.id)
    
    # Если пользователь существует, показываем приветствие
    if is_registered:
        sent_message = await message.answer(
            "С возвращением! Вы уже зарегистрированы.",
            reply_markup=profile_completion_keyboard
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