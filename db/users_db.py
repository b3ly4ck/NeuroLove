from sqlalchemy import create_engine, Column, Integer, String
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.orm import sessionmaker


# Заменяем старый declarative_base() на новый стиль
class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = 'users'

    user_id = Column(Integer, primary_key=True)  # Telegram user ID
    username = Column(String(50), unique=True, nullable=False)  # Telegram username
    name = Column(String(100))
    age = Column(Integer)
    video_file_id = Column(String(200))  # ID видео в Telegram


# Создаем подключение к базе данных
DATABASE_URL = "postgresql://postgres:414444414444Bb!@localhost:5432/users_db"
engine = create_engine(DATABASE_URL)

# Создаем таблицы
Base.metadata.create_all(engine)

# Создаем сессию
SessionLocal = sessionmaker(bind=engine) 