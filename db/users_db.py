from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, BigInteger
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

DATABASE_URL = "postgresql://postgres:414444414444Bb!@localhost:5432/users_db"
engine = create_engine(DATABASE_URL)

SessionLocal = sessionmaker(bind=engine)

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'

    user_id = Column(BigInteger, primary_key=True)  # Telegram user ID
    username = Column(String(50), unique=True, nullable=False)  # Telegram username
    name = Column(String(100))
    age = Column(Integer)
    gender = Column(String)  # Добавьте это поле
    video_file_id = Column(String(200))  # ID видео в Telegram

class Message(Base):
    __tablename__ = 'messages'

    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger)  # Telegram chat/user ID
    message_id = Column(Integer)  # Telegram message ID 