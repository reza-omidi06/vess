"""Read the Iranian national plate format using local ONNX inference."""
import io
import logging
import os
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from PIL import Image

logger = logging.getLogger(__name__)
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يىك", "01234567890123456789ییک")
_LETTERS = "بجدسصطظلمنوهیپتثزشعفکگژق"
_PLATE = re.compile(rf"([0-9]{{2}})(الف|ا|[{_LETTERS}])([0-9]{{3}})(?:ایران)?([0-9]{{2}})")
_SEPARATORS = re.compile(r"[\s\u061c\u200c-\u200f\u202a-\u202e\u2066-\u2069\-–—·]+")
# Class order from classes.json at MIT model revision c9b650edd82507cc7ca2984971858ff1666b9dcc.
_GLYPHS = (
    None, *"0123456789",
    "الف", "ب", "پ", "ت", "ث", "ج", "د", "س", "ش", "ص", "ط", "ظ", "ع", "ف",
    "ق", "ک", "گ", "ل", "م", "ن", "و", "ه", "ی", "ز",
    "ت", "ژ", "پ", None, None, None,
)
_INPUT_SIZE = 640


def normalize_iranian_plate(text):
    """Return the canonical number in physical left-to-right plate order."""
    value = _SEPARATORS.sub("", unicodedata.normalize("NFKC", text).translate(_DIGITS))
    parsed = _PLATE.fullmatch(value)
    if not parsed:
        return None
    left, letter, serial, region = parsed.groups()
    return left + ("الف" if letter == "ا" else letter) + serial + region


def _model_path():
    configured = os.environ.get("PLATE_MODEL_PATH")
    if configured:
        return Path(configured)
    return settings.BASE_DIR.parent / ".runtime" / "plate-ocr" / "iran_lpr_yolov8_640.onnx"


@lru_cache(maxsize=2)
def _load_model(path, modified_ns):
    import onnxruntime

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = onnxruntime.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])
    if session.get_inputs()[0].shape != [1, 3, _INPUT_SIZE, _INPUT_SIZE]:
        raise ValueError("Unexpected Iranian plate model input")
    if session.get_outputs()[0].shape[1] != len(_GLYPHS) + 4:
        raise ValueError("Unexpected Iranian plate model output")
    return session


def _available_model():
    path = _model_path()
    try:
        return _load_model(path, path.stat().st_mtime_ns)
    except (ImportError, OSError):
        return None
    except Exception:
        logger.warning("Unable to load Iranian plate model", exc_info=True)
        return None


def iranian_ocr_available():
    return _available_model() is not None


def _crop_frame(image, region):
    if not region:
        return image
    left, top, right, bottom = region
    return image.crop((
        round(left * image.width), round(top * image.height),
        round(right * image.width), round(bottom * image.height),
    ))


@dataclass(frozen=True)
class Detection:
    box: tuple[float, float, float, float]
    label: int
    confidence: float

    @property
    def center(self):
        left, top, right, bottom = self.box
        return (left + right) / 2, (top + bottom) / 2


def _infer(model, image):
    import numpy as np

    ratio = _INPUT_SIZE / max(image.size)
    width, height = (max(1, round(dimension * ratio)) for dimension in image.size)
    pad_x, pad_y = (_INPUT_SIZE - width) // 2, (_INPUT_SIZE - height) // 2
    letterbox = Image.new("RGB", (_INPUT_SIZE, _INPUT_SIZE), (114, 114, 114))
    letterbox.paste(image.resize((width, height), Image.Resampling.BILINEAR), (pad_x, pad_y))
    tensor = np.asarray(letterbox, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    rows = model.run(None, {model.get_inputs()[0].name: tensor})[0][0].T
    labels = rows[:, 4:].argmax(axis=1)
    scores = rows[np.arange(len(rows)), labels + 4]
    candidates = np.flatnonzero(scores >= 0.28)
    strongest = candidates[np.argsort(scores[candidates])[-160:]]
    for index in strongest[::-1]:
        x, y, width, height = rows[index, :4]
        if width <= 0 or height <= 0:
            continue
        yield Detection((
            (x - width / 2 - pad_x) / ratio, (y - height / 2 - pad_y) / ratio,
            (x + width / 2 - pad_x) / ratio, (y + height / 2 - pad_y) / ratio,
        ), int(labels[index]), float(scores[index]))


def _overlap(first, second):
    a, b, c, d = first
    e, f, g, h = second
    intersection = max(0, min(c, g) - max(a, e)) * max(0, min(d, h) - max(b, f))
    union = (c - a) * (d - b) + (g - e) * (h - f) - intersection
    return intersection / union if union else 0


def _suppress_duplicates(detections):
    kept = []
    for candidate in sorted(detections, key=lambda item: item.confidence, reverse=True):
        if all(_overlap(candidate.box, accepted.box) < 0.42 for accepted in kept):
            kept.append(candidate)
    return kept


def _decode_plate(detections, plate_box):
    left, top, right, bottom = plate_box
    glyphs = _suppress_duplicates(
        item for item in detections
        if _GLYPHS[item.label] and left <= item.center[0] <= right and top <= item.center[1] <= bottom
    )
    if len(glyphs) != 8:
        return None
    glyphs.sort(key=lambda item: item.center[0])
    text = normalize_iranian_plate("".join(_GLYPHS[item.label] for item in glyphs))
    if not text:
        return None
    score = 100 * min(item.confidence for item in glyphs)
    return {"plate": text, "confidence": round(score, 1), "country": "ir"}


def _zoom_plate(image, box):
    left, top, right, bottom = box
    margin_x, margin_y = (right - left) * 0.08, (bottom - top) * 0.12
    return image.crop((
        max(0, int(left - margin_x)), max(0, int(top - margin_y)),
        min(image.width, round(right + margin_x)), min(image.height, round(bottom + margin_y)),
    ))


def recognize_iranian(image_bytes, config):
    model = _available_model()
    if model is None:
        return []
    try:
        with Image.open(io.BytesIO(image_bytes)) as jpeg:
            image = _crop_frame(jpeg.convert("RGB"), config.get("region"))
        if min(image.size) < 8:
            return []
        floor = float(config.get("min_confidence", 75))
        detections = list(_infer(model, image))
        plates = _suppress_duplicates(item for item in detections if item.label == 0)
        hits = {}
        for plate in plates[:8]:
            result = _decode_plate(detections, plate.box)
            if not result or result["confidence"] < floor:
                zoomed = _zoom_plate(image, plate.box)
                if min(zoomed.size) < 8:
                    continue
                result = _decode_plate(_infer(model, zoomed), (0, 0, *zoomed.size))
            if result and result["confidence"] >= floor:
                prior = hits.get(result["plate"])
                if prior is None or prior["confidence"] < result["confidence"]:
                    hits[result["plate"]] = result
        return list(hits.values())
    except (OSError, RuntimeError, ValueError):
        logger.warning("Iranian plate inference failed for a frame", exc_info=True)
        return []
