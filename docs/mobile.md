# Mobile Setup Guide (Android & iPhone)

You can use **UniGrab** on mobile in two ways:

---

## Option 1: Standalone on Android (via Termux — No PC Required)

1. Install **Termux** (from F-Droid or GitHub Releases).
2. Run these commands in Termux:
   ```bash
   pkg update -y && pkg install -y git
   git clone https://github.com/ishant-sec/unigrab.git
   cd unigrab
   chmod +x termux-setup.sh
   ./termux-setup.sh
   ```
3. Grant storage permission when prompted (`termux-setup-storage`).
4. Open **`http://127.0.0.1:8000`** in Chrome/Firefox on your Android phone.

---

## Option 2: Use on Any Phone (Android / iPhone) via PC Wi-Fi

1. On your PC, start UniGrab in LAN mode:
   ```cmd
   python main.py --lan
   ```
2. Your terminal will print:
   - **Network URL**: e.g. `http://192.168.1.5:8000`
   - **Admin PIN** & **Guest PIN**
3. Connect your phone to the **same Wi-Fi**, open the **Network URL** in your mobile browser, and enter the **Guest PIN** (or **Admin PIN**).
