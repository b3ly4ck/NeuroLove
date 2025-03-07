import os
from dotenv import load_dotenv

load_dotenv()

# Get database URL from environment variable or use default
DATABASE_URL = os.getenv('DATABASE_URL', "postgresql://postgres:414444414444Bb!@localhost:5432/users_db")

# Fix for Heroku PostgreSQL URL
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1) 