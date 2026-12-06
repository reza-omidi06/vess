"""
SMS / voice-call notification service.

Provider is configured via settings.NOTIFY (from environment):
  SMS_PROVIDER=console | kavenegar | twilio
  - kavenegar (Iranian SMS/TTS): KAVENEGAR_API_KEY, SMS_SENDER (line number)
  - twilio: TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM
  - console: logs the message (default — lets the whole pipeline run offline;
    swap the env var when you have an account, no code changes needed)

Both functions return True/False and never raise, so a provider outage can't
break the automation executor.
"""
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

TIMEOUT = 10


def _conf():
    return getattr(settings, "NOTIFY", {}) or {}


def sms_available():
    conf = _conf()
    if conf.get("PROVIDER") == "kavenegar":
        return bool(conf.get("KAVENEGAR_API_KEY"))
    if conf.get("PROVIDER") == "twilio":
        return all(conf.get(key) for key in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"))
    return False


def send_sms(phone, message):
    conf = _conf()
    provider = conf.get("PROVIDER", "console")
    try:
        if provider == "kavenegar":
            r = requests.get(
                f"https://api.kavenegar.com/v1/{conf['KAVENEGAR_API_KEY']}/sms/send.json",
                params={
                    "receptor": phone,
                    "message": message,
                    **({"sender": conf["SMS_SENDER"]} if conf.get("SMS_SENDER") else {}),
                },
                timeout=TIMEOUT,
            )
            ok = r.status_code == 200
        elif provider == "twilio":
            sid = conf["TWILIO_ACCOUNT_SID"]
            r = requests.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                auth=(sid, conf["TWILIO_AUTH_TOKEN"]),
                data={"To": phone, "From": conf.get("TWILIO_FROM", ""), "Body": message},
                timeout=TIMEOUT,
            )
            ok = r.status_code in (200, 201)
        else:  # console
            logger.warning("[SMS→%s] %s", phone, message)
            ok = True
        logger.info("send_sms provider=%s ok=%s", provider, ok)
        return ok
    except (requests.RequestException, KeyError) as exc:
        logger.error("send_sms failed (%s): %s", provider, type(exc).__name__)
        return False


def voice_call(phone, message):
    """Text-to-speech phone call reading the alarm message."""
    conf = _conf()
    provider = conf.get("PROVIDER", "console")
    try:
        if provider == "kavenegar":
            r = requests.get(
                f"https://api.kavenegar.com/v1/{conf['KAVENEGAR_API_KEY']}/call/maketts.json",
                params={"receptor": phone, "message": message},
                timeout=TIMEOUT,
            )
            ok = r.status_code == 200
        elif provider == "twilio":
            sid = conf["TWILIO_ACCOUNT_SID"]
            twiml = f'<Response><Say language="en-US">{message}</Say></Response>'
            r = requests.post(
                f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json",
                auth=(sid, conf["TWILIO_AUTH_TOKEN"]),
                data={"To": phone, "From": conf.get("TWILIO_FROM", ""), "Twiml": twiml},
                timeout=TIMEOUT,
            )
            ok = r.status_code in (200, 201)
        else:  # console
            logger.warning("[CALL→%s] %s", phone, message)
            ok = True
        logger.info("voice_call provider=%s to=%s ok=%s", provider, phone, ok)
        return ok
    except Exception as exc:
        logger.error("voice_call failed (%s): %s", provider, exc)
        return False
