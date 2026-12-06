"""Schedule, incident lifecycle and directional crossing for local rules."""
from math import hypot

from django.core.cache import cache
from django.utils import timezone
from PIL import Image, ImageChops


def armed(config, now=None):
    windows = config.get("schedule")
    if not windows:
        return True
    local = timezone.localtime(now)
    day, clock = local.weekday(), local.strftime("%H:%M")
    previous_day = (day - 1) % 7
    return any(
        window["day"] == day and window["start"] <= clock < window["end"]
        if window["start"] < window["end"] else
        (window["day"] == day and clock >= window["start"])
        or (window["day"] == previous_day and clock < window["end"])
        for window in windows
    )


def reset_incident(rule_id, *, clear_cooldown=False):
    keys = [f"analytics:incident:{rule_id}:{part}" for part in ("since", "emitted")]
    if clear_cooldown:
        keys += [
            f"analytics:incident:{rule_id}:cooldown",
            f"analytics:interval:{rule_id}",
            f"analytics:motion:frame:{rule_id}",
            f"analytics:tripwire:background:{rule_id}",
            *(f"analytics:tripwire:cooldown:{rule_id}:{index}" for index in range(12)),
        ]
    cache.delete_many(keys)


def should_notify(rule, detected):
    """Wait for a continuous detection and emit once until the scene clears."""
    config = rule.config
    if not detected or not armed(config):
        reset_incident(rule.pk)
        return False
    prefix = f"analytics:incident:{rule.pk}"
    since_key, emitted_key = f"{prefix}:since", f"{prefix}:emitted"
    delay = config.get("min_active_seconds", 0)
    lifetime = max(delay + 60, rule.interval_seconds * 4)
    if cache.touch(emitted_key, lifetime):
        return False
    now = timezone.now().timestamp()
    cache.add(since_key, now, lifetime)
    since = cache.get(since_key, now)
    cache.touch(since_key, lifetime)
    if now - since < delay:
        return False
    if not cache.add(f"{prefix}:cooldown", True, config.get("cooldown_seconds", 60)):
        return False
    cache.set(emitted_key, True, lifetime)
    return True


def foreground_center(background, frame, threshold):
    """Find a single compact cluster of changed pixels. Reject broad scene changes."""
    size = (112, 64)
    background = background.convert("L").resize(size, Image.Resampling.BOX)
    frame = frame.convert("L").resize(size, Image.Resampling.BOX)
    diff = ImageChops.difference(background, frame)
    mask = diff.point(lambda pixel: 255 if pixel >= threshold else 0)
    bounds = mask.getbbox()
    if bounds is None:
        return None
    left, top, right, bottom = bounds
    width, height = size
    pixels = mask.load()
    coordinates = [
        (x, y)
        for y in range(top, bottom)
        for x in range(left, right)
        if pixels[x, y]
    ]
    count = len(coordinates)
    if not 8 <= count <= width * height / 3 or count < (right - left) * (bottom - top) / 4:
        return None
    return [
        sum(x for x, _ in coordinates) / count / width,
        sum(y for _, y in coordinates) / count / height,
    ]


def crossing_direction(line, first, second):
    if first is None or second is None:
        return None
    (x, y), (end_x, end_y) = line
    dx, dy = end_x - x, end_y - y
    length = hypot(dx, dy)
    if length <= 0.02:
        return None
    before = (dx * (first[1] - y) - dy * (first[0] - x)) / length
    after = (dx * (second[1] - y) - dy * (second[0] - x)) / length
    if before * after >= 0 or min(abs(before), abs(after)) < 0.004:
        return None
    fraction = before / (before - after)
    hit_x = first[0] + fraction * (second[0] - first[0])
    hit_y = first[1] + fraction * (second[1] - first[1])
    along = ((hit_x - x) * dx + (hit_y - y) * dy) / (length * length)
    if 0 <= along <= 1:
        return "a-to-b" if before < 0 else "b-to-a"
    return None


def tripwire_hits(lines, centers, allowed_direction):
    """Evaluate every line independently, retaining the last stable point near a line."""
    for index, line in enumerate(lines):
        (x, y), (end_x, end_y) = line
        dx, dy = end_x - x, end_y - y
        length = hypot(dx, dy)
        previous = None
        for frame_index, center in enumerate(centers):
            if center is None:
                previous = None
                continue
            distance = abs(dx * (center[1] - y) - dy * (center[0] - x))
            if distance < 0.004 * length:
                continue
            direction = crossing_direction(line, previous, center)
            if direction and allowed_direction in ("both", direction):
                yield index, frame_index, direction
                break
            previous = center
