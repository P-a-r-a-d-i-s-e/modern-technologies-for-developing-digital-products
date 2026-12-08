import argparse
import gc
import json
import os
import time
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
import psutil
import torch
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from prepare_samples import SAMPLES_DIR, prepare_all

def _measure(fn, *args, **kwargs) -> tuple[object, dict]:
    proc = psutil.Process(os.getpid())
    rss_before = proc.memory_info().rss / (1024 * 1024)
    proc.cpu_percent(interval=None)
    t0 = time.perf_counter()
    result = fn(*args, **kwargs)
    elapsed = time.perf_counter() - t0
    cpu = proc.cpu_percent(interval=None)
    rss_after = proc.memory_info().rss / (1024 * 1024)
    return result, {
        "time_s": round(elapsed, 4),
        "rss_mb": round(rss_after, 2),
        "rss_delta_mb": round(max(0.0, rss_after - rss_before), 2),
        "cpu_percent": round(cpu, 1),
    }

def run_text_task(custom_text: str | None = None) -> dict:
    from tasks.text_sentiment import MODEL_ID, _load_pipeline, analyze_texts

    _, load_stats = _measure(_load_pipeline)
    if custom_text:
        res, inf_stats = _measure(analyze_texts, [custom_text])
        return {"framework": "Hugging Face Transformers", "model": MODEL_ID, "load": load_stats, "inference": inf_stats, "predictions": res}

    with open(os.path.join(SAMPLES_DIR, "texts.json"), encoding="utf-8") as f:
        dataset = json.load(f)
    texts = [item["text"] for item in dataset]
    y_true = [item["label"] for item in dataset]
    preds, inf_stats = _measure(analyze_texts, texts)
    _load_pipeline.cache_clear()
    gc.collect()
    y_pred = [item["label"] for item in preds]
    ml_metrics = {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, pos_label="POSITIVE")), 4),
        "recall": round(float(recall_score(y_true, y_pred, pos_label="POSITIVE")), 4),
        "f1": round(float(f1_score(y_true, y_pred, pos_label="POSITIVE")), 4),
        "mean_confidence": round(sum(p["score"] for p in preds) / len(preds), 4),
    }
    return {"framework": "Hugging Face Transformers", "model": MODEL_ID, "load": load_stats, "inference": inf_stats, "ml_metrics": ml_metrics, "predictions": preds[:4]}

def run_audio_task(audio_path: str | None = None) -> dict:
    from tasks.audio_events import MODEL_URL, _load_model, classify_audio

    _, load_stats = _measure(_load_model)
    target = audio_path or os.path.join(SAMPLES_DIR, "speech.wav")
    preds, inf_stats = _measure(classify_audio, target, 3)
    _load_model.cache_clear()
    gc.collect()
    return {
        "framework": "TensorFlow Hub",
        "model": MODEL_URL,
        "input": os.path.basename(target),
        "load": load_stats,
        "inference": inf_stats,
        "ml_metrics": {"top1_label": preds[0]["label"], "top1_confidence": preds[0]["score"]},
        "predictions": preds,
    }

def run_image_task(image_path: str | None = None) -> dict:
    from tasks.image_cls import _load_model, classify_image

    _, load_stats = _measure(_load_model)
    target = image_path or os.path.join(SAMPLES_DIR, "dog.jpg")
    preds, inf_stats = _measure(classify_image, target, 5)
    _load_model.cache_clear()
    gc.collect()
    return {
        "framework": "PyTorch / TorchVision",
        "model": "mobilenet_v3_large (ImageNet-1K)",
        "input": os.path.basename(target),
        "load": load_stats,
        "inference": inf_stats,
        "ml_metrics": {"top1_label": preds[0]["label"], "top1_confidence": preds[0]["score"], "top5_cumulative": round(sum(p["score"] for p in preds), 4)},
        "predictions": preds,
    }

def run_video_task(video_path: str | None = None) -> dict:
    from tasks.video_detect import MODEL_ID, _load_model, detect_video_objects

    _, load_stats = _measure(_load_model)
    target = video_path or os.path.join(SAMPLES_DIR, "traffic.mp4")
    frames, inf_stats = _measure(detect_video_objects, target, 15, 0.6)
    _load_model.cache_clear()
    gc.collect()
    all_objs = [obj for fr in frames for obj in fr["objects"]]
    mean_conf = round(sum(o["score"] for o in all_objs) / len(all_objs), 4) if all_objs else 0.0
    unique_labels = sorted({o["label"] for o in all_objs})
    return {
        "framework": "Hugging Face Transformers + OpenCV",
        "model": MODEL_ID,
        "input": os.path.basename(target),
        "load": load_stats,
        "inference": inf_stats,
        "ml_metrics": {"sampled_frames": len(frames), "total_detections": len(all_objs), "mean_confidence": mean_conf, "classes": unique_labels},
        "predictions": frames,
    }

def run_llm_task(prompt: str | None = None) -> dict:
    from tasks.local_llm import MODEL_ID, _load_model, generate_answer

    _, load_stats = _measure(_load_model)
    query = prompt or "Explain in two concise sentences why pretrained models accelerate software development."
    res, inf_stats = _measure(generate_answer, query, 72)
    _load_model.cache_clear()
    gc.collect()
    tok_per_s = round(res["tokens"] / inf_stats["time_s"], 2) if inf_stats["time_s"] > 0 else 0.0
    return {
        "framework": "Hugging Face Transformers (Local CPU)",
        "model": MODEL_ID,
        "load": load_stats,
        "inference": inf_stats,
        "ml_metrics": {"generated_tokens": res["tokens"], "tokens_per_sec": tok_per_s},
        "result": res,
    }

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=["all", "text", "audio", "image", "video", "llm"], default="all")
    parser.add_argument("--text", type=str, default=None)
    parser.add_argument("--audio", type=str, default=None)
    parser.add_argument("--image", type=str, default=None)
    parser.add_argument("--video", type=str, default=None)
    parser.add_argument("--prompt", type=str, default=None)
    parser.add_argument("--json-out", type=str, default=None)
    args = parser.parse_args()

    prepare_all()
    runners = {
        "text": lambda: run_text_task(args.text),
        "audio": lambda: run_audio_task(args.audio),
        "image": lambda: run_image_task(args.image),
        "video": lambda: run_video_task(args.video),
        "llm": lambda: run_llm_task(args.prompt),
    }
    selected = list(runners.keys()) if args.task == "all" else [args.task]
    report = {}
    t_session = time.perf_counter()
    for name in selected:
        report[name] = runners[name]()
    report["session_total_s"] = round(time.perf_counter() - t_session, 4)

    output = json.dumps(report, ensure_ascii=False, indent=2)
    print(output)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            f.write(output)

if __name__ == "__main__":
    main()
