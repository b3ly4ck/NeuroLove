import cv2
import os
import logging
import tempfile
import traceback

logger = logging.getLogger(__name__)

def detect_face_in_image(image_path):
    """
    Detects faces in an image using Haar Cascade.
    
    Args:
        image_path (str): Path to the image file
        
    Returns:
        tuple: (bool, int) - Face detected (True/False), Number of faces detected
    """
    logger.info(f"НАЧИНАЮ ПРОВЕРКУ ЛИЦА НА ФОТО: {image_path}")
    try:
        # Check if file exists
        if not os.path.exists(image_path):
            logger.error(f"Файл изображения не существует: {image_path}")
            return False, 0
            
        # Log file size
        file_size = os.path.getsize(image_path)
        logger.info(f"Размер файла изображения: {file_size} байт")
        
        # Load Haar Cascade classifier for face detection
        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        logger.info(f"Путь к каскаду Хаара: {cascade_path}")
        
        if not os.path.exists(cascade_path):
            logger.error(f"Файл каскада Хаара не найден: {cascade_path}")
            return False, 0
            
        face_cascade = cv2.CascadeClassifier(cascade_path)
        
        if face_cascade.empty():
            logger.error("Ошибка загрузки классификатора Haar Cascade")
            return False, 0
        
        # Read the image
        img = cv2.imread(image_path)
        if img is None:
            logger.error(f"Не удалось прочитать изображение: {image_path}")
            return False, 0
            
        logger.info(f"Размеры изображения: {img.shape[1]}x{img.shape[0]}")
        
        # Convert to grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # Detect faces
        logger.info("Начинаю поиск лиц на изображении...")
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
        
        # Check if faces were detected
        face_detected = len(faces) > 0
        
        if face_detected:
            logger.info(f"ЛИЦО ОБНАРУЖЕНО! Найдено лиц: {len(faces)}")
            for i, (x, y, w, h) in enumerate(faces):
                logger.info(f"Лицо #{i+1}: позиция=({x},{y}), размер={w}x{h}")
        else:
            logger.warning(f"ЛИЦО НЕ ОБНАРУЖЕНО на изображении {image_path}")
        
        return face_detected, len(faces)
    
    except Exception as e:
        logger.error(f"Ошибка при обнаружении лица: {e}")
        logger.error(traceback.format_exc())
        return False, 0

def detect_faces_in_video(video_path, check_interval=5):
    """
    Checks for faces in a video at specified time intervals.
    
    Args:
        video_path (str): Path to the video file
        check_interval (int): Interval in seconds to check for faces
        
    Returns:
        tuple: (bool, list) - All intervals have faces (True/False), List of intervals with face detection status
    """
    logger.info(f"НАЧИНАЮ ПРОВЕРКУ ЛИЦ В ВИДЕО: {video_path}")
    try:
        # Check if file exists
        if not os.path.exists(video_path):
            logger.error(f"Файл видео не существует: {video_path}")
            return False, []
            
        # Log file size
        file_size = os.path.getsize(video_path)
        logger.info(f"Размер видео файла: {file_size} байт")
        
        # Load Haar Cascade classifier
        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        logger.info(f"Путь к каскаду Хаара: {cascade_path}")
        
        if not os.path.exists(cascade_path):
            logger.error(f"Файл каскада Хаара не найден: {cascade_path}")
            return False, []
            
        face_cascade = cv2.CascadeClassifier(cascade_path)
        
        if face_cascade.empty():
            logger.error("Ошибка загрузки классификатора Haar Cascade")
            return False, []
        
        # Open the video
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            logger.error(f"Не удалось открыть видео: {video_path}")
            return False, []
        
        # Get video properties
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = total_frames / fps if fps > 0 else 0
        
        logger.info(f"Свойства видео: FPS={fps}, Всего кадров={total_frames}, Длительность={duration} секунд")
        
        # Calculate frames to check based on interval
        intervals = []
        all_intervals_have_faces = True
        
        logger.info(f"Буду проверять видео каждые {check_interval} секунд")
        
        for t in range(0, int(duration), check_interval):
            logger.info(f"Проверяю наличие лица на отметке {t} секунд...")
            
            # Set video position to t seconds
            frame_pos = int(t * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
            
            # Read frame
            ret, frame = cap.read()
            if not ret:
                logger.warning(f"Не удалось прочитать кадр на отметке {t} секунд")
                intervals.append((t, False))
                all_intervals_have_faces = False
                continue
            
            logger.info(f"Кадр на отметке {t} секунд: размеры={frame.shape[1]}x{frame.shape[0]}")
            
            # Convert to grayscale
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            
            # Detect faces
            faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))
            
            # Check if faces were detected at this interval
            face_detected = len(faces) > 0
            intervals.append((t, face_detected))
            
            if face_detected:
                logger.info(f"ЛИЦО ОБНАРУЖЕНО на отметке {t} секунд! Найдено лиц: {len(faces)}")
                for i, (x, y, w, h) in enumerate(faces):
                    logger.info(f"Лицо #{i+1}: позиция=({x},{y}), размер={w}x{h}")
            else:
                logger.warning(f"ЛИЦО НЕ ОБНАРУЖЕНО на отметке {t} секунд")
                all_intervals_have_faces = False
        
        # Release resources
        cap.release()
        
        if all_intervals_have_faces:
            logger.info("РЕЗУЛЬТАТ: Лицо обнаружено на всех проверенных интервалах видео")
        else:
            logger.warning("РЕЗУЛЬТАТ: Лицо отсутствует на некоторых интервалах видео")
            
        return all_intervals_have_faces, intervals
    except Exception as e:
        logger.error(f"Ошибка при проверке лиц в видео: {e}")
        logger.error(traceback.format_exc())
        return False, [] 