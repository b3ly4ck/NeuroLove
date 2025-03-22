from db.users_db import SessionLocal, User
from sqlalchemy import func

async def get_users_statistics() -> str:
    """Получение статистики пользователей"""
    with SessionLocal() as session:
        # Общее количество пользователей
        total_users = session.query(func.count(User.user_id)).scalar()
        
        # Количество по полу
        gender_stats = session.query(
            User.gender,
            func.count(User.user_id)
        ).group_by(User.gender).all()
        
        # Формируем статистику
        gender_dict = dict(gender_stats)
        males = gender_dict.get('Male', 0)
        females = gender_dict.get('Female', 0)
        
        return (
            "📊 Dating Bot Statistics\n\n"
            f"Total profiles: {total_users}\n"
            f"👨 Men: {males}\n"
            f"👩 Women: {females}\n"
            f"Ratio W/M: {females/males:.2f}" if males > 0 else "∞"
        ) 