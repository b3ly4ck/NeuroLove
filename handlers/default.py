from aiogram import types, Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import asyncio
import os
from aiogram.types import PhotoSize
import logging
from PIL import Image
from db.users_db import SessionLocal, Message as DBMessage, User
from utils.message_cleaner import clean_messages
from .voice_handler import handle_voice
from .image_handler import handle_photo
from handlers.video_processor import (
    process_video, 
    PICTURES_DIR, 
    VOICES_DIR, 
    OUTPUT_DIR
)
from aiogram.types import FSInputFile
from handlers.shared import UserForm, profile_completion_keyboard, main_menu_keyboard
import re
import tempfile
from utils.face_detection import detect_faces_in_video
from utils.nudity_detection import detect_nudity_in_video
from utils.stats import get_users_statistics
from bot import bot, ADMIN_ID, STATS_GROUP_ID, STATS_TOPIC_ID
from utils.speech_utils import transcribe_video_note, get_user_transcription, delete_user_transcriptions
from asyncio import Semaphore
from utils.bot_responses import *  # Импортируем все ответы бота

# В начало файла после импортов добавляем создание временных директорий
# Создаем временные директории
TEMP_DIR = tempfile.gettempdir()
VOICES_DIR = os.path.join(TEMP_DIR, 'voices')
PICTURES_DIR = os.path.join(TEMP_DIR, 'pictures')
OUTPUT_DIR = os.path.join(TEMP_DIR, 'output')

# Создаем директории если их нет
for dir_path in [VOICES_DIR, PICTURES_DIR, OUTPUT_DIR]:
    os.makedirs(dir_path, exist_ok=True)

logger = logging.getLogger(__name__)
router = Router()

# Глобальный семафор для контроля количества одновременных регистраций
REGISTRATION_SEMAPHORE = Semaphore(4)  # Ограничение в 4 потока (по числу ядер процессора)

# Функция для экранирования символов Markdown
def escape_md(text: str, ignore_chars: str = "") -> str:
    """
    Экранирует специальные символы Markdown V2, кроме указанных в ignore_chars.
    
    Args:
        text: Текст для экранирования
        ignore_chars: Строка символов, которые не нужно экранировать
        
    Returns:
        str: Текст с экранированными символами
    """
    # Список символов, которые нужно экранировать в Markdown V2
    special_chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    
    result = []
    for char in text:
        if char in special_chars and char not in ignore_chars:
            result.append('\\' + char)
        else:
            result.append(char)
    
    return ''.join(result)

heart_id = "\U0001FA77"
# Клавиатура для подтверждения совершеннолетия
is_adult_keyboard = types.InlineKeyboardMarkup(
    inline_keyboard=[
        [types.InlineKeyboardButton(text=BUTTON_YES_18, callback_data="adult_yes")],
        [types.InlineKeyboardButton(text=BUTTON_NO_18, callback_data="adult_no")]
    ]
)

# Клавиатура для выбора пола
gender_keyboard = types.InlineKeyboardMarkup(
    inline_keyboard=[
        [types.InlineKeyboardButton(text=BUTTON_FEMALE, callback_data="gender_female")],
        [types.InlineKeyboardButton(text=BUTTON_MALE, callback_data="gender_male")]
    ]
)

# Клавиатура для редактирования профиля
edit_profile_keyboard = types.InlineKeyboardMarkup(
    inline_keyboard=[
        [types.InlineKeyboardButton(text=BUTTON_EDIT_NAME, callback_data="edit_name")],
        [types.InlineKeyboardButton(text=BUTTON_EDIT_GENDER, callback_data="edit_gender")],
        [types.InlineKeyboardButton(text=BUTTON_EDIT_MEDIA, callback_data="edit_media")],
        [types.InlineKeyboardButton(text=BUTTON_DELETE_PROFILE, callback_data="delete_profile")],
        [types.InlineKeyboardButton(text=BUTTON_BACK_TO_MENU, callback_data="back_to_menu")]
    ]
)

# Функция для отправки сообщения с подтверждением возраста
async def show_age_confirmation(message: types.Message, state: FSMContext):
    """Отправляет сообщение с подтверждением возраста"""
    # Отправляем сообщение с запросом о возрасте
    sent_message = await message.answer(
        "Are you 18 years or older?",
        reply_markup=is_adult_keyboard
    )
    
    # Сохраняем сообщение бота в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    logger.info(f"Отправлено сообщение с подтверждением возраста пользователю {message.from_user.id}")

