from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, BigInteger, DateTime, UniqueConstraint, Boolean, LargeBinary, Float, Table, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime, timezone
from .database_config import DATABASE_URL
from sqlalchemy.sql import func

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
    user_id = Column(BigInteger, ForeignKey('users.user_id'))
    message_id = Column(BigInteger)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class ActiveUser(Base):
    __tablename__ = 'active_users'
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, ForeignKey('users.user_id'), unique=True)
    is_searching = Column(Boolean, default=False)
    search_type = Column(String, default="random")  # "random" или "interests"
    activated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

class ActiveMatch(Base):
    __tablename__ = 'active_matches'
    
    id = Column(Integer, primary_key=True)
    user1_id = Column(BigInteger, nullable=False)  # ID первого пользователя
    user2_id = Column(BigInteger, nullable=False)  # ID второго пользователя
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))  # Время создания матча
    ended_by_user_id = Column(BigInteger, nullable=True)  # ID пользователя, который закончил общение
    ended_at = Column(DateTime, nullable=True)  # Время окончания общения

class MatchHistory(Base):
    __tablename__ = 'match_history'
    
    id = Column(Integer, primary_key=True)
    user1_id = Column(BigInteger, ForeignKey('users.user_id'), nullable=False)
    user2_id = Column(BigInteger, ForeignKey('users.user_id'), nullable=False)
    matched_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    ended_by_user_id = Column(BigInteger, nullable=True)  # ID пользователя, который закончил общение
    ended_at = Column(DateTime, nullable=True)  # Время окончания общения
    
    # Отношения с таблицей пользователей
    user1 = relationship("User", foreign_keys=[user1_id])
    user2 = relationship("User", foreign_keys=[user2_id])

class UserRating(Base):
    __tablename__ = 'user_ratings'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, nullable=False)  # ID пользователя, которому поставили оценку
    rated_by_id = Column(BigInteger, nullable=False)  # ID пользователя, который поставил оценку
    rating = Column(Integer, nullable=False)  # Значение рейтинга от 1 до 5
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))  # Время выставления оценки
    
    __table_args__ = (
        UniqueConstraint('user_id', 'rated_by_id', name='uix_user_rated_by'),
    )

class UserEmbedding(Base):
    __tablename__ = 'user_embeddings'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False, unique=True)  # Связь с ID пользователя
    embedding_data = Column(LargeBinary, nullable=False)  # Бинарные данные эмбединга
    source_text = Column(String, nullable=True)  # Исходный текст, из которого создан эмбединг
    embedding_type = Column(String(50), nullable=False, default='voice')  # Тип эмбединга: voice, video
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))  # Время создания эмбединга
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))  # Время обновления эмбединга
    
    # Устанавливаем отношение с моделью User
    user = relationship("User", backref="embedding")
    
    def __repr__(self):
        return f"<UserEmbedding(user_id={self.user_id}, type={self.embedding_type}, updated_at={self.updated_at})>"

class UserTranscription(Base):
    __tablename__ = 'user_transcriptions'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, nullable=False, index=True)  # ID пользователя
    transcription_text = Column(String, nullable=False)  # Текст транскрипции
    media_type = Column(String(20), nullable=False)  # Тип медиа: voice, video_note
    media_file_id = Column(String(200), nullable=True)  # ID медиафайла в Telegram
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))  # Время создания транскрипции
    
    def __repr__(self):
        return f"<UserTranscription(user_id={self.user_id}, type={self.media_type}, created_at={self.created_at})>"

def get_random_profile(user_id: int) -> User:
    """Получает случайный профиль (исключая текущего пользователя)"""
    with SessionLocal() as session:
        # Получаем пол текущего пользователя
        current_user = session.query(User).filter(User.user_id == user_id).first()
        if not current_user:
            return None
        
        # Определяем противоположный пол
        target_gender = "Female" if current_user.gender == "Male" else "Male"
        
        # Получаем случайный профиль противоположного пола
        return session.query(User).filter(
            User.user_id != user_id,
            User.gender == target_gender
        ).order_by(func.random()).first()

def get_user(user_id: int) -> User:
    """Получает пользователя по ID"""
    with SessionLocal() as session:
        return session.query(User).filter(User.user_id == user_id).first()

def get_user_by_id(user_id: int) -> User:
    """Получает пользователя по ID"""
    with SessionLocal() as session:
        return session.query(User).filter(User.user_id == user_id).first()

# Создаем все таблицы в базе данных, если они еще не существуют
Base.metadata.create_all(engine)