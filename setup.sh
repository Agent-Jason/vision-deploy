#!/usr/bin/env bash
#
# Vision System — One-command setup
#
# Usage:
#   chmod +x setup.sh
#   ./setup.sh
#
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "============================================"
echo "  Vision System Setup"
echo "============================================"
echo ""

# ── 1. System packages ──────────────────────────────────────────────────────
echo "[1/6] Installing system packages (needs sudo)..."
echo "      You may be prompted for your password."
echo ""
sudo apt-get update -qq
sudo apt-get install -y -qq \
    python3 python3-venv python3-pip python3-dev \
    v4l-utils \
    ffmpeg \
    libgl1-mesa-glx libglib2.0-0 \
    wget curl \
    usbutils \
    2>&1 | tail -5

echo "      Done."
echo ""

# ── 2. USB camera permissions ────────────────────────────────────────────────
echo "[2/6] Setting up camera permissions..."
# Add current user to 'video' group (for /dev/video* access)
if ! groups "$USER" | grep -q '\bvideo\b'; then
    sudo usermod -aG video "$USER"
    echo "      Added $USER to 'video' group."
    echo "      NOTE: You must LOG OUT and LOG BACK IN for this to take effect."
else
    echo "      $USER already in 'video' group. OK."
fi
echo ""

# ── 3. Python virtual environment ───────────────────────────────────────────
VENV_DIR="$SCRIPT_DIR/venv"
echo "[3/6] Creating Python virtual environment..."
if [ ! -d "$VENV_DIR" ]; then
    python3 -m venv "$VENV_DIR"
    echo "      Created: $VENV_DIR"
else
    echo "      Already exists: $VENV_DIR"
fi

# Activate and upgrade pip
source "$VENV_DIR/bin/activate"
pip install --upgrade pip -q
echo ""

# ── 4. Python packages ──────────────────────────────────────────────────────
echo "[4/6] Installing Python packages..."
pip install -r "$SCRIPT_DIR/requirements.txt" -q
echo "      Installed: opencv-python, mediapipe, numpy"
echo ""

# ── 5. MediaPipe model ──────────────────────────────────────────────────────
MODEL_DIR="$SCRIPT_DIR/models"
MODEL_FILE="$MODEL_DIR/hand_landmarker.task"
echo "[5/6] Checking MediaPipe hand model..."
mkdir -p "$MODEL_DIR"
if [ -f "$MODEL_FILE" ]; then
    echo "      Model already present: $MODEL_FILE"
else
    echo "      Downloading hand_landmarker.task (8 MB)..."
    wget --no-check-certificate -q -O "$MODEL_FILE" \
        "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task"
    echo "      Downloaded."
fi
echo ""

# ── 6. Generate calibration board ───────────────────────────────────────────
echo "[6/6] Generating calibration board..."
python "$SCRIPT_DIR/gen_charuco_board.py"
echo ""

# ── Done ─────────────────────────────────────────────────────────────────────
echo "============================================"
echo "  Setup complete!"
echo "============================================"
echo ""
echo "  To use the system:"
echo ""
echo "    source venv/bin/activate"
echo "    python launch.py"
echo ""
echo "  If you just added yourself to the 'video' group,"
echo "  LOG OUT and LOG BACK IN first, then run the above."
echo ""
