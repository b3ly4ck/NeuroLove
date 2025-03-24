from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, BigInteger, DateTime, UniqueConstraint, Boolean, LargeBinary
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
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

class UserEmbedding(Base):
    __tablename__ = 'user_embeddings'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, ForeignKey('users.user_id', ondelete='CASCADE'), nullable=False, unique=True)  # Связь с ID пользователя
    embedding_data = Column(LargeBinary, nullable=False)  # Бинарные данные эмбединга
    source_text = Column(String, nullable=True)  # Исходный текст, из которого создан эмбединг
    embedding_type = Column(String(50), nullable=False, default='voice')  # Тип эмбединга: voice, video
    created_at = Column(DateTime, default=datetime.datetime.utcnow)  # Время создания эмбединга
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)  # Время обновления эмбединга
    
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
    created_at = Column(DateTime, default=datetime.datetime.utcnow)  # Время создания транскрипции
    
    def __repr__(self):
        return f"<UserTranscription(user_id={self.user_id}, type={self.media_type}, created_at={self.created_at})>"

# Создаем все таблицы в базе данных, если они еще не существуют
Base.metadata.create_all(engine)