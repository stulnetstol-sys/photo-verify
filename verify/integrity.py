"""Шаг 3. Целостность файла и поиск дублей.

- SHA-256: точный отпечаток файла. Любое изменение файла меняет хэш.
- pHash: «отпечаток внешнего вида». У пережатого/слегка обрезанного фото он почти не меняется.
- EXIF Software: иногда показывает, что фото открывали в редакторе.
"""
import hashlib

import cv2
import numpy as np
from PIL import Image

from .utils import load_gray

EDITORS = ("photoshop", "gimp", "lightroom", "snapseed", "paint", "pixlr",
           "canva", "picsart", "affinity", "fotor")
TAG_SOFTWARE = 305


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def phash_hex(path: str) -> str:
    """Perceptual hash 64 бита (DCT): картинка → 32x32 серый → DCT → 8x8 → биты относительно медианы."""
    gray = load_gray(path)
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    low = cv2.dct(small)[:8, :8].flatten()
    median = np.median(low[1:])            # DC-компоненту (яркость) не учитываем
    bits = "".join("1" if v > median else "0" for v in low)
    return f"{int(bits, 2):016x}"


def hamming(hash_a: str, hash_b: str) -> int:
    """Число различающихся бит. 0 = одинаковые, >20 = явно разные фото."""
    return bin(int(hash_a, 16) ^ int(hash_b, 16)).count("1")


def edited_by_software(path: str):
    """Название программы-редактора из EXIF или None."""
    try:
        with Image.open(path) as img:
            sw = img.getexif().get(TAG_SOFTWARE)
    except Exception:
        return None
    if sw and any(e in str(sw).lower() for e in EDITORS):
        return str(sw)
    return None


def check_integrity(path: str, expected_sha256=None, known_phashes=(), known_sha256=(),
                    phash_threshold: int = 6) -> dict:
    sha = sha256_file(path)
    ph = phash_hex(path)

    sha_match = None if not expected_sha256 else (sha.lower() == expected_sha256.lower())
    exact_dup = sha in set(s.lower() for s in known_sha256)
    near_dist = min((hamming(ph, k) for k in known_phashes), default=None)
    near_dup = near_dist is not None and near_dist <= phash_threshold

    return {
        "sha256": sha, "phash": ph,
        "sha_match": sha_match,
        "duplicate": bool(exact_dup or near_dup),
        "exact_duplicate": exact_dup,
        "nearest_phash_distance": near_dist,
        "editor": edited_by_software(path),
    }
