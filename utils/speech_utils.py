import os
import logging
import asyncio
import tempfile
from aiogram import types
from aiogram.fsm.context import FSMContext
from utils.audio_transcription import transcribe_audio, transcribe_video

logger = logging.getLogger(__name__)

async def transcribe_voice_message(message: types.Message, state: FSMContext = None):
    """
    Transcribes a voice message and optionally saves it to the state.
    
    Args:
        message: The message containing the voice.
        state: Optional FSMContext to save the transcription to.
    
    Returns:
        str: The transcription text or None if failed.
    """
    if not message.voice:
        logger.warning("No voice message found in the message")
        return None
        
    try:
        # Create a temporary directory for the voice message
        with tempfile.TemporaryDirectory() as temp_dir:
            # Download the voice message
            file_id = message.voice.file_id
            file = await message.bot.get_file(file_id)
            file_path = os.path.join(temp_dir, f"{file_id}.ogg")
            
            await message.bot.download_file(file.file_path, file_path)
            
            # Check that the file was created successfully
            if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                logger.info(f"Voice message downloaded: {file_path}, size: {os.path.getsize(file_path)} bytes")
                
                # Transcribe the voice message
                transcription = await transcribe_audio(file_path)
                
                # Log the result, but don't show it to the user
                logger.info(f"Voice transcription: {transcription}")
                
                # Save transcription to state if available
                if state and transcription:
                    await state.update_data(voice_transcription=transcription)
                    logger.info(f"Transcription saved to user state for user {message.from_user.id}")
                
                return transcription
            else:
                logger.error(f"Error: Could not download voice message {file_id}")
                return None
    except Exception as e:
        logger.error(f"Error transcribing voice message: {e}")
        return None

async def transcribe_video_note(message: types.Message, state: FSMContext = None):
    """
    Transcribes a video note and optionally saves it to the state.
    
    Args:
        message: The message containing the video note.
        state: Optional FSMContext to save the transcription to.
    
    Returns:
        str: The transcription text or None if failed.
    """
    if not message.video_note:
        logger.warning("No video note found in the message")
        return None
        
    try:
        # Create a temporary directory for the video note
        with tempfile.TemporaryDirectory() as temp_dir:
            # Download the video note
            file_id = message.video_note.file_id
            file = await message.bot.get_file(file_id)
            file_path = os.path.join(temp_dir, f"{file_id}.mp4")
            
            await message.bot.download_file(file.file_path, file_path)
            
            # Check that the file was created successfully
            if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
                logger.info(f"Video note downloaded: {file_path}, size: {os.path.getsize(file_path)} bytes")
                
                # Transcribe the video note
                transcription = await transcribe_video(file_path)
                
                # Log the result, but don't show it to the user
                logger.info(f"Video note transcription: {transcription}")
                
                # Save transcription to state if available
                if state and transcription:
                    await state.update_data(video_note_transcription=transcription)
                    logger.info(f"Transcription saved to user state for user {message.from_user.id}")
                
                return transcription
            else:
                logger.error(f"Error: Could not download video note {file_id}")
                return None
    except Exception as e:
        logger.error(f"Error transcribing video note: {e}")
        return None 