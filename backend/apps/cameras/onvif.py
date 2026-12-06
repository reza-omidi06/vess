"""
ONVIF helpers: network discovery, profile/stream-URI retrieval and PTZ moves.

Uses onvif-zeep (WSDL client). All functions degrade gracefully — if the
library or the device is unavailable they return empty/False rather than
raising, so the API stays responsive.
"""
import logging
import socket
from time import monotonic
from urllib.parse import unquote, urlsplit, urlunsplit
from uuid import uuid4
from xml.etree import ElementTree

from django.conf import settings

from .identity import camera_brand

logger = logging.getLogger(__name__)

DISCOVERY_NS = "http://schemas.xmlsoap.org/ws/2005/04/discovery"
ADDRESSING_NS = "http://schemas.xmlsoap.org/ws/2004/08/addressing"
MULTICAST_ENDPOINT = ("239.255.255.250", 3702)
VIDEO_SCOPES = {
    "onvif://www.onvif.org/type/video_encoder",
    "onvif://www.onvif.org/profile/streaming",
    "onvif://www.onvif.org/profile/t",
}


def _matches(datagram, peer, message_id):
    if b"<!DOCTYPE" in datagram or b"\x00" in datagram:
        return
    try:
        root = ElementTree.fromstring(datagram)
    except ElementTree.ParseError:
        return
    if root.findtext(f".//{{{ADDRESSING_NS}}}RelatesTo") != message_id:
        return
    for match in root.iter(f"{{{DISCOVERY_NS}}}ProbeMatch"):
        types = match.findtext(f"{{{DISCOVERY_NS}}}Types", "").split()
        scopes = match.findtext(f"{{{DISCOVERY_NS}}}Scopes", "").split()
        if not (any(value.rsplit(":", 1)[-1] == "NetworkVideoTransmitter" for value in types)
                or any(value.lower().rstrip("/") in VIDEO_SCOPES for value in scopes)):
            continue
        names = {}
        for key, prefix in (
            ("name", "onvif://www.onvif.org/name/"),
            ("model", "onvif://www.onvif.org/hardware/"),
        ):
            if scope := next((value for value in scopes if value.startswith(prefix)), None):
                names[key] = unquote(scope[len(prefix):])
        for value in match.findtext(f"{{{DISCOVERY_NS}}}XAddrs", "").split():
            try:
                url = urlsplit(value)
                if (url.scheme in ("http", "https") and url.username is None and url.password is None
                        and url.hostname == peer):
                    yield {"xaddr": value, "host": peer, "port": url.port or (443 if url.scheme == "https" else 80), **names}
            except ValueError:
                continue


def discover(timeout=4):
    """Send one multicast WS-Discovery Probe over each selected IPv4 interface."""
    message_id = f"urn:uuid:{uuid4()}"
    payload = f"""<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"
      xmlns:a="{ADDRESSING_NS}" xmlns:d="{DISCOVERY_NS}">
      <s:Header><a:MessageID>{message_id}</a:MessageID>
      <a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To>
      <a:Action>{DISCOVERY_NS}/Probe</a:Action></s:Header>
      <s:Body><d:Probe /></s:Body></s:Envelope>""".encode()

    found = {}
    interfaces = getattr(settings, "CAMERA_DISCOVERY_INTERFACES", []) or ["0.0.0.0"]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as probe:
        probe.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        for interface in interfaces:
            probe.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(interface))
            probe.sendto(payload, MULTICAST_ENDPOINT)
        deadline = monotonic() + timeout
        while (remaining := deadline - monotonic()) > 0 and len(found) < 512:
            probe.settimeout(remaining)
            try:
                data, (peer, _) = probe.recvfrom(65535)
            except socket.timeout:
                break
            for device in _matches(data, peer, message_id):
                found.setdefault((device["host"], device["port"]), device)
    return list(found.values())


def service_url(endpoint, host, port=None):
    try:
        url = urlsplit(endpoint)
        if (url.scheme in ("http", "https") and url.hostname == host.lower().strip("[]")
                and url.username is None and url.password is None and not url.fragment
                and (port is None or port == (url.port or (443 if url.scheme == "https" else 80)))):
            return endpoint
    except ValueError:
        pass
    return None


