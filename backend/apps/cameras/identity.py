"""Resolve retail brands from reported camera identity."""

import re


def camera_brand(manufacturer, model):
    brand = (manufacturer or "").strip()
    key = re.sub(r"[\W_]+", "", brand.casefold())
    model = (model or "").strip().upper()
    if key in {"hares", "haress", "حارس", "هارس"}:
        return "Hares"
    if key == "hilook":
        return "HiLook"
    # PEA is also used by firmware from Hares' brand owner, Pars Ertebat Afzar.
    # Match the observed Hares hardware, since PEA alone does not specify a model.
    if key in {"", "pea"} and model in {"IPC-E2F4D-I30", "IPC-E2F4D-I30/C"}:
        return "Hares"
    if key in {"", "hikvision", "hangzhouhikvision"} and model in {"IPC-T120-D", "IPC-D120"}:
        return "HiLook"
    return brand
