# Прикладные задачи ИИ/МО на базе готовых библиотек

Консольный Python-проект для решения пяти прикладных задач с использованием готовых предобученных моделей из различных фреймворков машинного обучения (Hugging Face Transformers, TensorFlow Hub, PyTorch TorchVision) и локально развёрнутой большой языковой модели (LLM).

## Техническое задание

1. **Обработка текста (анализ тональности)**: бинарная классификация англоязычных текстов (`POSITIVE` / `NEGATIVE`) с оценкой уверенности и метрик качества (`Accuracy`, `Precision`, `Recall`, `F1`). Библиотека: Hugging Face `transformers`, модель `distilbert/distilbert-base-uncased-finetuned-sst-2-english`.
2. **Обработка аудио (классификация звуковых событий)**: определение акустических классов по спектру аудиосигнала (521 класс AudioSet). Библиотека: TensorFlow Hub, модель `google/yamnet/1`.
3. **Обработка изображений (классификация изображений)**: определение класса объекта на изображении по таксономии ImageNet-1K (1000 классов). Библиотека: PyTorch / TorchVision, модель `mobilenet_v3_large`.
4. **Обработка видео (детекция объектов в видеопотоке)**: покадровая локализация и классификация объектов (классы COCO) в видеофайле `.mp4`. Библиотеки: Hugging Face `transformers` (`hustvl/yolos-tiny`) и OpenCV.
5. **Локальная LLM (генерация ответов)**: автономный инференс открытой языковой модели на локальном оборудовании без обращения к внешним API (по умолчанию `Qwen/Qwen2.5-0.5B-Instruct` в `bfloat16` на CPU под ограничение 8 ГБ ОЗУ и 2 ГБ VRAM, переопределяется через `LLM_MODEL_ID`). Библиотека: Hugging Face `transformers`.

Архитектура модуля `tasks/` построена в виде чистых функций, возвращающих сериализуемые словари, что обеспечивает простую обёртку любой из моделей в REST API.

## Структура проекта

- `main.py` — консольный запуск задач и сбор ML-, продуктовых и инфраструктурных метрик.
- `prepare_samples.py` — подготовка эталонных входных данных в каталог `samples/`.
- `tasks/text_sentiment.py` — анализ тональности текста.
- `tasks/audio_events.py` — классификация аудиосигнала.
- `tasks/image_cls.py` — классификация изображений.
- `tasks/video_detect.py` — детекция объектов в видео.
- `tasks/local_llm.py` — локальный инференс LLM.
- `requirements.txt` — список зависимостей проекта.

## Установка и запуск

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py --task all --json-out metrics.json
```

Запуск отдельных задач:

```bash
python main.py --task text --text "Pretrained models simplify engineering."
python main.py --task audio --audio samples/speech.wav
python main.py --task image --image samples/dog.jpg
python main.py --task video --video samples/traffic.mp4
python main.py --task llm --prompt "Explain gradient descent in two sentences."
```
