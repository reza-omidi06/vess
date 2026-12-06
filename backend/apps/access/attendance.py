"""Attendance record ingestion for vendor exports and authenticated adapters."""

import csv
from io import StringIO

from django.db import transaction
from rest_framework.exceptions import ValidationError

from .models import AttendanceLog

MAX_RECORDS = 1_000
MAX_CSV_BYTES = 512 * 1024
REQUIRED_COLUMNS = {"person_code", "occurred_at"}
OPTIONAL_COLUMNS = {"person_name", "direction"}
CSV_DIRECTIONS = {"ورود": "in", "خروج": "out"}


def read_csv(upload):
    if upload.size > MAX_CSV_BYTES:
        raise ValidationError("حجم CSV نباید از ۵۱۲ کیلوبایت بیشتر باشد.")
    try:
        content = upload.read().decode("utf-8-sig")
        reader = csv.DictReader(StringIO(content, newline=""), strict=True)
        columns = reader.fieldnames or []
        if not REQUIRED_COLUMNS <= set(columns) <= REQUIRED_COLUMNS | OPTIONAL_COLUMNS or len(columns) != len(set(columns)):
            raise ValidationError("سرستون‌های CSV باید شامل person_code و occurred_at باشند.")
        records = []
        for row in reader:
            if len(records) == MAX_RECORDS:
                raise ValidationError("هر فایل حداکثر ۱۰۰۰ رکورد می‌پذیرد.")
            if None in row or None in row.values():
                raise ValidationError(f"تعداد ستون‌ها در ردیف {reader.line_num} درست نیست.")
            direction = row.get("direction", "").strip().lower()
            if direction:
                row["direction"] = CSV_DIRECTIONS.get(direction, direction)
            else:
                row.pop("direction", None)
            records.append(row)
        return records
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ValidationError("فایل باید CSV معتبر با کدگذاری UTF-8 باشد.") from exc


@transaction.atomic
def import_records(device, records):
    imported = 0
    for record in records:
        _, created = AttendanceLog.objects.get_or_create(
            device=device,
            person_code=record["person_code"],
            occurred_at=record["occurred_at"],
            direction=record["direction"],
            defaults={"person_name": record["person_name"]},
        )
        imported += int(created)
    return {"imported": imported, "duplicates": len(records) - imported}
