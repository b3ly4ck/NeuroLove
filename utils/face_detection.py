import cv2
import os
import logging
import tempfile
import traceback
from deepface import DeepFace

logger = logging.getLogger(__name__)

# Выбираем бэкенд для детекции лиц из DeepFace
DETECTOR_BACKEND = 'fastmtcnn'

# Минимальная уверенность для детекции лица (в процентах от площади изображения)
# Лицо должно занимать как минимум 3% площади изображения
MIN_CONFIDENCE_THRESHOLD = 0.03

def detect_face_in_image(image_path):
    """
    Detects faces in an image using DeepFace.
    
    Args:
        image_path (str): Path to the image file
        
    Returns:
        tuple: (bool, int, float) - Face detected (True/False), Number of faces detected, Confidence
    """
    logger.info(f"НАЧИНАЮ ПРОВЕРКУ ЛИЦА НА ФОТО: {image_path}")
    try:
        # Check if file exists
        if not os.path.exists(image_path):
            logger.error(f"Файл изображения не существует: {image_path}")
            return False, 0, 0.0
            
        # Log file size
        file_size = os.path.getsize(image_path)
        logger.info(f"Размер файла изображения: {file_size} байт")
        
        # Read image to get dimensions for confidence calculation
        img = cv2.imread(image_path)
        if img is None:
            logger.error(f"Не удалось прочитать изображение: {image_path}")
            return False, 0, 0.0
            
        img_height, img_width = img.shape[:2]
        img_area = img_height * img_width
        logger.info(f"Размеры изображения: {img_width}x{img_height}")
        
        # Detect faces using DeepFace
        logger.info("Начинаю поиск лиц на изображении с помощью DeepFace...")
        try:
            face_objs = DeepFace.extract_faces(
                img_path=image_path,
                detector_backend=DETECTOR_BACKEND,
                align=False
            )
            
            if len(face_objs) > 0:
                # Рассчитываем среднюю уверенность на основе размера обнаруженных лиц
                total_confidence = 0.0
                for face_obj in face_objs:
                    face = face_obj['face']
                    face_h, face_w = face.shape[:2]
                    face_area = face_h * face_w
                    # Уверенность - это отношение площади лица к площади изображения
                    face_confidence = face_area / img_area
                    total_confidence += face_confidence
                
                avg_confidence = total_confidence / len(face_objs)
                
                # Проверяем, достаточно ли высока уверенность
                if avg_confidence < MIN_CONFIDENCE_THRESHOLD:
                    logger.warning(f"Лицо обнаружено, но уверенность слишком низкая: {avg_confidence:.4f} < {MIN_CONFIDENCE_THRESHOLD}")
                    return False, len(face_objs), avg_confidence
                
                logger.info(f"ЛИЦО ОБНАРУЖЕНО! Найдено лиц: {len(face_objs)}, Уверенность: {avg_confidence:.4f}")
                for i, face_obj in enumerate(face_objs):
                    face = face_obj['face']
                    face_h, face_w = face.shape[:2]
                    facial_area = face_obj.get('facial_area', {})
                    x = facial_area.get('x', 0)
                    y = facial_area.get('y', 0)
                    w = facial_area.get('w', face_w)
                    h = facial_area.get('h', face_h)
                    logger.info(f"Лицо #{i+1}: позиция=({x},{y}), размер={w}x{h}")
                
                return True, len(face_objs), avg_confidence
            else:
                logger.warning(f"ЛИЦО НЕ ОБНАРУЖЕНО на изображении {image_path}")
                return False, 0, 0.0
        except Exception as e:
            logger.error(f"Ошибка при использовании DeepFace: {e}")
            logger.error(traceback.format_exc())
            return False, 0, 0.0
    
    except Exception as e:
        logger.error(f"Ошибка при обнаружении лица: {e}")
        logger.error(traceback.format_exc())
        return False, 0, 0.0

