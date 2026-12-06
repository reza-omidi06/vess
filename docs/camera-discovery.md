# Camera discovery and direct recording

PersianSecure runs camera discovery on the server's network. The built-in
ONVIF discovery sends a local IPv4 multicast probe. Each network where
discovery is needed must be reachable by multicast from the server. On a
multi-interface server, set `CAMERA_DISCOVERY_INTERFACES` to the IPv4 addresses
of the camera-facing interfaces. In a bridged container, multicast may not
reach the camera LAN.

With a configured read-only Hikvision NVR account, discovery also shows the
recorder's camera inventory to members of its configured organization. An
inventory result provides the reported camera IP and channel number. Select
it, then retrieve or enter the camera's direct stream address.

## Vendor discovery adapters

Install a vetted Python module in the backend runtime and register its
protocol in `CAMERA_DISCOVERY_ADAPTERS`. For example, an installation with
adapters for Hikvision and Uniview could use:

```dotenv
CAMERA_DISCOVERY_ADAPTERS=sadp=site_camera_adapters.hikvision,uniview=site_camera_adapters.unv
```

Each registered module runs as `python -m <module> --timeout <seconds>`. Its
job is to load the supported vendor SDK, execute read-only discovery on the
camera LAN, and return a JSON array on standard output. Keep credentials
and diagnostic messages out of that output. Example result:

```json
[
  {
    "host": "192.168.10.23",
    "name": "Front entrance",
    "manufacturer": "Example",
    "model": "IPC-200",
    "onvif_port": 80,
    "rtsp_port": 554,
    "rtsp_path": "/stream1"
  }
]
```

`host` is a local IP address. Supply the optional connection fields only
when the SDK reports them. PersianSecure combines results for the same IP
and shows which discovery methods responded. With a compatible SDK, a site
can add another protocol by installing a module and restarting the backend.
The app source stays independent of the vendor SDK.

| Adapter ID | Integration reference |
| --- | --- |
| `sadp` | [Hikvision Open Platform and SADP SDK](https://open.hikvision.com/osp), [Hikvision and HiLook SADP tool](https://pro-av.hikvision.com/en/support/tools/hitools/clc14d7e1a69a237dd/) |
| `searchconfig` | [Tiandy SDK and SearchConfig Tool downloads](https://abroad.help.tiandycloud.com/server.html), [SearchConfig Tool guide](https://en.tiandy.com/ueditor/php/upload/file/20230905/1693880580495056.pdf) |
| `uniview` | [Uniview Network Device SDK](https://global.uniview.com/Support/Download_Center/SDK/) and [EZTools](https://www.uniview.com/Support/Download_Center/Maintenance/) |
| `hares` | [Hares camera specifications](https://hares.tech/product-category/video-surveillance-systems/network-product/network-camera/) list ONVIF and SDK support by model. Confirm availability of the proprietary discovery SDK with Hares. Existing `haress` adapter registrations are accepted. |

## Recording and playback

Select a discovered camera or enter its IP address and credentials. Use
**Get camera stream address** to read the direct stream over ONVIF. The
ONVIF port and manual RTSP fields are under **Advanced connection settings**.
Choose the recording folder in Settings → Storage and start recording for
each camera there or on the Cameras page. MediaMTX pulls the stream from the
saved address and writes segments to the selected server folder. The recording
index provides those segments for playback.
