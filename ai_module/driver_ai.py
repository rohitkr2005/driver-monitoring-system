import os
import threading
import time
import urllib.request
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
import requests
from ultralytics import YOLO

# ---------------- PATHS & ENV ----------------
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent


def _load_env() -> None:
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_env()

API_ALERT_URL = os.environ.get("ALERT_API_URL", "http://127.0.0.1:3000/api/alert").strip()
VEHICLE_ID = os.environ.get("VEHICLE_ID", "RJ14AB1234").strip().upper()
INGEST_API_KEY = os.environ.get("INGEST_API_KEY", "").strip()
CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "0"))
ALERT_COOLDOWN = float(os.environ.get("ALERT_COOLDOWN", "5"))

# ---------------- ALERT SYSTEM ----------------
_last_alert_times: dict[str, float] = {}
_alert_lock = threading.Lock()


def _post_alert_worker(alert_type: str, details: str) -> None:
    payload = {
        "vehicle_id": VEHICLE_ID,
        "alert_type": alert_type,
        "details": details,
    }
    headers = {"Content-Type": "application/json"}
    if INGEST_API_KEY:
        headers["x-api-key"] = INGEST_API_KEY

    try:
        res = requests.post(API_ALERT_URL, json=payload, headers=headers, timeout=5)
        if res.ok:
            print(f"[ALERT SENT] {alert_type} for {VEHICLE_ID} -> {API_ALERT_URL}")
        else:
            print(f"[ALERT ERROR] HTTP {res.status_code}: {res.text[:200]}")
    except requests.RequestException as exc:
        print(f"[ALERT ERROR] Could not reach {API_ALERT_URL}: {exc}")


def send_alert(alert_type: str, details: str = "") -> None:
    """Send alerts asynchronously with per-type cooldown so critical alerts are never suppressed."""
    now = time.time()
    with _alert_lock:
        last_time = _last_alert_times.get(alert_type, 0.0)
        if now - last_time < ALERT_COOLDOWN:
            return
        _last_alert_times[alert_type] = now

    thread = threading.Thread(
        target=_post_alert_worker,
        args=(alert_type, details),
        daemon=True,
    )
    thread.start()


# ---------------- SOUND ----------------
SOUND_FILE = SCRIPT_DIR / "alert.mp3"
USE_SOUND = False
pygame = None

try:
    import pygame as _pygame  # type: ignore

    pygame = _pygame
    pygame.mixer.init()
    if SOUND_FILE.exists():
        pygame.mixer.music.load(str(SOUND_FILE))
        USE_SOUND = True
except Exception as exc:
    print(f"[INFO] Audio alerts disabled ({exc})")


def play_alert() -> None:
    if USE_SOUND and pygame is not None:
        try:
            if not pygame.mixer.music.get_busy():
                pygame.mixer.music.play()
        except Exception:
            pass


# ---------------- YOLO (PHONE DETECTION) ----------------
DEFAULT_YOLO_PATH = SCRIPT_DIR / "yolov8n.pt" if (SCRIPT_DIR / "yolov8n.pt").exists() else ROOT_DIR / "yolov8n.pt"
YOLO_MODEL_PATH = os.environ.get("YOLO_MODEL_PATH", str(DEFAULT_YOLO_PATH))
yolo_model = YOLO(YOLO_MODEL_PATH)
PHONE_CLASS_ID = 67
CONF_THRESHOLD = 0.55


