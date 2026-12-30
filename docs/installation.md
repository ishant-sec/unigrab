# Installation Guide

## Prerequisites

- **Python 3.9+** (`python3 --version`)
- **FFmpeg** (recommended for MP3 conversion and merging high-resolution video + audio streams)
  - **Windows**: `winget install Gyan.FFmpeg`
  - **macOS**: `brew install ffmpeg`
  - **Ubuntu / Debian**: `sudo apt install ffmpeg`

## Quick Install

1. Clone or download the repository:
   ```bash
   git clone https://github.com/ishant-sec/unigrab.git
   cd unigrab
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Start the local engine:
   - **Windows**: Double-click `UniGrab.bat` or run `python main.py`
   - **Linux / macOS**: Run `./launch.sh` or `python3 main.py`

4. Open `http://127.0.0.1:8000` in your browser.
