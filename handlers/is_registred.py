from aiogram import Router, types, F
from sqlalchemy.orm import Session
from db.users_db import SessionLocal, User, Message as DBMessage
from utils.message_cleaner import clean_messages

router = Router()

async def check_user_exists(user_id: int) -> bool:
    """Проверяет, зарегистрирован ли пользователь в базе данных"""
    with SessionLocal() as session:
        user = session.query(User).filter(
            User.user_id == user_id
        ).first()
        return user is not None


@router.message(F.text == "/start")
async def check_registration(message: types.Message):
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
    
    is_registered = await check_user_exists(message.from_user.id)
    
    if is_registered:
        sent_message = await message.answer("С возвращением! Вы уже зарегистрированы.")
        # Сохраняем ответ бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        return True
    else:
        sent_message = await message.answer("Похоже, вы еще не зарегистрированы. Пожалуйста, пройдите регистрацию.")
        # Сохраняем ответ бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        return False