def detect_phone(frame) -> tuple[bool, float]:
    results = yolo_model(frame, verbose=False)[0]
    phone_detected = False
    best_conf = 0.0

    for box in results.boxes:
        cls = int(box.cls[0])
        conf = float(box.conf[0])

        if cls == PHONE_CLASS_ID and conf > CONF_THRESHOLD:
            phone_detected = True
            best_conf = max(best_conf, conf)
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 0, 255), 2)
            cv2.putText(
                frame,
                f"Phone ({conf:.2f})",
                (x1, max(20, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (255, 0, 255),
                2,
            )

    return phone_detected, best_conf


# ---------------- MEDIAPIPE (LEGACY + TASKS API COMPAT) ----------------
FACE_LANDMARKER_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)
FACE_LANDMARKER_PATH = SCRIPT_DIR / "face_landmarker.task"


class FaceLandmarkDetector:
    """Supports both legacy mp.solutions.face_mesh and modern mediapipe.tasks FaceLandmarker."""

    def __init__(self) -> None:
        self._mode = None
        self._detector = None

        if hasattr(mp, "solutions") and hasattr(mp.solutions, "face_mesh"):
            self._mode = "solutions"
            self._detector = mp.solutions.face_mesh.FaceMesh(
                max_num_faces=1,
                refine_landmarks=True,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            print("[INFO] Using MediaPipe FaceMesh (solutions API)")
        elif hasattr(mp, "tasks"):
            self._mode = "tasks"
            if not FACE_LANDMARKER_PATH.exists():
                print("[INFO] Downloading MediaPipe face_landmarker.task model...")
                urllib.request.urlretrieve(FACE_LANDMARKER_URL, str(FACE_LANDMARKER_PATH))

            BaseOptions = mp.tasks.BaseOptions
            FaceLandmarker = mp.tasks.vision.FaceLandmarker
            FaceLandmarkerOptions = mp.tasks.vision.FaceLandmarkerOptions
            VisionRunningMode = mp.tasks.vision.RunningMode

            options = FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(FACE_LANDMARKER_PATH)),
                running_mode=VisionRunningMode.VIDEO,
                num_faces=1,
            )
            self._detector = FaceLandmarker.create_from_options(options)
            print("[INFO] Using MediaPipe FaceLandmarker (tasks API)")
        else:
            raise RuntimeError("Installed mediapipe version supports neither solutions nor tasks API.")

    def detect(self, rgb_frame, timestamp_ms: int):
        if self._mode == "solutions":
            result = self._detector.process(rgb_frame)
            if result.multi_face_landmarks:
                return result.multi_face_landmarks[0].landmark
            return None

        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        result = self._detector.detect_for_video(mp_image, timestamp_ms)
        if result.face_landmarks:
            return result.face_landmarks[0]
        return None

    def close(self) -> None:
        if self._detector is not None and hasattr(self._detector, "close"):
            self._detector.close()


# ---------------- THRESHOLDS & INDICES ----------------
EAR_THRESHOLD = 0.27
EAR_CRITICAL_FRAMES = 15
MAR_THRESHOLD = 0.65
MAR_CRITICAL_FRAMES = 8
HEAD_TILT_THRESHOLD = 22  # degrees from vertical (0° = upright)
HEAD_TILT_CRITICAL_FRAMES = 15

LEFT_EYE = [33, 160, 158, 133, 153, 144]
RIGHT_EYE = [362, 385, 387, 263, 373, 380]
MOUTH = [13, 14, 78, 308]


def distance(p1, p2) -> float:
    return float(np.linalg.norm(np.array(p1) - np.array(p2)))


def compute_ear(eye) -> float:
    A = distance(eye[1], eye[5])
    B = distance(eye[2], eye[4])
    C = distance(eye[0], eye[3])
    if C < 1e-6:
        return 1.0
    return (A + B) / (2.0 * C)


def compute_mar(mouth) -> float:
    vertical = distance(mouth[0], mouth[1])
    horizontal = distance(mouth[2], mouth[3])
    if horizontal < 1e-6:
        return 0.0
    return vertical / horizontal


def is_valid(points, w: int, h: int) -> bool:
    return all(0 < x < w and 0 < y < h for x, y in points)


