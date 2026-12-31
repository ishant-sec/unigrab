"""UniGrab entry point."""

from __future__ import annotations

import argparse
import socket
import uvicorn

from backend.config import SettingsStore


def _lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def main() -> None:
    parser = argparse.ArgumentParser(description="UniGrab — Local Download Engine")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on (default: 8000)")
    parser.add_argument("--lan", action="store_true", help="Enable LAN access (requires PIN auth)")
    args = parser.parse_args()

    cfg_store = SettingsStore()
    if args.lan and not cfg_store.settings.lan_access:
        cfg_store.update({"lan_access": True})

    lan_on = cfg_store.settings.lan_access
    host = "0.0.0.0" if lan_on else "127.0.0.1"

    print("UniGrab Engine Started ✅")
    print(f"Local URL   : http://127.0.0.1:{args.port}")
    if lan_on:
        print(f"Network URL : http://{_lan_ip()}:{args.port}")
        print(f"Admin PIN   : {cfg_store.settings.lan_pin}")
        print(f"Guest PIN   : {cfg_store.settings.guest_pin}")
    print(f"Save Folder : {cfg_store.settings.download_dir}")

    uvicorn.run("backend.main:app", host=host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
