from functools import lru_cache
import torch
from PIL import Image
from torchvision.models import MobileNet_V3_Large_Weights, mobilenet_v3_large

@lru_cache(maxsize=1)
def _load_model():
    weights = MobileNet_V3_Large_Weights.DEFAULT
    model = mobilenet_v3_large(weights=weights).eval()
    return model, weights.transforms(), weights.meta["categories"]

def classify_image(image_path: str, top_k: int = 3) -> list[dict]:
    model, preprocess, categories = _load_model()
    image = Image.open(image_path).convert("RGB")
    tensor = preprocess(image).unsqueeze(0)
    with torch.inference_mode():
        probs = torch.softmax(model(tensor)[0], dim=0)
    top_probs, top_indices = torch.topk(probs, top_k)
    return [
        {"label": categories[int(idx)], "score": round(float(prob), 4)}
        for prob, idx in zip(top_probs, top_indices)
    ]
