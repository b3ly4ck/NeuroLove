import cv2
import os
import logging
import traceback
from ifnude import detect

logger = logging.getLogger(__name__)

# Минимальный порог уверенности для определения неприемлемого контента
MIN_CONFIDENCE_THRESHOLD = 0.7

def detect_nudity_in_image(image_path):
    """
    Detects inappropriate content in an image using ifnude.
    
    Args:
        image_path (str): Path to the image file
        
    Returns:
        tuple: (bool, float, list) - Is safe (True/False), Highest confidence, Detected objects
    """
    logger.info(f"STARTING INAPPROPRIATE CONTENT CHECK IN IMAGE: {image_path}")
    
    try:
        # Проверяем существование файла
        if not os.path.exists(image_path):
            logger.error(f"Image file does not exist: {image_path}")
            return False, 1.0, []
            
        # Логируем размер файла
        file_size = os.path.getsize(image_path)
        logger.info(f"Image file size: {file_size} bytes")
        
        # Определяем неприемлемый контент
        detections = detect(image_path, mode="fast")
        
        if not detections:
            logger.info("No inappropriate content detected")
            return True, 0.0, []
        
        # Находим максимальную уверенность среди всех обнаружений
        max_confidence = max(det['score'] for det in detections)
        
        # Если уверенность выше порога, считаем изображение небезопасным
        is_safe = max_confidence < MIN_CONFIDENCE_THRESHOLD
        
        if not is_safe:
            logger.warning(f"Inappropriate content detected! Maximum confidence: {max_confidence:.4f}")
        else:
            logger.info(f"Image is safe. Maximum confidence: {max_confidence:.4f}")
        
        return is_safe, max_confidence, detections
        
    except Exception as e:
        logger.error(f"Ошибка при проверке изображения: {e}")
        logger.error(traceback.format_exc())
        return False, 1.0, []  # В случае ошибки считаем изображение небезопасным

def detect_nudity_in_video(video_path, check_interval=1):
    """
    Checks video frames for inappropriate content at specified intervals.
    
    Args:
        video_path (str): Path to the video file
        check_interval (int): Interval in seconds to check frames
        
    Returns:
        tuple: (bool, list, float) - All frames are safe (True/False), 
                                    List of intervals with detection status,
                                    Average confidence across all intervals
    """
    logger.info(f"STARTING INAPPROPRIATE CONTENT CHECK IN VIDEO: {video_path}")
    
    try:
        if not os.path.exists(video_path):
            logger.error(f"Video file does not exist: {video_path}")
            return False, [], 1.0
            
        # Открываем видео
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            logger.error(f"Failed to open video: {video_path}")
            return False, [], 1.0
        
        # Получаем свойства видео
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = total_frames / fps if fps > 0 else 0
        
        logger.info(f"Video properties: FPS={fps}, Total frames={total_frames}, Duration={duration} seconds")
        
        intervals = []
        all_frames_safe = True
        total_confidence = 0.0
        frames_checked = 0
        
        import tempfile
        with tempfile.TemporaryDirectory() as temp_dir:
            for t in range(0, int(duration), check_interval):
                logger.info(f"Проверяю кадр на отметке {t} секунд...")
                
                # Устанавливаем позицию видео
                frame_pos = int(t * fps)
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
                
                # Читаем кадр
                ret, frame = cap.read()
                if not ret:
                    logger.warning(f"Не удалось прочитать кадр на отметке {t} секунд")
                    intervals.append((t, False, 1.0))
                    all_frames_safe = False
                    continue
                
                # Сохраняем кадр во временный файл
                frame_path = os.path.join(temp_dir, f"frame_{t}.jpg")
                cv2.imwrite(frame_path, frame)
                
                # Проверяем кадр
                is_safe, confidence, detections = detect_nudity_in_image(frame_path)
                
                if not is_safe:
                    logger.warning(f"Обнаружен неприемлемый контент на отметке {t} секунд")
                    all_frames_safe = False
                    
                intervals.append((t, is_safe, confidence))
                total_confidence += confidence
                frames_checked += 1
                
                # Если найден неприемлемый контент, можно прервать проверку
                if not is_safe:
                    break
        
        cap.release()
        
        # Рассчитываем среднюю уверенность
        avg_confidence = total_confidence / frames_checked if frames_checked > 0 else 1.0
        
        if all_frames_safe:
            logger.info(f"Video is safe. Average confidence: {avg_confidence:.4f}")
        else:
            logger.warning(f"Video contains inappropriate content. Average confidence: {avg_confidence:.4f}")
            
        return all_frames_safe, intervals, avg_confidence
        
    except Exception as e:
        logger.error(f"Ошибка при проверке видео: {e}")
        logger.error(traceback.format_exc())
        return False, [], 1.0 