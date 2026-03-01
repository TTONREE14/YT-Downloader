#!/bin/bash
set -e

echo "=== YT-Downloader Installer ==="
echo ""

# Check for Python 3
if ! command -v python3 &> /dev/null; then
    echo "[ERROR] Python 3 is not installed. Install it with:"
    echo "  sudo apt install python3 python3-pip python3-venv"
    exit 1
fi

# Check for ffmpeg (needed for merging audio/video and mp3 conversion)
if ! command -v ffmpeg &> /dev/null; then
    echo "[WARNING] ffmpeg is not installed. It is required for MP3 conversion and best quality MP4."
    echo "  Install it with: sudo apt install ffmpeg"
    echo ""
fi

# Create virtual environment
echo "[*] Creating virtual environment..."
python3 -m venv venv

# Activate and install dependencies
echo "[*] Installing dependencies..."
source venv/bin/activate
pip install --upgrade pip -q
pip install -r requirements.txt -q

echo ""
echo "[OK] Installation complete!"
echo ""
echo "Usage:"
echo "  source venv/bin/activate"
echo "  python3 downloader.py"
echo ""
echo "Or simply run:"
echo "  ./run.sh"
