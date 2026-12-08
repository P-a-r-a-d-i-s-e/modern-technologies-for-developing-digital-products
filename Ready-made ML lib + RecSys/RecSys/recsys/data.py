from pathlib import Path
import shutil
import ssl
from urllib.error import URLError
from urllib.request import urlopen
from zipfile import ZipFile
import pandas as pd

MOVIELENS_URL = "https://files.grouplens.org/datasets/movielens/ml-100k.zip"

GENRE_COLUMNS = [
    "unknown",
    "Action",
    "Adventure",
    "Animation",
    "Children",
    "Comedy",
    "Crime",
    "Documentary",
    "Drama",
    "Fantasy",
    "Film-Noir",
    "Horror",
    "Musical",
    "Mystery",
    "Romance",
    "Sci-Fi",
    "Thriller",
    "War",
    "Western",
]


def _default_ssl_context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _windows_ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if hasattr(ssl, "enum_certificates"):
        der_certs = bytearray()
        for cert, encoding, trust in ssl.enum_certificates("ROOT"):
            if encoding == "x509_asn" and (trust is True or "1.3.6.1.5.5.7.3.1" in trust):
                der_certs.extend(cert)
        if der_certs:
            ctx.load_verify_locations(cadata=bytes(der_certs))
    return ctx


def _download_file(url: str, dest: Path) -> None:
    contexts = [_default_ssl_context()]
    if hasattr(ssl, "enum_certificates"):
        contexts.append(_windows_ssl_context())
    contexts.append(ssl._create_unverified_context())
    tmp_path = dest.with_suffix(".tmp")
    last_error: Exception | None = None
    for idx, ctx in enumerate(contexts):
        try:
            with urlopen(url, context=ctx, timeout=30) as resp, tmp_path.open("wb") as out:
                shutil.copyfileobj(resp, out)
            tmp_path.replace(dest)
            return
        except URLError as exc:
            last_error = exc
            if tmp_path.exists():
                tmp_path.unlink()
            if not isinstance(exc.reason, ssl.SSLError):
                raise
    if last_error is not None:
        raise last_error


def ensure_dataset(data_dir: Path) -> Path:
    dataset_dir = data_dir / "ml-100k"
    ratings_path = dataset_dir / "u.data"
    items_path = dataset_dir / "u.item"
    if ratings_path.exists() and items_path.exists():
        return dataset_dir
    data_dir.mkdir(parents=True, exist_ok=True)
    zip_path = data_dir / "ml-100k.zip"
    if not zip_path.exists():
        _download_file(MOVIELENS_URL, zip_path)
    with ZipFile(zip_path, "r") as archive:
        archive.extractall(data_dir)
    return dataset_dir


def load_movielens(data_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    dataset_dir = ensure_dataset(data_dir)
    ratings = pd.read_csv(
        dataset_dir / "u.data",
        sep="\t",
        names=["user_id", "item_id", "rating", "timestamp"],
        dtype={"user_id": int, "item_id": int, "rating": float, "timestamp": int},
    )
    item_cols = ["item_id", "title", "release_date", "video_release_date", "imdb_url"] + GENRE_COLUMNS
    items = pd.read_csv(
        dataset_dir / "u.item",
        sep="|",
        names=item_cols,
        encoding="latin-1",
    )
    genre_strings = []
    for _, row in items[GENRE_COLUMNS].iterrows():
        active = [g for g in GENRE_COLUMNS if row[g] == 1]
        genre_strings.append(" ".join(active))
    items["genres"] = genre_strings
    items = items[["item_id", "title", "genres"] + GENRE_COLUMNS].copy()
    return ratings, items


def temporal_split(
    ratings: pd.DataFrame,
    test_ratio: float = 0.2,
    min_interactions: int = 10,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    sorted_df = ratings.sort_values(["user_id", "timestamp", "item_id"]).reset_index(drop=True)
    train_parts = []
    test_parts = []
    for _, group in sorted_df.groupby("user_id", sort=False):
        n = len(group)
        if n < min_interactions:
            train_parts.append(group)
            continue
        n_test = max(1, int(round(n * test_ratio)))
        train_parts.append(group.iloc[:-n_test])
        test_parts.append(group.iloc[-n_test:])
    train_df = pd.concat(train_parts, ignore_index=True)
    test_df = pd.concat(test_parts, ignore_index=True) if test_parts else sorted_df.iloc[0:0].copy()
    return train_df, test_df
