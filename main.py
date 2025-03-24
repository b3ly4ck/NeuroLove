import asyncio
from bot import dp, bot
from handlers.is_registred import router as reg_router
from handlers.voice_handler import router as voice_router
from handlers.image_handler import router as image_router
from handlers.video_processor import router as video_router
from handlers.default import router as default_router
from handlers.profile_viewer import router as profile_viewer_router, check_for_new_matches
from handlers.functions import router as functions_router
from db.users_db import Base, engine
import logging

# Создаем таблицы при запуске
Base.metadata.create_all(bind=engine)

# Периодическая задача для проверки новых матчей
async def scheduled_match_checker():
    while True:
        try:
            await check_for_new_matches()
        except Exception as e:
            print(f"Ошибка в планировщике матчей: {e}")
        # Проверяем каждые 30 секунд
        await asyncio.sleep(10)

async def main():
    # Регистрируем все роутеры
    dp.include_router(reg_router)
    dp.include_router(default_router)
    dp.include_router(functions_router)
    dp.include_router(voice_router)
    dp.include_router(image_router)
    dp.include_router(video_router)
    dp.include_router(profile_viewer_router)
    
    # Запускаем фоновую задачу для проверки матчей
    asyncio.create_task(scheduled_match_checker())
    
    # Запускаем бота
    try:
        await dp.start_polling(bot)
    except Exception as e:
        print(f"Ошибка: {e}")
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())