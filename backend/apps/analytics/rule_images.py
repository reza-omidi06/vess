"""Image selection, evidence crops and reference comparison for camera rules."""

import io
import secrets

from django.core.cache import cache
from PIL import Image, ImageChops, ImageDraw, ImageFilter

REFERENCE_SIZE = (192, 108)
REFERENCE_TTL_SECONDS = 20 * 60


def reference_cache_key(user_id, camera_id, token):
    return f"analytics:reference:{user_id}:{camera_id}:{token}"


def capture_reference(user_id, camera_id, jpeg):
    """Issue a short-lived reference for geometry selected on this exact frame."""
    with Image.open(io.BytesIO(jpeg)) as image:
        frame = _reference_frame(image)
        preview = image.convert("RGB")
        preview.thumbnail((960, 600))
    token = secrets.token_hex(16)
    cache.set(reference_cache_key(user_id, camera_id, token), frame.tobytes(), REFERENCE_TTL_SECONDS)
    buffer = io.BytesIO()
    preview.save(buffer, "JPEG", quality=88)
    return token, buffer.getvalue()


def _reference_frame(image):
    return image.convert("L").resize(REFERENCE_SIZE, Image.Resampling.BOX).filter(ImageFilter.GaussianBlur(0.75))


def selection_mask(size, regions, exclusions=()):
    width, height = size
    mask = Image.new("L", size)
    draw = ImageDraw.Draw(mask)
    for selected, fill in ((regions, 255), (exclusions, 0)):
        for left, top, right, bottom in selected:
            x1, y1 = round(left * width), round(top * height)
            x2, y2 = round(right * width), round(bottom * height)
            if x1 < x2 and y1 < y2:
                draw.rectangle((x1, y1, x2 - 1, y2 - 1), fill=fill)
    return mask


def crop_evidence(jpeg, regions, exclusions=()):
    """Save only selected pixels. Mask gaps between areas and any exclusions."""
    with Image.open(io.BytesIO(jpeg)) as image:
        image = image.convert("RGB")
        mask = selection_mask(image.size, regions, exclusions)
        bounds = mask.getbbox()
        if not bounds:
            return None
        cropped_mask = mask.crop(bounds)
        cropped = Image.composite(
            image.crop(bounds), Image.new("RGB", cropped_mask.size), cropped_mask,
        )
        buffer = io.BytesIO()
        cropped.save(buffer, "JPEG", quality=90)
    return buffer.getvalue()


def changed_object_percent(reference, jpeg, region, threshold):
    """Compare the selected object while discounting common lighting shifts."""
    background = Image.frombytes("L", REFERENCE_SIZE, bytes(reference))
    with Image.open(io.BytesIO(jpeg)) as image:
        candidate = _reference_frame(image)

    selected = selection_mask(REFERENCE_SIZE, [region])
    inside = selected.histogram()[255]
    if not inside:
        return None

    surrounding = ImageChops.invert(selected)
    outside = surrounding.histogram()[255]
    if outside >= 200:
        offsets = ImageChops.subtract(candidate, background, offset=128).histogram(mask=surrounding)
        remainder = outside // 2
        for middle, count in enumerate(offsets):
            remainder -= count
            if remainder < 0:
                break
        correction = middle - 128
        if correction:
            candidate = candidate.point(lambda value: max(0, min(255, value - correction)))
    difference = ImageChops.difference(candidate, background)
    if outside >= 200:
        outside_changed = sum(difference.histogram(mask=surrounding)[threshold:])
        if outside_changed / outside > 0.35:
            return None
    return sum(difference.histogram(mask=selected)[threshold:]) * 100 / inside