def main() -> None:
    detector = FaceLandmarkDetector()
    cap = cv2.VideoCapture(CAMERA_INDEX)

    if not cap.isOpened():
        print(f"[ERROR] Could not open camera index {CAMERA_INDEX}.")
        detector.close()
        return

    eye_counter = 0
    yawn_counter = 0
    tilt_counter = 0
    start_ms = time.monotonic() * 1000

    print(f"[INFO] SafeDriveVisionAI monitoring started for vehicle {VEHICLE_ID}")
    print(f"[INFO] Sending alerts to: {API_ALERT_URL} (Press ESC to quit)")

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("[ERROR] Failed to read frame from camera.")
                break

            h, w, _ = frame.shape

            # 1. Phone detection (YOLOv8)
            phone_detected, phone_conf = detect_phone(frame)
            if phone_detected:
                cv2.putText(
                    frame,
                    "PHONE USAGE DETECTED!",
                    (30, 200),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.9,
                    (255, 0, 255),
                    3,
                )
                play_alert()
                send_alert("PHONE", f"Phone detected (confidence {phone_conf:.2f})")

            # 2. Face landmarks (MediaPipe)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            timestamp_ms = int(time.monotonic() * 1000 - start_ms)
            landmarks = detector.detect(rgb, timestamp_ms)

            if landmarks:
                left_eye = [(int(landmarks[i].x * w), int(landmarks[i].y * h)) for i in LEFT_EYE]
                right_eye = [(int(landmarks[i].x * w), int(landmarks[i].y * h)) for i in RIGHT_EYE]
                mouth = [(int(landmarks[i].x * w), int(landmarks[i].y * h)) for i in MOUTH]

                # Eye Aspect Ratio (Drowsiness)
                if is_valid(left_eye, w, h) and is_valid(right_eye, w, h):
                    ear = (compute_ear(left_eye) + compute_ear(right_eye)) / 2.0
                    if ear < EAR_THRESHOLD:
                        eye_counter += 1
                        if eye_counter >= EAR_CRITICAL_FRAMES:
                            cv2.putText(
                                frame,
                                "DROWSINESS ALERT!",
                                (30, 50),
                                cv2.FONT_HERSHEY_SIMPLEX,
                                1,
                                (0, 0, 255),
                                3,
                            )
                            play_alert()
                            send_alert("DROWSINESS", f"EAR dropped to {ear:.2f} for {eye_counter} frames")
                    else:
                        eye_counter = 0

                    cv2.putText(
                        frame,
                        f"EAR: {ear:.2f}",
                        (30, 85),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (255, 255, 255),
                        2,
                    )
                else:
                    eye_counter = 0
                    cv2.putText(
                        frame,
                        "Eyes not visible",
                        (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.9,
                        (255, 255, 0),
                        2,
                    )

                # Mouth Aspect Ratio (Yawning)
                mar = compute_mar(mouth)
                if mar > MAR_THRESHOLD:
                    yawn_counter += 1
                    if yawn_counter >= MAR_CRITICAL_FRAMES:
                        cv2.putText(
                            frame,
                            "YAWNING DETECTED!",
                            (30, 125),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.9,
                            (0, 165, 255),
                            2,
                        )
                        play_alert()
                        send_alert("YAWNING", f"MAR reached {mar:.2f}")
                else:
                    yawn_counter = 0

                # Head Tilt (FIXED: angle from vertical axis; 0° when upright)
                nose = (int(landmarks[1].x * w), int(landmarks[1].y * h))
                chin = (int(landmarks[152].x * w), int(landmarks[152].y * h))
                dx = chin[0] - nose[0]
                dy = chin[1] - nose[1]
                angle_from_vertical = abs(float(np.degrees(np.arctan2(dx, max(dy, 1e-6)))))

                if angle_from_vertical > HEAD_TILT_THRESHOLD:
                    tilt_counter += 1
                    if tilt_counter >= HEAD_TILT_CRITICAL_FRAMES:
                        cv2.putText(
                            frame,
                            f"HEAD TILT ({angle_from_vertical:.1f} deg)",
                            (30, 165),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.9,
                            (0, 140, 255),
                            2,
                        )
                        play_alert()
                        send_alert("HEAD_TILT", f"Head tilt angle {angle_from_vertical:.1f} deg")
                else:
                    tilt_counter = 0

                # Draw landmarks
                for x, y in left_eye + right_eye:
                    cv2.circle(frame, (x, y), 2, (0, 255, 0), -1)
                for x, y in mouth:
                    cv2.circle(frame, (x, y), 2, (0, 255, 255), -1)
            else:
                eye_counter = 0
                yawn_counter = 0
                tilt_counter = 0
                cv2.putText(
                    frame,
                    "Face not detected",
                    (30, 50),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1,
                    (0, 0, 255),
                    2,
                )

            cv2.imshow("SafeDriveVisionAI - Live Monitor", frame)
            if cv2.waitKey(1) & 0xFF == 27:
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        detector.close()


if __name__ == "__main__":
    main()
