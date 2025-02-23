from aiogram import Router, types, F
from sqlalchemy.orm import Session
from db.users_db import SessionLocal, User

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
    is_registered = await check_user_exists(message.from_user.id)
    
    if is_registered:
        await message.bot.send_message(
            chat_id=message.chat.id,
            text="С возвращением! Вы уже зарегистрированы."
        )
        return True
    else:
        await message.bot.send_message(
            chat_id=message.chat.id,
            text="Похоже, вы еще не зарегистрированы. Пожалуйста, пройдите регистрацию."
        )
        return False
