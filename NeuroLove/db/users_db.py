from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, BigInteger, DateTime, UniqueConstraint, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import datetime
from .database_config import DATABASE_URL

engine = create_engine(DATABASE_URL)

SessionLocal = sessionmaker(bind=engine)

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'

    user_id = Column(BigInteger, primary_key=True)  # Telegram user ID
    username = Column(String(50), nullable=True)  # Telegram username, убираем unique=True
    name = Column(String(100))
    age = Column(Integer)
    gender = Column(String)  # Добавьте это поле
    video_file_id = Column(String(200))  # ID видео в Telegram

class Message(Base):
    __tablename__ = 'messages'

    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger)  # Telegram chat/user ID
    message_id = Column(Integer)  # Telegram message ID

class ViewedProfile(Base):
    __tablename__ = 'viewed_profiles'

    id = Column(Integer, primary_key=True)
    viewer_id = Column(BigInteger, nullable=False)  # ID пользователя, который просматривает
    viewed_id = Column(BigInteger, nullable=False)  # ID пользователя, которого просмотрели
    viewed_at = Column(DateTime, default=datetime.datetime.utcnow)  # Время просмотра
    
    # Создаем уникальный индекс, чтобы пара viewer_id и viewed_id была уникальной
    __table_args__ = (
        UniqueConstraint('viewer_id', 'viewed_id', name='uix_viewer_viewed'),
    ) 

class Like(Base):
    __tablename__ = 'likes'

    id = Column(Integer, primary_key=True)
    liker_id = Column(BigInteger, nullable=False)  # ID пользователя, который ставит лайк
    liked_id = Column(BigInteger, nullable=False)  # ID пользователя, которому поставили лайк
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    __table_args__ = (
        UniqueConstraint('liker_id', 'liked_id', name='uix_liker_liked'),
    ) 

class ActiveUser(Base):
    __tablename__ = 'active_users'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, nullable=False, unique=True)  # ID активного пользователя
    is_searching = Column(Boolean, default=True)  # Флаг активного поиска
    search_type = Column(String, default="random")  # Тип поиска: random, interests
    activated_at = Column(DateTime, default=datetime.datetime.utcnow)  # Время активации поиска

class ActiveMatch(Base):
    __tablename__ = 'active_matches'
    
    id = Column(Integer, primary_key=True)
    user1_id = Column(BigInteger, nullable=False)  # ID первого пользователя
    user2_id = Column(BigInteger, nullable=False)  # ID второго пользователя
    created_at = Column(DateTime, default=datetime.datetime.utcnow)  # Время создания матча
    ended_by_user_id = Column(BigInteger, nullable=True)  # ID пользователя, который закончил общение
    ended_at = Column(DateTime, nullable=True)  # Время окончания общения

class MatchHistory(Base):
    __tablename__ = 'match_history'
    
    id = Column(Integer, primary_key=True)
    user1_id = Column(BigInteger, nullable=False)  # ID первого пользователя
    user2_id = Column(BigInteger, nullable=False)  # ID второго пользователя
    matched_at = Column(DateTime, default=datetime.datetime.utcnow)  # Время создания матча
    ended_by_user_id = Column(BigInteger, nullable=True)  # ID пользователя, который закончил общение
    ended_at = Column(DateTime, nullable=True)  # Время окончания общения

class UserRating(Base):
    __tablename__ = 'user_ratings'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, nullable=False)  # ID пользователя, которому поставили оценку
    rated_by_id = Column(BigInteger, nullable=False)  # ID пользователя, который поставил оценку
    rating = Column(Integer, nullable=False)  # Значение рейтинга от 1 до 5
    created_at = Column(DateTime, default=datetime.datetime.utcnow)  # Время выставления оценки
    
    __table_args__ = (
        UniqueConstraint('user_id', 'rated_by_id', name='uix_user_rated_by'),
    )