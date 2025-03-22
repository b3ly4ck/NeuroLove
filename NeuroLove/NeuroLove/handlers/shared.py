from aiogram.fsm.state import State, StatesGroup
from aiogram import types
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

# MODELS SHARED BETWEEN HANDLERES

class UserForm(StatesGroup):
    # Account info
    username = State()
    user_id = State()
    # User info 
    is_adult = State()
    gender = State()
    name = State()
    media = State()
    photo = State()
    # Bot states
    edit_profile = State()  # New state for editing profile, will add more fi
    delete_confirmation = State()
    viewing_profiles = State()  # New state for viewing profiles

# Gender keyboard
gender_keyboard = types.ReplyKeyboardMarkup(
    keyboard=[
        [types.KeyboardButton(text="Female")],
        [types.KeyboardButton(text="Male")],
        [types.KeyboardButton(text="Other")]
    ],
    resize_keyboard=True,
    one_time_keyboard=True
)

# Profile completion keyboard
profile_completion_keyboard = types.InlineKeyboardMarkup(
    inline_keyboard=[
        [types.InlineKeyboardButton(text="Meet New People", callback_data="meet_people")],
        [types.InlineKeyboardButton(text="View Profile", callback_data="view_profile")],
    ]
)

# Edit profile keyboard
edit_profile_keyboard = types.ReplyKeyboardMarkup(
    keyboard=[
        [types.KeyboardButton(text="Edit Name")],
        [types.KeyboardButton(text="Edit Age")],
        [types.KeyboardButton(text="Edit Gender")],
        [types.KeyboardButton(text="Edit Media")]
    ],
    resize_keyboard=True,
    one_time_keyboard=True
)

# Основная клавиатура для главного меню (обычные кнопки)
main_menu_keyboard = types.ReplyKeyboardMarkup(
    keyboard=[
        [types.KeyboardButton(text="Meet New People"), types.KeyboardButton(text="View My Profile")]
    ],
    resize_keyboard=True
)