# RecSys Benchmark (MovieLens 100K)

Минималистичная консольная реализация рекомендательной системы на Python для домена медиа (онлайн-кинотеатр) на датасете MovieLens 100K.

## Реализованные подходы

1. Эвристические базовые модели:
   - `PopularityRecommender` — байесовский взвешенный рейтинг (WR).
   - `CoOccurrenceRecommender` — матрица совместных положительных взаимодействий (сценарий «С этим также смотрят»).
2. Классические ML-подходы:
   - `ContentBasedRecommender` — TF-IDF профили по жанрам и названиям с косинусным сходством.
   - `ItemBasedCFRecommender` — item-based коллаборативная фильтрация (Top-K KNN, косинусное сходство).
   - `HybridRecommender` — взвешенная комбинация CF и Content-Based с обработкой холодного старта через Popularity fallback.

## Системные требования

- CPU: Intel Core i3-6100U (2.30 GHz) или аналогичный x86_64/ARM64 процессор
- RAM: 8 GB (пиковое потребление скрипта < 200 MB)
- OS: Windows 10 Pro 64-bit / Linux, Python 3.10+

## Установка и запуск

```bash
pip install -r requirements.txt
python main.py --plots
```

Запуск модульных тестов:

```bash
python -m unittest discover -s tests -v
```

## Структура проекта

- `recsys/data.py` — загрузка MovieLens 100K и темпоральное разделение `train/test`.
- `recsys/models.py` — реализации эвристик и классических моделей рекомендаций.
- `recsys/metrics.py` — расчёт `Precision@K`, `Recall@K`, `NDCG@K`, `HitRate@K`, `Coverage@K`, задержки и памяти.
- `recsys/plots.py` — генерация диаграмм в `reports/figures/`.
- `main.py` — консольный интерфейс запуска бенчмарка.
- `tests/test_recsys.py` — модульные тесты логики и метрик.
