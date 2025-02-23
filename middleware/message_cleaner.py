from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware, Bot, types
from aiogram.types import Message
from db.users_db import SessionLocal, Message as DBMessage
import logging

logger = logging.getLogger(__name__)

class MessageCleanerMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: Dict[str, Any]
    ) -> Any:
        # Получаем бота из контекста
        bot: Bot = data['bot']
        chat_id = event.chat.id
        
        # Сохраняем оригинальный метод
        original_send_message = bot.send_message
        sent_message_ids = []

        async def send_message_wrapper(*args, **kwargs):
            message = await original_send_message(*args, **kwargs)
            logger.info(f"Бот отправил сообщение с ID: {message.message_id}")
            # Сохраняем сообщение бота
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=chat_id,
                    message_id=message.message_id
                )
                session.add(bot_message)
                session.commit()
            return message

        # Подменяем метод отправки сообщений
        bot.send_message = send_message_wrapper
        
        # Сохраняем текущее сообщение пользователя
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=chat_id,
                message_id=event.message_id
            )
            session.add(new_message)
            
            # Получаем все предыдущие сообщения
            old_messages = session.query(DBMessage).filter(
                DBMessage.user_id == chat_id,
                DBMessage.message_id != event.message_id
            ).all()
            
            # Удаляем старые сообщения
            for msg in old_messages:
                try:
                    await bot.delete_message(chat_id=chat_id, message_id=msg.message_id)
                    logger.info(f"Удалено сообщение {msg.message_id}")
                except Exception as e:
                    logger.error(f"Ошибка при удалении сообщения {msg.message_id}: {str(e)}")
                finally:
                    session.delete(msg)
            
            session.commit()

        # Обрабатываем текущее сообщение
        result = await handler(event, data)
        
        # Восстанавливаем оригинальный метод
        bot.send_message = original_send_message
        
        return result