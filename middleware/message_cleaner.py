from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware, Bot, types
from aiogram.types import Message
from db.users_db import SessionLocal, Message as DBMessage

class MessageCleanerMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: Dict[str, Any]
    ) -> Any:
        # Получаем бота из контекста
        bot: Bot = data['bot']
        
        # Сохраняем текущее сообщение
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=event.from_user.id,
                message_id=event.message_id
            )
            session.add(new_message)
            
            # Получаем предыдущие сообщения пользователя
            old_messages = session.query(DBMessage).filter(
                DBMessage.user_id == event.from_user.id,
                DBMessage.message_id != event.message_id
            ).all()
            
            # Удаляем старые сообщения из Telegram
            for msg in old_messages:
                try:
                    await bot.delete_message(
                        chat_id=event.from_user.id,
                        message_id=msg.message_id
                    )
                except Exception as e:
                    print(f"Не удалось удалить сообщение {msg.message_id}: {e}")
                
                # Удаляем запись из базы данных
                session.delete(msg)
            
            session.commit()

        # Обрабатываем текущее сообщение
        result = await handler(event, data)
        return result