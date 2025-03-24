import os
from dotenv import load_dotenv

load_dotenv()

# Используем SQLite вместо PostgreSQL
DATABASE_URL = "sqlite:///./bot_database.db"

# Fix for Heroku PostgreSQL URL
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1) 