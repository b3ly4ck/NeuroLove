from db.users_db import SessionLocal, Message as DBMessage
import logging

logger = logging.getLogger(__name__)

async def clean_messages(bot, chat_id: int, exclude_message_id: int = None):
    """Удаляет предыдущие сообщения пользователя и бота"""
    with SessionLocal() as session:
        # Получаем все предыдущие сообщения
        query = session.query(DBMessage).filter(DBMessage.user_id == chat_id)
        if exclude_message_id:
            query = query.filter(DBMessage.message_id != exclude_message_id)
        old_messages = query.all()
        
        # Удаляем сообщения
        for msg in old_messages:
            try:
                await bot.delete_message(chat_id=chat_id, message_id=msg.message_id)
                logger.info(f"Удалено сообщение {msg.message_id}")
            except Exception as e:
                logger.error(f"Ошибка при удалении сообщения {msg.message_id}: {str(e)}")
            finally:
                session.delete(msg)
        
        session.commit() 