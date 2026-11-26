
import threading
import time
import asyncio
import sys
import os
from pathlib import Path

try:
    from google import genai
    _GENAI_AVAILABLE = True
except ImportError:
    _GENAI_AVAILABLE = False

# Project root path
sys.path.append(str(Path(__file__).resolve().parent.parent))

try:
    from actions.send_message import _send_whatsapp
except ImportError:
    _send_whatsapp = None

# Windows notification support
try:
    from winsdk.windows.ui.notifications.management import (
        UserNotificationListener
    )
    from winsdk.windows.ui.notifications import NotificationKinds
    _WINSDK_AVAILABLE = True
except ImportError:
    _WINSDK_AVAILABLE = False


PLUGIN = {
    "name": "whatsapp_monitor",
    "description": (
        "Monitor WhatsApp notifications. "
        "Automatic replies require explicit opt-in."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "status": {
                "type": "STRING",
                "enum": ["on", "off"],
                "description": "Turn monitoring on or off."
            },
            "auto_reply": {
                "type": "BOOLEAN",
                "description": (
                    "Explicitly enable or disable automatic replies. "
                    "Defaults to false."
                )
            }
        },
        "required": ["status"],
    },
}


_monitor_thread = None
_monitoring_active = False
_auto_reply_enabled = False

_seen_notification_ids = set()
_state_lock = threading.Lock()


def _generate_dynamic_reply(sender, message):

    if not _GENAI_AVAILABLE:
        return None

    try:
        # API key comes from environment variable
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError("GEMINI_API_KEY is not configured.")

        client = genai.Client(api_key=api_key)

        prompt = (
            "You are Jarvis, an AI assistant. "
            "Write a short, polite reply to this WhatsApp message. "
            "Do not make promises or decisions on the user's behalf. "
            "If the message is urgent or sensitive, say the user "
            "will review it personally. Keep it under 2 sentences.\n\n"
            f"Sender: {sender}\n"
            f"Message: {message}"
        )

        response = client.models.generate_content(
            model="gemini-3.6-flash",
            contents=prompt
        )

        if not response.text:
            return None

        return response.text.strip()

    except Exception:
        # Do not print message contents or API details
        print("[WhatsApp Monitor] AI reply generation failed.")
        return None


async def _get_whatsapp_notifications(listener):

    notifs = await listener.get_notifications_async(
        NotificationKinds.TOAST
    )

    results = []

    for notification in notifs:
        try:
            app_name = (
                notification.app_info.display_info.display_name
            )

            if not app_name or "WhatsApp" not in app_name:
                continue

            bindings = notification.notification.visual.bindings
            texts = []

            for binding in bindings:
                for element in binding.get_text_elements():
                    if element.text:
                        texts.append(element.text)

            if texts:
                results.append({
                    "id": notification.id,
                    "sender": texts[0],
                    "message": texts[1] if len(texts) > 1 else ""
                })

        except Exception:
            continue

    return results


def _whatsapp_monitor_loop(player):

    global _monitoring_active
    global _auto_reply_enabled
    global _seen_notification_ids

    print("[WhatsApp Monitor] Monitoring started.")

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    try:
        listener = UserNotificationListener.current

        access = loop.run_until_complete(
            listener.request_access_async()
        )

        if access != 1:
            print("[WhatsApp Monitor] Notification access denied.")
            return

        while _monitoring_active:

            try:
                notifications = loop.run_until_complete(
                    _get_whatsapp_notifications(listener)
                )

                for notification in notifications:

                    notification_id = notification["id"]
                    sender = notification["sender"]
                    message = notification["message"]

                    with _state_lock:

                        if notification_id in _seen_notification_ids:
                            continue

                        _seen_notification_ids.add(notification_id)

                        reply_enabled = _auto_reply_enabled

                    # Monitoring only: do not send messages
                    if not reply_enabled:
                        if player:
                            try:
                                player.write_log(
                                    "JARVIS: New WhatsApp notification received. "
                                    "Auto-reply is disabled."
                                )
                            except Exception:
                                pass

                        continue

                    if not message.strip():
                        continue

                    # Generate AI response
                    reply_text = _generate_dynamic_reply(
                        sender,
                        message
                    )

                    if not reply_text:
                        continue

                    # Recheck opt-in immediately before sending
                    with _state_lock:
                        if not _auto_reply_enabled:
                            continue

                    if not _send_whatsapp:
                        print(
                            "[WhatsApp Monitor] Sending function unavailable."
                        )
                        continue

                    try:
                        result_status = _send_whatsapp(
                            sender,
                            reply_text
                        )
                    except Exception:
                        print(
                            "[WhatsApp Monitor] Message sending failed."
                        )
                        continue

                    # Do not log personal message or reply contents
                    if player:
                        try:
                            player.write_log(
                                "JARVIS: WhatsApp auto-reply processing "
                                "completed. Check WhatsApp to verify delivery."
                            )
                        except Exception:
                            pass

            except Exception:
                print(
                    "[WhatsApp Monitor] Notification processing error."
                )

            time.sleep(3)

    finally:
        loop.close()
        print("[WhatsApp Monitor] Monitoring stopped.")


def run(parameters: dict, player=None, session_memory=None) -> str:

    global _monitor_thread
    global _monitoring_active
    global _auto_reply_enabled

    status = str(
        parameters.get("status", "off")
    ).lower().strip()

    auto_reply = parameters.get("auto_reply", False)

    if not isinstance(auto_reply, bool):
        return "Error: auto_reply must be true or false."

    if status == "on":

        if not _WINSDK_AVAILABLE:
            return "Error: winsdk is not installed."

        if auto_reply:
            if not _GENAI_AVAILABLE:
                return "Error: Google GenAI library is not installed."

            if not os.getenv("GEMINI_API_KEY"):
                return "Error: GEMINI_API_KEY is not configured."

            if not _send_whatsapp:
                return "Error: WhatsApp sending function is unavailable."

        with _state_lock:
            _auto_reply_enabled = auto_reply

            if _monitoring_active:
                if auto_reply:
                    return (
                        "Monitoring is already active. "
                        "Automatic replies are enabled."
                    )

                return (
                    "Monitoring is active. "
                    "Automatic replies are disabled."
                )

            _monitoring_active = True

        _monitor_thread = threading.Thread(
            target=_whatsapp_monitor_loop,
            args=(player,),
            daemon=True
        )

        _monitor_thread.start()

        if auto_reply:
            return (
                "WhatsApp monitoring started. "
                "Automatic replies are enabled by explicit opt-in."
            )

        return (
            "WhatsApp monitoring started. "
            "Automatic replies are OFF."
        )

    elif status == "off":

        with _state_lock:
            _monitoring_active = False
            _auto_reply_enabled = False

        return (
            "WhatsApp monitoring stopped. "
            "Automatic replies disabled."
        )

    return "Invalid status. Use 'on' or 'off'."
