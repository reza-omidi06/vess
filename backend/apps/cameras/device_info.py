"""Discover camera identity and match it to the configured Hikvision recorder."""
import re
from urllib.parse import unquote, urlsplit

import requests
from django.conf import settings
from lxml import etree
from requests.auth import HTTPDigestAuth

from apps.mediactl.client import build_source_url

from . import onvif
from .identity import camera_brand


def _read_isapi(url, path, username, password):
    try:
        response = requests.get(
            url.rstrip("/") + path, auth=HTTPDigestAuth(username, password),
            timeout=(2, 3), allow_redirects=False,
        )
        if response.status_code != 200:
            return None
        parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
        root = etree.fromstring(response.content, parser)
    except (requests.RequestException, ValueError, etree.XMLSyntaxError):
        return None
    for node in root.iter():
        if isinstance(node.tag, str):
            node.tag = node.tag.rsplit("}", 1)[-1]
    return root


def recorder_channels():
    recorder = settings.HIKVISION_NVR
    if not recorder["URL"] or not recorder["USERNAME"]:
        return None
    root = _read_isapi(
        recorder["URL"], "/ISAPI/ContentMgmt/InputProxy/channels",
        recorder["USERNAME"], recorder["PASSWORD"],
    )
    if root is None or root.tag != "InputProxyChannelList":
        return None
    return root.findall(".//InputProxyChannel")


def detect(camera, channels, *, refresh=False):
    try:
        source = urlsplit(build_source_url(camera))
        recorder = settings.HIKVISION_NVR
        recorder_host = urlsplit(recorder["URL"]).hostname
    except ValueError:
        return {}
    if camera.organization.slug != recorder["ORGANIZATION"]:
        channels = None
    channel_match = re.search(r"/(?:Streaming|StreamingProxy)/channels/(\d+)$", source.path, re.I)
    proxy_channel = (
        str(int(channel_match[1]) // 100)
        if channel_match and source.hostname == recorder_host else None
    )
    matching = [
        channel for channel in (channels or [])
        if (proxy_channel and channel.findtext("id") == proxy_channel)
        or (not proxy_channel and source.hostname and source.hostname in {
            channel.findtext(".//ipAddress"), channel.findtext(".//hostName"),
        })
    ]
    nvr = matching[0] if len(matching) == 1 else None
    detected = {"device_protocol": camera.device_protocol}
    lost_match = channels is not None and nvr is None and camera.nvr_channel is not None
    if lost_match:
        detected.update(nvr_channel=None, device_protocol="ONVIF" if camera.onvif_enabled else "")
    if nvr is not None:
        if (channel := nvr.findtext("id", "").strip()).isdigit():
            detected["nvr_channel"] = int(channel)
        if protocol := nvr.findtext(".//proxyProtocol", "").strip():
            detected["device_protocol"] = protocol.upper()[:40]
        if manufacturer := nvr.findtext(".//manufacturer", "").strip():
            detected["manufacturer"] = manufacturer[:120]
        if model := nvr.findtext(".//model", "").strip():
            detected["model"] = model[:120]
    if source.hostname == recorder_host and not camera.onvif_host:
        # A recorder's identity is not the identity of its attached cameras.
        return _brand_fields(detected, camera)

    host = camera.onvif_host or source.hostname
    if not host or (camera.manufacturer and camera.model and not (refresh or lost_match)):
        return _brand_fields(detected, camera)
    username, password = camera.username, camera.password
    if host.lower().strip("[]") == source.hostname:
        username = username or unquote(source.username or "")
        password = password or unquote(source.password or "")
    info = {}
    if channel_match and not camera.onvif_host:
        address = f"[{host}]" if ":" in host else host
        device = _read_isapi(
            f"http://{address}:{camera.onvif_port}", "/ISAPI/System/deviceInfo", username, password,
        )
        if device is not None and device.tag == "DeviceInfo":
            info = {"manufacturer": device.findtext("manufacturer") or "Hikvision",
                    "model": device.findtext("model", "")}
            if nvr is None:
                detected["device_protocol"] = "HIKVISION"
    if not info:
        info = onvif.get_device_info(host, camera.onvif_port, username, password, camera.onvif_service)
        if info and nvr is None:
            detected["device_protocol"] = "ONVIF"
    for field in ("manufacturer", "model"):
        if value := (info.get(field) or "").strip():
            detected[field] = value[:120]
    return _brand_fields(detected, camera)


def _brand_fields(detected, camera):
    reported_brand = detected.get("manufacturer", camera.manufacturer)
    brand = camera_brand(reported_brand, detected.get("model", camera.model))
    if brand and ("manufacturer" in detected or brand != camera.manufacturer):
        detected["manufacturer"] = brand[:120]
    return detected
