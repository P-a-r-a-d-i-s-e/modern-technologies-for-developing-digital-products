from functools import lru_cache
import cv2
import torch
from PIL import Image
from transformers import AutoImageProcessor, AutoModelForObjectDetection

MODEL_ID = "hustvl/yolos-tiny"

@lru_cache(maxsize=1)
def _load_model():
    processor = AutoImageProcessor.from_pretrained(MODEL_ID)
    model = AutoModelForObjectDetection.from_pretrained(MODEL_ID).eval()
    return processor, model

def detect_video_objects(video_path: str, sample_stride: int = 15, threshold: float = 0.6) -> list[dict]:
    processor, model = _load_model()
    cap = cv2.VideoCapture(video_path)
    detections = []
    frame_idx = 0
    try:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break
            if frame_idx % sample_stride == 0:
                image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                inputs = processor(images=image, return_tensors="pt")
                with torch.inference_mode():
                    outputs = model(**inputs)
                results = processor.post_process_object_detection(
                    outputs,
                    threshold=threshold,
                    target_sizes=torch.tensor([image.size[::-1]]),
                )[0]
                frame_objects = [
                    {
                        "label": model.config.id2label[int(lbl)],
                        "score": round(float(scr), 4),
                        "box": [round(float(v), 1) for v in box.tolist()],
                    }
                    for scr, lbl, box in zip(results["scores"], results["labels"], results["boxes"])
                ]
                detections.append({"frame": frame_idx, "objects": frame_objects})
            frame_idx += 1
    finally:
        cap.release()
    return detections
