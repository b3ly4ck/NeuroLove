import os
import logging
import asyncio
from moviepy.editor import VideoFileClip

logger = logging.getLogger(__name__)

# Initialize the ASR pipeline lazily to avoid loading it unnecessarily
_asr_pipeline = None

def get_asr_pipeline():
    """Get or initialize the ASR pipeline"""
    global _asr_pipeline
    
    if _asr_pipeline is None:
        try:
            from transformers import pipeline
            _asr_pipeline = pipeline("automatic-speech-recognition", model="openai/whisper-small")
            logger.info("ASR pipeline initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize ASR pipeline: {e}")
            return None
    
    return _asr_pipeline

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
    """Transcribe audio file using Whisper model"""
    try:
        if not os.path.exists(audio_path):
            logger.error(f"Audio file does not exist: {audio_path}")
            return None
        
        # Get ASR pipeline
        asr_pipeline = get_asr_pipeline()
        if asr_pipeline is None:
            logger.error("ASR pipeline not available")
            return None
        
        # Transcribe audio in a separate thread
        def _transcribe():
            try:
                return asr_pipeline(audio_path)
            except Exception as e:
                logger.error(f"Error during transcription: {e}")
                return None
        
        # Run transcription in a separate thread
        result = await asyncio.to_thread(_transcribe)
        
        if result:
            transcription = result.get("text", "").strip()
            logger.info(f"Transcription result: {transcription}")
            return transcription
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
            return None
        
        # Transcribe audio
        transcription = await transcribe_audio(audio_path)
        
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