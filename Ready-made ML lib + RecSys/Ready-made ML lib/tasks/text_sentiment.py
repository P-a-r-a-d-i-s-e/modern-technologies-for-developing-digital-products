from functools import lru_cache
from transformers import pipeline

MODEL_ID = "distilbert/distilbert-base-uncased-finetuned-sst-2-english"

@lru_cache(maxsize=1)
def _load_pipeline():
    return pipeline("sentiment-analysis", model=MODEL_ID, device=-1)

def analyze_texts(texts: list[str]) -> list[dict]:
    clf = _load_pipeline()
    return [
        {"text": text, "label": res["label"], "score": round(float(res["score"]), 4)}
        for text, res in zip(texts, clf(texts))
    ]