def probe_device(host, port, username, password, endpoint=""):
    """Read the identity, advertised services and primary stream using a single login."""
    result = {"info": {}, "rtsp_url": None, "capabilities": {"profiles": 0, "services": []}}
    cam = _connect(host, port, username, password, endpoint)
    if not cam:
        return result

    result["info"] = _device_info(cam)
    try:
        services = cam.devicemgmt.GetServices({"IncludeCapability": False}) or []
        namespaces = {getattr(item, "Namespace", "") for item in services}
        standard = {
            "http://www.onvif.org/ver20/ptz/wsdl": "ptz",
            "http://www.onvif.org/ver10/events/wsdl": "events",
            "http://www.onvif.org/ver20/analytics/wsdl": "analytics",
        }
        result["capabilities"]["services"] = sorted(standard[value] for value in namespaces if value in standard)
    except Exception:
        logger.debug("ONVIF device did not return its service list.")

    try:
        media = cam.create_media_service()
        profiles = media.GetProfiles() or []
        result["capabilities"]["profiles"] = len(profiles)
        if profiles:
            req = media.create_type("GetStreamUri")
            req.ProfileToken = profiles[0].token
            req.StreamSetup = {"Stream": "RTP-Unicast", "Transport": {"Protocol": "RTSP"}}
            uri = urlsplit(media.GetStreamUri(req).Uri)
            if uri.scheme in ("rtsp", "rtsps") and uri.hostname:
                target = host.strip("[]") if uri.hostname in ("0.0.0.0", "localhost", "127.0.0.1", "::") else uri.hostname
                if target.casefold() == host.strip("[]").casefold():
                    netloc = f"[{target}]" if ":" in target else target
                    if uri.port:
                        netloc += f":{uri.port}"
                    result["rtsp_url"] = urlunsplit((uri.scheme, netloc, uri.path, uri.query, ""))
    except Exception:
        logger.debug("ONVIF device did not return a primary stream URI.")
    return result


def get_device_info(host, port, username, password, endpoint=""):
    cam = _connect(host, port, username, password, endpoint)
    return _device_info(cam) if cam else {}


def _device_info(cam):
    try:
        dev = cam.devicemgmt.GetDeviceInformation()
        model = getattr(dev, "Model", "")
        return {
            "manufacturer": camera_brand(getattr(dev, "Manufacturer", ""), model),
            "model": model,
            "firmware": getattr(dev, "FirmwareVersion", ""),
        }
    except Exception:
        return {}


def ptz_move(camera, pan=0.0, tilt=0.0, zoom=0.0):
    """Continuous PTZ move. pan/tilt/zoom in [-1, 1]. Returns True on success."""
    cam = _connect(
        camera.onvif_host or camera.host,
        camera.onvif_port,
        camera.username,
        camera.password,
        camera.onvif_service,
    )
    if not cam:
        return False
    try:
        media = cam.create_media_service()
        ptz = cam.create_ptz_service()
        token = media.GetProfiles()[0].token
        req = ptz.create_type("ContinuousMove")
        req.ProfileToken = token
        req.Velocity = {
            "PanTilt": {"x": pan, "y": tilt},
            "Zoom": {"x": zoom},
        }
        ptz.ContinuousMove(req)
        return True
    except Exception as exc:
        logger.warning("ptz_move failed: %s", exc)
        return False


def ptz_stop(camera):
    cam = _connect(
        camera.onvif_host or camera.host, camera.onvif_port, camera.username, camera.password, camera.onvif_service
    )
    if not cam:
        return False
    try:
        media = cam.create_media_service()
        ptz = cam.create_ptz_service()
        token = media.GetProfiles()[0].token
        ptz.Stop({"ProfileToken": token, "PanTilt": True, "Zoom": True})
        return True
    except Exception:
        return False


def ptz_goto_preset(camera, token):
    cam = _connect(
        camera.onvif_host or camera.host, camera.onvif_port, camera.username, camera.password, camera.onvif_service
    )
    if not cam:
        return False
    try:
        media = cam.create_media_service()
        ptz = cam.create_ptz_service()
        profile_token = media.GetProfiles()[0].token
        ptz.GotoPreset({"ProfileToken": profile_token, "PresetToken": token})
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------- #
def _connect(host, port, username, password, endpoint=""):
    try:
        from onvif import ONVIFCamera
        from onvif.client import SERVICES
        from requests import Session
        from zeep.transports import Transport
    except Exception as exc:  # pragma: no cover
        logger.info("onvif-zeep unavailable: %s", exc)
        return None
    class CameraServices(ONVIFCamera):
        def get_definition(self, name, portType=None):
            address, wsdl, binding = super().get_definition(name, portType)
            if name == "devicemgmt" and endpoint:
                address = endpoint
            return address, wsdl, binding

        def update_xaddrs(self):
            self.dt_diff = None
            self.xaddrs = {}
            self.devicemgmt = self.create_devicemgmt_service()
            capabilities = self.devicemgmt.GetCapabilities({"Category": "All"})
            for name in capabilities:
                binding = SERVICES.get(name.lower())
                capability = capabilities[name]
                if binding and capability is not None:
                    address = getattr(capability, "XAddr", None)
                    if address and service_url(address, host):
                        self.xaddrs[binding["ns"]] = address

    try:
        if endpoint and not service_url(endpoint, host, port):
            return None
        session = Session()
        session.trust_env = False
        address = f"[{host.strip('[]')}]" if ":" in host else host
        scheme = "https" if port == 443 else "http"
        return CameraServices(
            f"{scheme}://{address}", int(port or 80), username, password,
            transport=Transport(session=session, timeout=3, operation_timeout=3),
        )
    except Exception:
        logger.debug("ONVIF connection failed (%s:%s).", host, port)
        return None
