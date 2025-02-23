import asyncio
from bot import dp, bot
from handlers.is_registred import router

async def main():
    # Регистрируем все роутеры
    dp.include_router(router)
    
    # Запускаем бота
    try:
        await dp.start_polling(bot)
    except Exception as e:
        print(f"Ошибка: {e}")
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
