import json
import os
import urllib.request
import cv2
import numpy as np
import soundfile as sf

SAMPLES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")

TEXT_SAMPLES = [
    {"text": "This machine learning library is remarkably fast and accurate.", "label": "POSITIVE"},
    {"text": "The deployment pipeline worked seamlessly on the first attempt.", "label": "POSITIVE"},
    {"text": "Outstanding image recognition quality with minimal memory overhead.", "label": "POSITIVE"},
    {"text": "Clean architecture and clear documentation made integration effortless.", "label": "POSITIVE"},
    {"text": "The model generalizes well across unseen validation examples.", "label": "POSITIVE"},
    {"text": "The inference latency is unacceptably slow and crashes on startup.", "label": "NEGATIVE"},
    {"text": "Poor classification accuracy and completely broken audio preprocessing.", "label": "NEGATIVE"},
    {"text": "Memory leaks caused the entire worker process to fail repeatedly.", "label": "NEGATIVE"},
    {"text": "Confusing error messages and unstable dependencies wasted hours.", "label": "NEGATIVE"},
    {"text": "The predictions are inconsistent and unusable in production.", "label": "NEGATIVE"},
]

REMOTE_ASSETS = {
    "dog.jpg": "https://raw.githubusercontent.com/pytorch/hub/master/images/dog.jpg",
    "bus.jpg": "https://ultralytics.com/images/bus.jpg",
    "speech.wav": "https://raw.githubusercontent.com/Jakobovski/free-spoken-digit-dataset/master/recordings/0_jackson_0.wav",
}

def _download_if_missing(filename: str, url: str) -> str:
    path = os.path.join(SAMPLES_DIR, filename)
    if not os.path.exists(path):
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp, open(path, "wb") as out:
            out.write(resp.read())
    return path

def _build_sine_wav(filename: str, sr: int = 16000, duration: float = 2.0) -> str:
    path = os.path.join(SAMPLES_DIR, filename)
    t = np.linspace(0, duration, int(sr * duration), endpoint=False, dtype=np.float32)
    chord = (
        0.3 * np.sin(2 * np.pi * 261.63 * t)
        + 0.3 * np.sin(2 * np.pi * 329.63 * t)
        + 0.3 * np.sin(2 * np.pi * 392.00 * t)
    ).astype(np.float32)
    sf.write(path, chord, sr)
    return path

def _build_video_from_image(image_path: str, filename: str, frames: int = 45, fps: int = 15) -> str:
    path = os.path.join(SAMPLES_DIR, filename)
    img = cv2.imread(image_path)
    h, w = img.shape[:2]
    target_w, target_h = 640, 480
    resized = cv2.resize(img, (target_w + 90, target_h))
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (target_w, target_h))
    try:
        for i in range(frames):
            x = int(90 * (i / max(frames - 1, 1)))
            writer.write(resized[:, x:x + target_w])
    finally:
        writer.release()
    return path

def prepare_all() -> dict[str, str]:
    os.makedirs(SAMPLES_DIR, exist_ok=True)
    texts_path = os.path.join(SAMPLES_DIR, "texts.json")
    with open(texts_path, "w", encoding="utf-8") as f:
        json.dump(TEXT_SAMPLES, f, ensure_ascii=False, indent=2)
    dog_path = _download_if_missing("dog.jpg", REMOTE_ASSETS["dog.jpg"])
    bus_path = _download_if_missing("bus.jpg", REMOTE_ASSETS["bus.jpg"])
    speech_path = _download_if_missing("speech.wav", REMOTE_ASSETS["speech.wav"])
    chord_path = _build_sine_wav("chord.wav")
    video_path = _build_video_from_image(bus_path, "traffic.mp4")
    return {
        "texts": texts_path,
        "image": dog_path,
        "image_alt": bus_path,
        "audio_speech": speech_path,
        "audio_music": chord_path,
        "video": video_path,
    }

if __name__ == "__main__":
    print(json.dumps(prepare_all(), ensure_ascii=False, indent=2))
