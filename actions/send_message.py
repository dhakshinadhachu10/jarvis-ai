
import json
import subprocess
import sys
import time
from pathlib import Path

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.06
    _PYAUTOGUI = True
except ImportError:
    _PYAUTOGUI = False

try:
    import pyperclip
    _PYPERCLIP = True
except ImportError:
    _PYPERCLIP = False


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def _get_os() -> str:
    try:
        path = _base_dir() / "config" / "api_keys.json"
        config = json.loads(path.read_text(encoding="utf-8"))
        return str(config.get("os_system", "windows")).lower()
    except Exception:
        return "windows"


def _require_pyautogui():
    if not _PYAUTOGUI:
        raise RuntimeError("Install pyautogui first.")


def _paste_text(text: str) -> None:
    _require_pyautogui()

    hotkey = (
        ("command", "v")
        if _get_os() == "mac"
        else ("ctrl", "v")
    )

    if _PYPERCLIP:
        pyperclip.copy(text)
        time.sleep(0.15)
        pyautogui.hotkey(*hotkey)
    else:
        pyautogui.write(text, interval=0.03)


def _open_app(app_name: str) -> bool:
    _require_pyautogui()

    try:
        if _get_os() == "windows":
            pyautogui.press("win")
            time.sleep(0.5)
            _paste_text(app_name)
            time.sleep(0.7)
            pyautogui.press("enter")
            time.sleep(3)
            return True

        if _get_os() == "mac":
            result = subprocess.run(
                ["open", "-a", app_name],
                capture_output=True,
                timeout=10
            )
            time.sleep(3)
            return result.returncode == 0

        return False

    except Exception:
        return False


def _send_whatsapp(receiver: str, message: str) -> str:
    if not receiver or not message:
        return "Recipient and message are required."

    if not _open_app("WhatsApp"):
        return "Could not open WhatsApp."

    time.sleep(1)

    # Search WhatsApp contacts.
    # This shortcut is not guaranteed to target the contact search
    # field in every WhatsApp Desktop version.
    pyautogui.hotkey("ctrl", "f")
    time.sleep(0.7)

    _paste_text(receiver)
    time.sleep(2)

    # Do not blindly select a search result or press Enter.
    # The selected contact cannot be verified by this code.
    return (
        "WhatsApp is open and recipient search is ready. "
        "Automatic sending is stopped because the recipient "
        "identity has not been verified."
    )


def _send_manual(
    app_name: str,
    receiver: str,
    message: str
) -> str:
    if not _open_app(app_name):
        return f"Could not open {app_name}."

    return (
        f"{app_name} opened. "
        "Please select the correct recipient and send manually."
    )


def _send_telegram(receiver: str, message: str) -> str:
    return _send_manual("Telegram", receiver, message)


def _send_signal(receiver: str, message: str) -> str:
    return _send_manual("Signal", receiver, message)


def _send_discord(receiver: str, message: str) -> str:
    return _send_manual("Discord", receiver, message)


def _send_instagram(receiver: str, message: str) -> str:
    import webbrowser

    webbrowser.open("https://www.instagram.com/direct/new/")
    return "Instagram opened. Please send manually."


def _send_messenger(receiver: str, message: str) -> str:
    import webbrowser

    webbrowser.open("https://www.messenger.com/")
    return "Messenger opened. Please send manually."


_PLATFORM_MAP = {
    "whatsapp": _send_whatsapp,
    "wp": _send_whatsapp,
    "wapp": _send_whatsapp,
    "telegram": _send_telegram,
    "tg": _send_telegram,
    "signal": _send_signal,
    "discord": _send_discord,
    "instagram": _send_instagram,
    "ig": _send_instagram,
    "insta": _send_instagram,
    "messenger": _send_messenger,
    "facebook": _send_messenger,
    "fb": _send_messenger,
}


def _resolve_platform(platform: str):
    key = platform.lower().strip()

    if key not in _PLATFORM_MAP:
        raise ValueError(f"Unsupported platform: {platform}")

    return _PLATFORM_MAP[key]


def send_message(
    parameters: dict,
    response=None,
    player=None,
    session_memory=None,
) -> str:

    params = parameters or {}

    receiver = str(params.get("receiver") or "").strip()
    message = str(params.get("message_text") or "").strip()
    platform = str(params.get("platform") or "whatsapp").strip()

    if not receiver:
        return "Please specify a recipient."

    if not message:
        return "Please specify a message."

    if not _PYAUTOGUI:
        return "PyAutoGUI is not installed."

    try:
        handler = _resolve_platform(platform)
        result = handler(receiver, message)

        print(
            f"[SendMessage] Operation completed via {platform}."
        )

        if player:
            player.write_log(
                f"[msg] Operation completed via {platform}."
            )

        return result

    except Exception as exc:
        print(
            f"[SendMessage] Failed: {type(exc).__name__}"
        )
        return "Message operation failed."
