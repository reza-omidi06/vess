"""Normalize results from local ONVIF discovery and optional vendor adapters."""
import json
import logging
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv6Address, ip_address
from urllib.parse import urlsplit

from django.conf import settings

from . import device_info, onvif
from .identity import camera_brand

logger = logging.getLogger(__name__)

DEFAULT_PROTOCOLS = {
    "onvif": "ONVIF",
    "sadp": "Hikvision SADP",
    "searchconfig": "Tiandy SearchConfig",
    "hares": "Hares",
    "uniview": "Uniview EZTools",
}


def _port(value):
    try:
        port = int(value)
    except (TypeError, ValueError):
        return None
    return port if 1 <= port <= 65535 else None


def _normalize(row, protocol):
    if not isinstance(row, dict):
        return None
    try:
        address = ip_address(row.get("host", ""))
    except (ValueError, TypeError):
        return None
    if isinstance(address, IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    if not address.is_private or address.is_loopback or address.is_multicast or address.is_unspecified:
        return None

    result = {"host": str(address), "protocols": [protocol]}
    for field in ("name", "manufacturer", "model"):
        if isinstance(value := row.get(field), str) and value.strip():
            result[field] = value.strip()[:120]
    if port := _port(row.get("port") if protocol == "onvif" else row.get("onvif_port")):
        result["onvif_port"] = port
        if isinstance(endpoint := row.get("xaddr"), str) and len(endpoint) <= 500:
            if onvif.service_url(endpoint, str(address), port):
                result["onvif_service"] = endpoint
    if port := _port(row.get("rtsp_port")):
        result["rtsp_port"] = port
    if protocol == "nvr" and (channel := _port(row.get("nvr_channel"))):
        result["nvr_channel"] = channel
    if isinstance(path := row.get("rtsp_path"), str) and path.startswith("/") and len(path) <= 255:
        result["rtsp_path"] = path
    return result


def _configured_adapters():
    adapters = {}
    for entry in getattr(settings, "CAMERA_DISCOVERY_ADAPTERS", []):
        protocol, _, module = entry.partition("=")
        if protocol == "haress":
            protocol = "hares"
        if (protocol not in {"onvif", "nvr"} and re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", protocol)
                and re.fullmatch(r"[a-zA-Z_]\w*(\.[a-zA-Z_]\w*)*", module)):
            adapters[protocol] = module
    return adapters


def _run_adapter(module, timeout):
    result = subprocess.run(
        [sys.executable, "-m", module, "--timeout", str(timeout)],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout + 3, check=True,
    )
    rows = json.loads(result.stdout)
    if not isinstance(rows, list):
        raise ValueError("Discovery adapter must return a JSON array.")
    return rows


def _recorder_inventory():
    channels = device_info.recorder_channels()
    if channels is None:
        raise ConnectionError("The recorder inventory could not be read.")
    recorder_host = urlsplit(settings.HIKVISION_NVR["URL"]).hostname
    devices = []
    for channel in channels:
        descriptor = channel.find("sourceInputPortDescriptor")
        if descriptor is None:
            descriptor = channel.find("srcInputPortDescriptor")
        if descriptor is None:
            continue
        host = descriptor.findtext("ipAddress", "").strip()
        if not host or host == recorder_host:
            continue
        entry = {
            "host": host,
            "name": channel.findtext("name"),
            "manufacturer": descriptor.findtext("manufacturer"),
            "model": descriptor.findtext("model"),
        }
        logical_channel = channel.findtext("id", "").strip()
        if logical_channel.isascii() and logical_channel.isdecimal() and len(logical_channel) <= 5:
            entry["nvr_channel"] = int(logical_channel)
        if descriptor.findtext("proxyProtocol", "").strip().upper() == "ONVIF":
            entry["onvif_port"] = descriptor.findtext("managePortNo")
        devices.append(entry)
    return devices


def discover_devices(timeout, *, organization_slug=None):
    modules = _configured_adapters()
    recorder = settings.HIKVISION_NVR
    search_recorder = (
        organization_slug is not None and organization_slug == recorder["ORGANIZATION"]
        and bool(recorder["URL"] and recorder["USERNAME"])
    )
    labels = DEFAULT_PROTOCOLS | {key: key for key in modules if key not in DEFAULT_PROTOCOLS}
    if search_recorder:
        labels["nvr"] = "NVR inventory"
    devices = {}
    with ThreadPoolExecutor(max_workers=len(modules) + 1 + search_recorder) as executor:
        searches = {"onvif": executor.submit(onvif.discover, timeout)}
        searches.update({
            protocol: executor.submit(_run_adapter, module, timeout)
            for protocol, module in modules.items()
        })
        if search_recorder:
            searches["nvr"] = executor.submit(_recorder_inventory)
        protocols = [
            {"id": protocol, "label": label, "status": "unconfigured"}
            for protocol, label in labels.items()
        ]
        for info in protocols:
            protocol = info["id"]
            if protocol not in searches:
                continue
            try:
                found = searches[protocol].result()
            except (OSError, subprocess.SubprocessError, ValueError):
                logger.warning("Camera discovery adapter failed: %s", protocol)
                info["status"] = "failed"
                continue
            info["status"] = "searched"
            for row in found[:512]:
                device = _normalize(row, protocol)
                if not device:
                    continue
                host = device["host"]
                if host in devices:
                    existing = devices[host]
                    existing["protocols"] = list(dict.fromkeys(existing["protocols"] + device["protocols"]))
                    for key, value in device.items():
                        existing.setdefault(key, value)
                else:
                    devices[host] = device
    for device in devices.values():
        if brand := camera_brand(device.get("manufacturer"), device.get("model")):
            device["manufacturer"] = brand
    return {"devices": sorted(devices.values(), key=lambda item: item["host"]), "protocols": protocols}