def detect_faces_in_video(video_path, check_interval=5):
    """
    Checks for faces in a video at specified time intervals using DeepFace.
    
    Args:
        video_path (str): Path to the video file
        check_interval (int): Interval in seconds to check for faces
        
    Returns:
        tuple: (bool, list, float) - All intervals have faces (True/False), 
                                 List of intervals with face detection status,
                                 Average confidence across all intervals
    """
    logger.info(f"НАЧИНАЮ ПРОВЕРКУ ЛИЦ В ВИДЕО: {video_path}")
    try:
        # Check if file exists
        if not os.path.exists(video_path):
            logger.error(f"Файл видео не существует: {video_path}")
            return False, [], 0.0
            
        # Log file size
        file_size = os.path.getsize(video_path)
        logger.info(f"Размер видео файла: {file_size} байт")
        
        # Open the video
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            logger.error(f"Не удалось открыть видео: {video_path}")
            return False, [], 0.0
        
        # Get video properties
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        duration = total_frames / fps if fps > 0 else 0
        
        logger.info(f"Свойства видео: FPS={fps}, Всего кадров={total_frames}, Длительность={duration} секунд")
        
        # Calculate frames to check based on interval
        intervals = []
        all_intervals_have_faces = True
        total_confidence = 0.0
        intervals_with_faces = 0
        
        logger.info(f"Буду проверять видео каждые {check_interval} секунд")
        
        # Создаем временную директорию для хранения кадров
        with tempfile.TemporaryDirectory() as temp_dir:
            for t in range(0, int(duration), check_interval):
                logger.info(f"Проверяю наличие лица на отметке {t} секунд...")
                
                # Set video position to t seconds
                frame_pos = int(t * fps)
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_pos)
                
                # Read frame
                ret, frame = cap.read()
                if not ret:
                    logger.warning(f"Не удалось прочитать кадр на отметке {t} секунд")
                    intervals.append((t, False, 0.0))
                    all_intervals_have_faces = False
                    continue
                
                logger.info(f"Кадр на отметке {t} секунд: размеры={frame.shape[1]}x{frame.shape[0]}")
                
                # Сохраняем кадр во временный файл
                frame_path = os.path.join(temp_dir, f"frame_{t}.jpg")
                cv2.imwrite(frame_path, frame)
                
                # Применяем DeepFace для детекции лица на кадре
                try:
                    face_objs = DeepFace.extract_faces(
                        img_path=frame_path,
                        detector_backend=DETECTOR_BACKEND,
                        align=False
                    )
                    
                    face_detected = len(face_objs) > 0
                    confidence = 0.0
                    
                    if face_detected:
                        # Рассчитываем уверенность на основе размера обнаруженных лиц
                        img_height, img_width = frame.shape[:2]
                        img_area = img_height * img_width
                        
                        for face_obj in face_objs:
                            face = face_obj['face']
                            face_h, face_w = face.shape[:2]
                            face_area = face_h * face_w
                            # Уверенность - это отношение площади лица к площади изображения
                            confidence += face_area / img_area
                        
                        confidence = confidence / len(face_objs)
                        
                        # Проверяем, достаточно ли высока уверенность
                        if confidence < MIN_CONFIDENCE_THRESHOLD:
                            logger.warning(f"Лицо обнаружено на отметке {t} секунд, но уверенность слишком низкая: {confidence:.4f} < {MIN_CONFIDENCE_THRESHOLD}")
                            face_detected = False
                            intervals.append((t, False, confidence))
                            all_intervals_have_faces = False
                            continue
                        
                        total_confidence += confidence
                        intervals_with_faces += 1
                        
                        logger.info(f"ЛИЦО ОБНАРУЖЕНО на отметке {t} секунд! Найдено лиц: {len(face_objs)}, Уверенность: {confidence:.4f}")
                        for i, face_obj in enumerate(face_objs):
                            face = face_obj['face']
                            face_h, face_w = face.shape[:2]
                            facial_area = face_obj.get('facial_area', {})
                            x = facial_area.get('x', 0)
                            y = facial_area.get('y', 0)
                            w = facial_area.get('w', face_w)
                            h = facial_area.get('h', face_h)
                            logger.info(f"Лицо #{i+1}: позиция=({x},{y}), размер={w}x{h}")
                    else:
                        logger.warning(f"ЛИЦО НЕ ОБНАРУЖЕНО на отметке {t} секунд")
                        all_intervals_have_faces = False
                    
                    intervals.append((t, face_detected, confidence))
                    
                except Exception as e:
                    logger.error(f"Ошибка при обработке кадра с помощью DeepFace: {e}")
                    logger.error(traceback.format_exc())
                    intervals.append((t, False, 0.0))
                    all_intervals_have_faces = False
        
        # Release resources
        cap.release()
        
        # Рассчитываем среднюю уверенность
        avg_confidence = total_confidence / intervals_with_faces if intervals_with_faces > 0 else 0.0
        
        if all_intervals_have_faces:
            logger.info(f"РЕЗУЛЬТАТ: Лицо обнаружено на всех проверенных интервалах видео, средняя уверенность: {avg_confidence:.4f}")
        else:
            logger.warning(f"РЕЗУЛЬТАТ: Лицо отсутствует на некоторых интервалах видео, средняя уверенность: {avg_confidence:.4f}")
            
        return all_intervals_have_faces, intervals, avg_confidence
    except Exception as e:
        logger.error(f"Ошибка при проверке лиц в видео: {e}")
        logger.error(traceback.format_exc())
        return False, [], 0.0 