@router.message(Command("start"))
async def start_command_handler(message: types.Message, state: FSMContext):
    """Обработчик команды /start"""
    # Очищаем старые сообщения (кроме команды /start)
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Проверяем наличие username
    if not message.from_user.username:
        # Если username отсутствует, отправляем сообщение с инструкцией
        sent_message = await message.answer(ERROR_NO_USERNAME)
        
        # Сохраняем сообщение бота
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Не продолжаем регистрацию
        return
    
    # Отправляем приветственное сообщение
    sent_message = await message.answer(
        text=escape_md(WELCOME_MESSAGE, ignore_chars="*_"),
        reply_markup=is_adult_keyboard,
        parse_mode='MarkdownV2'
    )
    
    # Сохраняем сообщение бота
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=sent_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Устанавливаем состояние для ожидания ответа о возрасте
    await state.set_state(UserForm.is_adult)

@router.callback_query(UserForm.is_adult, F.data == "adult_yes")
async def process_adult_yes(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик подтверждения совершеннолетия"""
    try:
        # Проверяем наличие username
        if not callback.from_user.username:
            # Если username отсутствует, отправляем сообщение с инструкцией
            await callback.message.edit_text(ERROR_NO_USERNAME)
            
            # Сбрасываем состояние
            await state.clear()
            
            # Отвечаем на callback, чтобы убрать часы загрузки
            await callback.answer()
            return
        
        # Сохраняем ID пользователя и имя пользователя
        user_id = callback.from_user.id
        username = callback.from_user.username
        
        # Обновляем данные пользователя
        await state.update_data(is_adult=True, age=18, user_id=user_id, username=username)
        
        # Редактируем сообщение
        await callback.message.edit_text(
            text=escape_md(AGE_YES, ignore_chars="*_"),
            reply_markup=gender_keyboard,
            parse_mode='MarkdownV2'
        )
        
        # Устанавливаем состояние для ожидания выбора пола
        await state.set_state(UserForm.gender)
        
        # Отвечаем на callback, чтобы убрать часы загрузки
        await callback.answer()
    except Exception as e:
        logger.error(f"Error in process_adult_yes: {e}")
        await callback.answer("An error occurred. Please try again.", show_alert=True)

@router.callback_query(UserForm.is_adult, F.data == "adult_no")
async def process_adult_no(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик отказа от совершеннолетия"""
    try:
        # Редактируем сообщение
        await callback.message.edit_text(AGE_NO)
        
        # Сбрасываем состояние
        await state.clear()
        
        # Отвечаем на callback, чтобы убрать часы загрузки
        await callback.answer()
    except Exception as e:
        logger.error(f"Error in process_adult_no: {e}")
        await callback.answer("An error occurred. Please try again.", show_alert=True)

@router.callback_query(UserForm.gender)
async def process_gender_selection(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик выбора пола"""
    try:
        # Получаем выбранный пол
        gender_data = callback.data.split("_")[1]
        gender_map = {
            "female": "Female",
            "male": "Male"
        }
        gender = gender_map.get(gender_data, "Other")
        
        # Обновляем данные пользователя
        await state.update_data(gender=gender)
        
        # Редактируем сообщение
        await callback.message.edit_text(
            text=escape_md(GENDER_SELECTED, ignore_chars="*_"),
            parse_mode='MarkdownV2'
        )
        
        # Устанавливаем состояние для ожидания имени
        await state.set_state(UserForm.name)
        
        # Отвечаем на callback, чтобы убрать часы загрузки
        await callback.answer()
    except Exception as e:
        logger.error(f"Error in process_gender_selection: {e}")
        await callback.answer("An error occurred. Please try again.", show_alert=True)

@router.message(UserForm.name, F.text)
async def name_handler(message: types.Message, state: FSMContext):
    """Обработчик текстового сообщения с именем"""
    try:
        name = message.text.strip()
        
        # Проверяем, что имя не содержит цифр и имеет минимальную длину
        if len(name) < 2 or re.search(r'\d', name):
            await send_error_message(message, NAME_INVALID)
            return 
        
        # Если имя валидное, очищаем старые сообщения
        await clean_messages(message.bot, message.chat.id, message.message_id)
        
        # Сохраняем сообщение пользователя
        with SessionLocal() as session:
            new_message = DBMessage(
                user_id=message.chat.id,
                message_id=message.message_id
            )
            session.add(new_message)
            session.commit()
        
        await state.update_data(name=name)
        
        sent_message = await message.answer(
            text=escape_md(NAME_ACCEPTED, ignore_chars="*_"),
            parse_mode='MarkdownV2'
        )
        
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Устанавливаем состояние для ожидания медиа
        await state.set_state(UserForm.media)
    except Exception as e:
        logger.error(f"Error in name_handler: {e}")
        await message.answer("An error occurred. Please try again.")

# Обработчик голосовых сообщений в состоянии ввода имени
@router.message(UserForm.name, F.voice)
async def voice_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Please enter your name textually (not voice message)")

# Обработчик видеосообщений в состоянии ввода имени
@router.message(UserForm.name, F.video_note)
async def video_note_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Please enter your name textually (not video message)")

# Обработчик фото в состоянии ввода имени
@router.message(UserForm.name, F.photo)
async def photo_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Please enter your name textually (not photo)")

# Общий обработчик для всех остальных типов сообщений в состоянии ввода имени
@router.message(UserForm.name)
async def any_message_in_name_handler(message: types.Message, state: FSMContext):
    await send_error_message(message, "Please enter your name textually")

@router.message(UserForm.media)
async def media_handler(message: types.Message, state: FSMContext):
    # Сохраняем сообщение пользователя
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()

    if message.voice:
        # Транскрибируем голосовое сообщение
        try:
            from utils.speech_utils import transcribe_voice_message
            transcription_result = await transcribe_voice_message(message, state)
            
            # Проверяем формат результата
            if isinstance(transcription_result, tuple):
                # Новый формат: (текст, флаг_короткого_сообщения)
                transcription, is_too_short = transcription_result
                if is_too_short:
                    logger.info(f"Сообщение слишком короткое (менее 10 слов)")
                    # Отправляем временное сообщение
                    error_msg = await message.answer(MEDIA_SHORT)
                    # Ждем 5 секунд и удаляем сообщение
                    await asyncio.sleep(5)
                    try:
                        await error_msg.delete()
                        logger.info("Сообщение о коротком сообщении удалено")
                    except Exception as e:
                        logger.error(f"Ошибка при удалении сообщения о коротком сообщении: {e}")
                    return  # Прекращаем обработку, так как сообщение уже отправлено пользователю
            else:
                # Старый формат или None
                transcription = transcription_result
                
            if transcription:
                print(f"\n[ТРАНСКРИБАЦИЯ ГОЛОСА] Пользователь {message.from_user.id}: {transcription}\n")
            else:
                print(f"\n[ТРАНСКРИБАЦИЯ ГОЛОСА] Не удалось транскрибировать голосовое сообщение пользователя {message.from_user.id}\n")
        except Exception as e:
            logger.error(f"Ошибка при транскрибации голосового сообщения: {e}")
            print(f"\n[ТРАНСКРИБАЦИЯ ГОЛОСА] Ошибка: {str(e)}\n")
        
        # Используем существующий обработчик голосовых сообщений
        logger.info("Получено голосовое сообщение в media_handler")
        voice_processed = await handle_voice(message)
        
        if voice_processed:
            # Очищаем предыдущие сообщения перед отправкой нового
            await clean_messages(message.bot, message.chat.id, message.message_id)
            
            # Удаляем голосовое сообщение пользователя
            try:
                await message.delete()
                logger.info(f"Удалено голосовое сообщение пользователя: {message.message_id}")
            except Exception as e:
                logger.error(f"Ошибка при удалении голосового сообщения: {e}")
            
            # Получаем данные состояния для проверки
            data = await state.get_data()
            current_state = await state.get_state()
            logger.info(f"Текущее состояние при обработке голоса: {current_state}, Данные состояния: {data}")
            
            # Сохраняем информацию о файле в состоянии
            await state.update_data(
                media_type="voice",
                media_file_id=message.voice.file_id
            )
            logger.info(f"Информация о голосовом сообщении добавлена в состояние")
            
            # Проверяем наличие всех необходимых данных для создания профиля
            if 'name' not in data or 'gender' not in data:
                logger.warning(f"Недостаточно данных для создания профиля: {data}")
                missing_fields = []
                if 'name' not in data:
                    missing_fields.append("имя")
                if 'gender' not in data:
                    missing_fields.append("пол")
                
                missing_fields_str = ", ".join(missing_fields)
                warning_message = ERROR_MISSING_FIELDS.format(missing_fields_str)
                
                await message.answer(warning_message)
                
                # Возвращаемся к вопросу о возрасте и продолжаем стандартный поток
                await state.set_state(UserForm.is_adult)
                await show_age_confirmation(message, state)
                return
            
            # Запрашиваем фотографию
            photo_request = await message.answer(MEDIA_SUCCESS)
            
            # Сохраняем сообщение в БД
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=photo_request.message_id
                )
                session.add(bot_message)
                session.commit()
                
            # Устанавливаем состояние ожидания фото
            await state.set_state(UserForm.photo)
            return
        else:
            # Если обработка голосового сообщения не удалась
            error_message = await message.answer(ERROR_PROCESSING)
            
            # Сохраняем сообщение об ошибке в БД
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=error_message.message_id
                )
                session.add(bot_message)
                session.commit()
            return
    elif message.video_note:
        logger.info(f"Received video note from user {message.from_user.id}")
        
        try:
            video_note = message.video_note
            file = await message.bot.get_file(video_note.file_id)
            
            user_id = message.from_user.id
            video_path = os.path.join(TEMP_DIR, f"{user_id}_video_note.mp4")
            
            await message.bot.download_file(file.file_path, video_path)
            
            # Check for face in video
            processing_message = await message.answer(MEDIA_PROCESSING)
            
            # First check for inappropriate content
            is_safe, nsfw_intervals, nsfw_confidence = detect_nudity_in_video(video_path, check_interval=5)
            
            # Delete processing message in any case
            try:
                await processing_message.delete()
            except Exception as e:
                logger.error(f"Error deleting processing message: {e}")
            
            if not is_safe:
                # Delete user's video
                try:
                    await message.delete()
                    logger.info("Video without visible face deleted")
                except Exception as e:
                    logger.error(f"Error deleting video: {e}")
                
                # Send temporary error message
                error_msg = await message.answer(MEDIA_NO_FACE)
                
                # Wait 5 seconds and delete error message
                await asyncio.sleep(5)
                try:
                    await error_msg.delete()
                    logger.info("Error message deleted")
                except Exception as e:
                    logger.error(f"Error deleting error message: {e}")
                return
            
            # Только если видео безопасно, проверяем наличие лица
            all_intervals_have_faces, intervals, avg_confidence = detect_faces_in_video(video_path, check_interval=5)
            
            if not all_intervals_have_faces:
                # Delete user's video
                try:
                    await message.delete()
                    logger.info("Video without visible face deleted")
                except Exception as e:
                    logger.error(f"Error deleting video: {e}")
                
                # Send temporary error message
                error_msg = await message.answer(MEDIA_NO_FACE)
                
                # Wait 5 seconds and delete error message
                await asyncio.sleep(5)
                try:
                    await error_msg.delete()
                    logger.info("Error message deleted")
                except Exception as e:
                    logger.error(f"Error deleting error message: {e}")
                return
                
            # Видео прошло валидацию, теперь делаем транскрибацию
            try:
                from utils.speech_utils import transcribe_video_note
                transcription_result = await transcribe_video_note(message, state)
                
                # Проверяем формат результата
                if isinstance(transcription_result, tuple):
                    # Новый формат: (текст, флаг_короткого_сообщения)
                    transcription, is_too_short = transcription_result
                    if is_too_short:
                        logger.info(f"Сообщение слишком короткое (менее 10 слов)")
                        return  # Прекращаем обработку, так как сообщение уже отправлено пользователю
                else:
                    # Старый формат или None
                    transcription = transcription_result
                
                if transcription:
                    print(f"\n[ТРАНСКРИБАЦИЯ ВИДЕО] Пользователь {message.from_user.id}: {transcription}\n")
                else:
                    print(f"\n[ТРАНСКРИБАЦИЯ ВИДЕО] Не удалось транскрибировать видеосообщение пользователя {message.from_user.id}\n")
            except Exception as e:
                logger.error(f"Ошибка при транскрибации видеосообщения: {e}")
                print(f"\n[ТРАНСКРИБАЦИЯ ВИДЕО] Ошибка: {str(e)}\n")
            
            # Удаляем оригинальное видео перед отправкой анкеты
            try:
                await message.delete()
                logger.info("Original video message deleted after successful validation")
            except Exception as e:
                logger.error(f"Error deleting original video message: {e}")

            # Очищаем чат от предыдущих сообщений
            await clean_messages(message.bot, message.chat.id, message.message_id)
            logger.info("Chat cleared before sending video message and congratulations")

            # Отправляем видеосообщение пользователю
            try:
                video_file = FSInputFile(video_path)
                video_message = await message.answer_video_note(video_file)
                logger.info(f"Video message sent back to user: {video_message.message_id}")
                
                # Сохраняем сообщение в БД
                with SessionLocal() as session:
                    video_msg_db = DBMessage(
                        user_id=message.chat.id,
                        message_id=video_message.message_id
                    )
                    session.add(video_msg_db)
                    session.commit()
                
                # Сохраняем file_id в состоянии
                await state.update_data(video_file_id=video_note.file_id)
                logger.info(f"Video file_id saved to state: {video_note.file_id}")
            except Exception as e:
                logger.error(f"Error sending video message back to user: {e}")

            # Отправляем анкету
            await show_completion(message, state, "video_note", video_note.file_id)
        except Exception as e:
            # В случае любой ошибки тоже удаляем сообщение о процессе
            try:
                await processing_message.delete()
            except Exception as delete_error:
                logger.error(f"Ошибка при удалении сообщения о процессе: {delete_error}")
            raise e  # Перебрасываем исходную ошибку дальше
    elif message.text:
        # Сбрасываем состояние если это текстовое сообщение
        error_message = await message.answer("Please send a voice message or a circle video.")
        
        # Сохраняем сообщение об ошибке в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Удаляем сообщение пользователя
        try:
            await message.delete()
            logger.info(f"Удалено текстовое сообщение пользователя: {message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении текстового сообщения: {e}")
        
        # Ждем 5 секунд и удаляем сообщение об ошибке
        await asyncio.sleep(5)
        try:
            await error_message.delete()
            # Удаляем запись из БД
            with SessionLocal() as session:
                session.query(DBMessage).filter(
                    DBMessage.user_id == message.chat.id,
                    DBMessage.message_id == error_message.message_id
                ).delete()
                session.commit()
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения об ошибке: {e}")
    else:
        # Отправляем сообщение об ошибке
        error_message = await message.answer(
            "Please send either a voice message or a circle video."
        )
        
        # Сохраняем сообщение об ошибке в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Удаляем сообщение пользователя
        try:
            await message.delete()
            logger.info(f"Удалено сообщение пользователя: {message.message_id}")
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения пользователя: {e}")
        
        # Ждем 5 секунд и удаляем сообщение об ошибке
        await asyncio.sleep(5)
        try:
            await error_message.delete()
            # Удаляем запись из БД
            with SessionLocal() as session:
                session.query(DBMessage).filter(
                    DBMessage.user_id == message.chat.id,
                    DBMessage.message_id == error_message.message_id
                ).delete()
                session.commit()
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения об ошибке: {e}")

@router.message(UserForm.photo, F.photo)
async def process_photo_and_create_video(message: types.Message, state: FSMContext):
    # Сохраняем сообщение пользователя
    with SessionLocal() as session:
        new_message = DBMessage(
            user_id=message.chat.id,
            message_id=message.message_id
        )
        session.add(new_message)
        session.commit()
    
    # Обрабатываем фото
    logger.info("Получено фото в process_photo_and_create_video")
    photo_processed = await handle_photo(message)
    
    if not photo_processed:
        logger.warning("Фото не было обработано успешно")
        return
        
    data = await state.get_data()
    user_id = data.get('user_id', message.from_user.id)
    logger.info(f"Получены данные пользователя: user_id={user_id}")
    
    # Пути к файлам во временных директориях
    image_path = os.path.join(PICTURES_DIR, f"{user_id}.jpg")
    voice_path = os.path.join(VOICES_DIR, f"{user_id}.ogg")
    output_path = os.path.join(OUTPUT_DIR, f"{user_id}.mp4")
    
    logger.info(f"Пути к файлам: image={image_path}, voice={voice_path}, output={output_path}")
    
    # Проверяем наличие файлов
    if not os.path.exists(image_path):
        logger.error(f"Файл изображения не найден: {image_path}")
        error_message = await message.answer("Image file not found. Please send the photo again.")
        
        # Сохраняем сообщение об ошибке в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        return
    
    if not os.path.exists(voice_path):
        logger.error(f"Аудиофайл не найден: {voice_path}")
        error_message = await message.answer("Voice file not found. Please send the voice message again.")
        
        # Сохраняем сообщение об ошибке в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()
        return
    
    # Удаляем фотографию пользователя перед отправкой сообщения о создании видео
    try:
        await message.delete()
        logger.info(f"Удалено фото пользователя: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении фото пользователя: {e}")
    
    # Очищаем старые сообщения
    await clean_messages(message.bot, message.chat.id, message.message_id)
    
    # Отправляем сообщение о начале обработки
    processing_message = await message.answer("Creating your video message...")
    
    # Сохраняем сообщение о начале обработки
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=processing_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Создаем видео
    logger.info("Начинаю создание видео")
    video_created = await process_video(image_path, voice_path, output_path)
    
    if video_created and os.path.exists(output_path):
        logger.info(f"Видео успешно создано: {output_path}")
        
        # Удаляем сообщение "Creating your video message..."
        try:
            await processing_message.delete()
            logger.info(f"Удалено сообщение о создании видео: {processing_message.message_id}")
            
            # Удаляем запись из БД
            with SessionLocal() as session:
                session.query(DBMessage).filter(
                    DBMessage.user_id == message.chat.id,
                    DBMessage.message_id == processing_message.message_id
                ).delete()
                session.commit()
        except Exception as e:
            logger.error(f"Ошибка при удалении сообщения о создании видео: {e}")
        
        # Отправляем видео как видеозаметку
        try:
            logger.info(f"Отправляю видео пользователю")
            video_file = FSInputFile(output_path)
            video_message = await message.answer_video_note(video_file)
            logger.info(f"Видео успешно отправлено")
            
            # Сохраняем ID видеосообщения в состоянии пользователя
            await state.update_data(video_message_id=video_message.message_id)
            
            # Сохраняем пользователя и сообщения в БД
            with SessionLocal() as session:
                # Сохраняем пользователя
                new_user = User(
                    user_id=data['user_id'],
                    username=data.get('username'),
                    name=data['name'],
                    age=data['age'],
                    gender=data['gender'],
                    video_file_id=video_message.video_note.file_id
                )
                session.add(new_user)
                
                # Сохраняем видеосообщение
                video_msg_db = DBMessage(
                    user_id=message.chat.id,
                    message_id=video_message.message_id
                )
                session.add(video_msg_db)
                session.commit()
                logger.info(f"Данные пользователя сохранены в БД")
                
            # Вызываем show_completion для создания эмбединга
            await show_completion(message, state, "voice", video_message.video_note.file_id)
                
        except Exception as e:
            logger.error(f"Ошибка при отправке видео: {e}")
            error_message = await message.answer(f"Error sending video: {str(e)}")
            with SessionLocal() as session:
                bot_message = DBMessage(
                    user_id=message.chat.id,
                    message_id=error_message.message_id
                )
                session.add(bot_message)
                session.commit()
    else:
        logger.error(f"Ошибка при создании видео или файл не существует: {output_path}")
        error_message = await message.answer("An error occurred while creating video. Please try again.")
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=error_message.message_id
            )
            session.add(bot_message)
            session.commit()

async def show_completion(message: types.Message, state: FSMContext, file_type: str, file_id: str):
    """
    Завершает регистрацию пользователя, сохраняет профиль и отправляет подтверждение.
    """
    try:
        # Получаем данные состояния
        data = await state.get_data()
        user_id = data.get('user_id', message.from_user.id)
        
        # Создаем нового пользователя
        with SessionLocal() as session:
            new_user = User(
                user_id=user_id,
                username=data.get('username'),
                name=data['name'],
                gender=data['gender'],
                video_file_id=file_id
            )
            session.add(new_user)
            session.commit()
            
        # Отправляем информацию о профиле
        profile_info = escape_md(PROFILE_INFO.format(
            data['name'],
            data['gender']
        ), ignore_chars="*_")
        
        profile_message = await message.answer(
            text=profile_info,
            parse_mode='MarkdownV2'
        )
        
        # Сохраняем сообщение в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=profile_message.message_id
            )
            session.add(bot_message)
            session.commit()
            
        # Отправляем сообщение об успешном создании профиля
        completion_message = await message.answer(
            text=escape_md(REGISTRATION_COMPLETE, ignore_chars="*_"),
            parse_mode='MarkdownV2',
            reply_markup=profile_completion_keyboard
        )
        
        # Сохраняем сообщение в БД
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=message.chat.id,
                message_id=completion_message.message_id
            )
            session.add(bot_message)
            session.commit()
            
        # Отправляем уведомление в группу статистики
        try:
            stats = await get_users_statistics()
            notification = escape_md(NEW_PROFILE_NOTIFICATION.format(
                '👨' if data['gender'] == 'Male' else '👩',
                stats
            ), ignore_chars="*_")
            
            await bot.send_message(
                chat_id=STATS_GROUP_ID,
                message_thread_id=STATS_TOPIC_ID,
                text=notification,
                parse_mode='MarkdownV2'
            )
            logger.info(f"Уведомление о новом профиле отправлено в группу {STATS_GROUP_ID}")
        except Exception as e:
            logger.error(ERROR_NOTIFICATION.format(e))
            
        # Устанавливаем состояние редактирования профиля
        await state.set_state(UserForm.edit_profile)
        
    except Exception as e:
        logger.error(f"Ошибка при завершении регистрации: {e}")
        await message.answer(ERROR_PROFILE_CREATION)
        await state.clear()

# Обновляем обработчик редактирования профиля
@router.callback_query(F.data == "edit_profile")
async def edit_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик кнопки редактирования профиля"""
    try:
        # Редактируем сообщение
        await callback.message.edit_text(
            EDIT_PROFILE,
            reply_markup=edit_profile_keyboard
        )
        
        # Устанавливаем состояние редактирования профиля
        await state.set_state(UserForm.edit_profile)
        
        # Отвечаем на callback
        await callback.answer()
    except Exception as e:
        logger.error(f"Error in edit_profile_callback: {e}")
        await callback.answer("An error occurred. Please try again.", show_alert=True)

@router.callback_query(UserForm.edit_profile, F.data == "delete_profile")
async def delete_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик кнопки удаления профиля"""
    try:
        # Создаем клавиатуру для подтверждения
        confirm_keyboard = types.InlineKeyboardMarkup(
            inline_keyboard=[
                [types.InlineKeyboardButton(text="Yes, delete my profile", callback_data="confirm_delete")],
                [types.InlineKeyboardButton(text="No, keep my profile", callback_data="cancel_delete")]
            ]
        )
        
        # Редактируем сообщение
        await callback.message.edit_text(
            DELETE_PROFILE_CONFIRM,
            reply_markup=confirm_keyboard
        )
        
        # Устанавливаем состояние подтверждения удаления
        await state.set_state(UserForm.delete_confirmation)
        
        # Отвечаем на callback
        await callback.answer()
    except Exception as e:
        logger.error(f"Error in delete_profile_callback: {e}")
        await callback.answer("An error occurred. Please try again.", show_alert=True)

@router.callback_query(UserForm.delete_confirmation, F.data == "confirm_delete")
async def confirm_delete_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик подтверждения удаления профиля"""
    try:
        user_id = callback.from_user.id
        
        # Очищаем все сообщения бота в чате перед удалением профиля
        await clean_messages(callback.bot, callback.message.chat.id)
        
        # Удаляем сообщения пользователя
        with SessionLocal() as session:
            session.query(DBMessage).filter(DBMessage.user_id == user_id).delete()
            session.commit()
            
        # Удаляем эмбединги пользователя
        try:
            from utils.embeddings import get_embedding_manager
            embedding_manager = get_embedding_manager()
            result = embedding_manager.delete_user_embedding(user_id)
            logger.info(f"[ЭМБЕДИНГ] Удаление эмбединга для пользователя {user_id}: {'успешно' if result else 'не найден'}")
        except Exception as e:
            logger.error(f"[ЭМБЕДИНГ] Ошибка при удалении эмбединга: {e}")
            
        # Удаляем транскрипции пользователя
        try:
            from utils.speech_utils import delete_user_transcriptions
            result = delete_user_transcriptions(user_id)
            logger.info(f"[ТРАНСКРИПЦИЯ] Удаление транскрипций для пользователя {user_id}: {'успешно' if result else 'ошибка'}")
        except Exception as e:
            logger.error(f"[ТРАНСКРИПЦИЯ] Ошибка при удалении транскрипций: {e}")
        
        # Удаляем профиль пользователя
        with SessionLocal() as session:
            session.query(User).filter(User.user_id == user_id).delete()
            session.commit()
        
        # Отправляем новое сообщение вместо редактирования
        sent_message = await callback.bot.send_message(
            callback.message.chat.id,
            DELETE_PROFILE_SUCCESS
        )
        with SessionLocal() as session:
            bot_message = DBMessage(
                user_id=callback.message.chat.id,
                message_id=sent_message.message_id
            )
            session.add(bot_message)
            session.commit()
        
        # Сбрасываем состояние
        await state.clear()
        
    except Exception as e:
        logger.error(f"Error in confirm_delete_profile_callback: {e}")
        await callback.answer("An error occurred. Please try again.", show_alert=True)
    
    # Отвечаем на callback
    await callback.answer()

@router.callback_query(UserForm.delete_confirmation, F.data == "cancel_delete")
async def cancel_delete_profile_callback(callback: types.CallbackQuery, state: FSMContext):
    """Обработчик отмены удаления профиля"""
    try:
        # Редактируем сообщение
        await callback.message.edit_text(
            DELETE_PROFILE_CANCELLED,
            reply_markup=profile_completion_keyboard
        )
        
        # Возвращаемся к редактированию профиля
        await state.set_state(UserForm.edit_profile)
        
        # Отвечаем на callback
        await callback.answer()
    except Exception as e:
        logger.error(f"Error in cancel_delete_profile_callback: {e}")
        await callback.answer("An error occurred. Please try again.", show_alert=True)

async def send_error_message(message: types.Message, error_text: str):
    """Отправляет сообщение об ошибке, удаляет его через 2 секунды и удаляет сообщение пользователя"""
    # Удаляем сообщение пользователя с невалидной информацией
    try:
        await message.delete()
        logger.info(f"Удалено сообщение пользователя с невалидной информацией: {message.message_id}")
    except Exception as e:
        logger.error(f"Ошибка при удалении сообщения пользователя: {e}")
    
    # Отправляем сообщение об ошибке
    error_message = await message.answer(error_text)
    
    # Сохраняем сообщение об ошибке в БД
    with SessionLocal() as session:
        bot_message = DBMessage(
            user_id=message.chat.id,
            message_id=error_message.message_id
        )
        session.add(bot_message)
        session.commit()
    
    # Ждем 5 секунд и удаляем сообщение об ошибке
    await asyncio.sleep(5)
    try:
        await error_message.delete()
        # Удаляем запись из БД
        with SessionLocal() as session:
            session.query(DBMessage).filter(
                DBMessage.user_id == message.chat.id,
                DBMessage.message_id == error_message.message_id
            ).delete()
            session.commit()
    except Exception as e:
        logger.error(f"Ошибка при удалении сообщения об ошибке: {e}")

@router.message(Command("stats"))
async def stats_command(message: types.Message):
    """Обработчик команды /stats"""
    # Проверяем, что команда от администратора
    if message.from_user.id != ADMIN_ID:
        return
        
    stats = await get_users_statistics()
    await message.answer(STATS_MESSAGE.format(stats))

@router.my_chat_member()
async def chat_member_update(event: types.ChatMemberUpdated):
    """Обработчик добавления/удаления бота из чата"""
    # Проверяем, что бота добавили в группу
    if event.new_chat_member.status == "member":
        # Если добавил не админ - выходим из группы
        if event.from_user.id != ADMIN_ID:
            await bot.leave_chat(event.chat.id)
            return
            
        await bot.send_message(
            event.chat.id,
            "Bot successfully added to the group for statistics monitoring."
        )

@router.message(Command("test_topic"))
async def test_topic(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        sent_msg = await bot.send_message(
            chat_id=STATS_GROUP_ID,
            text="Test message"
        )
        await message.answer(f"Message sent. Topic ID: {sent_msg.message_thread_id}")
    except Exception as e:
        await message.answer(f"Error: {str(e)}")

def register_command_handlers(dp):
    dp.include_router(router)
    