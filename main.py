import asyncio
import logging
from aiogram import Bot, Dispatcher
from handlers.is_registred import router

# Замените на свой токен
TOKEN = "7773870745:AAE4EozXJ3FH3lhNeZZC1KSujlQGRsv3QhA"

async def main():
    # Включаем логирование
    logging.basicConfig(level=logging.INFO)
    
    # Инициализируем бота и диспетчер
    bot = Bot(token=TOKEN)
    dp = Dispatcher()
    
    # Регистрируем роутер
    dp.include_router(router)
    
    # Запускаем бота
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
