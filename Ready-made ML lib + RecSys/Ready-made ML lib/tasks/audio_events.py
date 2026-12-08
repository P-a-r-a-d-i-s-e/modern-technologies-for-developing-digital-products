import csv
from functools import lru_cache
import numpy as np
import soundfile as sf
import tensorflow_hub as hub
from scipy.signal import resample

MODEL_URL = "https://tfhub.dev/google/yamnet/1"
TARGET_SR = 16000

@lru_cache(maxsize=1)
def _load_model():
    model = hub.load(MODEL_URL)
    class_map_path = model.class_map_path().numpy().decode("utf-8")
    with open(class_map_path, newline="", encoding="utf-8") as f:
        labels = [row["display_name"] for row in csv.DictReader(f)]
    return model, labels

def _load_waveform(audio_path: str) -> np.ndarray:
    data, sr = sf.read(audio_path, dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    if sr != TARGET_SR:
        data = resample(data, int(len(data) * TARGET_SR / sr)).astype(np.float32)
    return data

def classify_audio(audio_path: str, top_k: int = 3) -> list[dict]:
    model, labels = _load_model()
    waveform = _load_waveform(audio_path)
    scores, _, _ = model(waveform)
    mean_scores = scores.numpy().mean(axis=0)
    top_indices = np.argsort(mean_scores)[::-1][:top_k]
    return [
        {"label": labels[int(i)], "score": round(float(mean_scores[i]), 4)}
        for i in top_indices
    ]
