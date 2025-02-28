import asyncio
from bot import dp, bot
from handlers.is_registred import router as reg_router
from handlers.voice_handler import router as voice_router
from handlers.image_handler import router as image_router
from handlers.video_processor import router as video_router
from handlers.default import router as default_router
from handlers.profile_viewer import router as profile_viewer_router
from handlers.functions import router as functions_router
from db.users_db import Base, engine
import logging

# Создаем таблицы при запуске
Base.metadata.create_all(bind=engine)

async def main():
    # Регистрируем все роутеры
    dp.include_router(reg_router)
    dp.include_router(default_router)
    dp.include_router(functions_router)
    dp.include_router(voice_router)
    dp.include_router(image_router)
    dp.include_router(video_router)
    dp.include_router(profile_viewer_router)
    
    # Запускаем бота
    try:
        await dp.start_polling(bot)
    except Exception as e:
        print(f"Ошибка: {e}")
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())