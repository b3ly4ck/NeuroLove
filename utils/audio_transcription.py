import os
import logging
import asyncio
from moviepy.editor import VideoFileClip

logger = logging.getLogger(__name__)

# Initialize the ASR model lazily to avoid loading it unnecessarily
_asr_model = None

def get_asr_model():
    """Get or initialize the faster-whisper ASR model"""
    global _asr_model
    
    if _asr_model is None:
        try:
            from faster_whisper import WhisperModel
            # Используем faster-whisper с моделью whisper-small
            # Используем CPU вместо GPU
            # compute_type="int8" для экономии памяти и ускорения на CPU
            _asr_model = WhisperModel("small", device="cpu", compute_type="int8")
            logger.info("Faster-Whisper ASR model initialized successfully on CPU")
        except Exception as e:
            logger.error(f"Failed to initialize Faster-Whisper ASR model: {e}")
            return None
    
    return _asr_model

async def extract_audio_from_video(video_path):
    """Extract audio from video and return the path to the audio file"""
    try:
        if not os.path.exists(video_path):
            logger.error(f"Video file does not exist: {video_path}")
            return None
        
        # Create audio file path
        audio_path = f"{os.path.splitext(video_path)[0]}_audio.wav"
        
        # Extract audio from video in a separate thread to avoid blocking
        def _extract_audio():
            try:
                video = VideoFileClip(video_path)
                if video.audio is None:
                    logger.warning(f"Video has no audio track: {video_path}")
                    return None
                
                video.audio.write_audiofile(audio_path, verbose=False, logger=None)
                video.close()
                return audio_path
            except Exception as e:
                logger.error(f"Error extracting audio from video: {e}")
                return None
        
        # Run audio extraction in a separate thread
        result = await asyncio.to_thread(_extract_audio)
        
        if result:
            logger.info(f"Successfully extracted audio to: {audio_path}")
            return audio_path
        else:
            logger.error(f"Failed to extract audio from video: {video_path}")
            return None
            
    except Exception as e:
        logger.error(f"Unexpected error in extract_audio_from_video: {e}")
        return None

async def transcribe_audio(audio_path):
    """Transcribe audio file using Faster-Whisper model"""
    try:
        if not os.path.exists(audio_path):
            logger.error(f"Audio file does not exist: {audio_path}")
            return None
        
        # Get ASR model
        asr_model = get_asr_model()
        if asr_model is None:
            logger.error("ASR model not available")
            return None
        
        # Transcribe audio in a separate thread
        def _transcribe():
            try:
                # Используем параметры для ускорения транскрибирования:
                # - beam_size=1 (вместо 5 по умолчанию) для более быстрого вывода
                # - Убираем batch_size=8, так как он не поддерживается на CPU
                segments, info = asr_model.transcribe(
                    audio_path, 
                    beam_size=1,
                    temperature=0,
                    best_of=1,
                    vad_filter=True  # Добавляем фильтр голосовой активности для лучшего результата
                )
                
                # Собираем все сегменты в один текст
                transcription = " ".join([segment.text for segment in segments])
                return transcription.strip()
            except Exception as e:
                logger.error(f"Error during transcription: {e}")
                return None
        
        # Run transcription in a separate thread
        result = await asyncio.to_thread(_transcribe)
        
        if result:
            logger.info(f"Transcription result: {result}")
            return result
        else:
            logger.error(f"Transcription failed for: {audio_path}")
            return None
            
    except Exception as e:
        logger.error(f"Unexpected error in transcribe_audio: {e}")
        return None

async def transcribe_video(video_path):
    """Extract audio from video and transcribe it"""
    try:
        # Extract audio from video
        audio_path = await extract_audio_from_video(video_path)
        if not audio_path:
            logger.error(f"Не удалось извлечь аудио из видео: {video_path}")
            return None
        
        # Транскрибируем аудио
        logger.info(f"Начинаем транскрибацию аудио: {audio_path}")
        transcription = await transcribe_audio(audio_path)
        logger.info(f"Результат транскрибации: {transcription}")
        
        # Clean up temporary audio file
        try:
            if os.path.exists(audio_path):
                os.remove(audio_path)
                logger.info(f"Deleted temporary audio file: {audio_path}")
        except Exception as e:
            logger.warning(f"Failed to delete temporary audio file: {e}")
        
        return transcription
        
    except Exception as e:
        logger.error(f"Unexpected error in transcribe_video: {e}")
        return None 