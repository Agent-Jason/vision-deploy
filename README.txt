========================================================================
  VISION SYSTEM — Hand Tracking Deployment Package
========================================================================

This package provides real-time 3D hand skeleton tracking using stereo
(dual-eye) USB cameras. It detects 21 hand keypoints per hand in each
eye, then triangulates them into 3D coordinates (millimeters).

Use this to set up and verify camera placement on your assembly line.


========================================================================
  WHAT'S IN THE BOX
========================================================================

  setup.sh             One-command system setup (run this first)
  launch.py            Main menu — start here after setup
  detect_cameras.py    Find connected cameras and their capabilities
  calibrate_camera.py  Per-camera stereo calibration
  live_tracker.py      Real-time 3D hand tracking with quality metrics
  gen_charuco_board.py Generate calibration board image
  models/              MediaPipe hand detection model (8 MB)
  calibration/         Calibration board + per-camera calibration files
  configs/             Camera configuration (auto-generated)
  requirements.txt     Python package list


========================================================================
  SYSTEM REQUIREMENTS
========================================================================

  - Ubuntu 22.04 (tested)
  - Python 3.10 or newer
  - USB stereo cameras (dual-eye, side-by-side output)
  - A monitor with display (for live preview windows)
  - Internet access (first-time setup only, for pip install)


========================================================================
  STEP-BY-STEP SETUP
========================================================================

  NOTE: Lines starting with $ are terminal commands.
        Open a terminal (Ctrl+Alt+T) and type them exactly.


  STEP 1: EXTRACT THE PACKAGE
  ---------------------------

  Copy the vision_deploy folder to your home directory:

    $ cp -r vision_deploy ~/vision_deploy
    $ cd ~/vision_deploy


  STEP 2: RUN SETUP
  -----------------

  This installs all required software. Takes about 5 minutes.
  You will be asked for your password (for sudo).

    $ chmod +x setup.sh
    $ ./setup.sh

  What it does:
    - Installs system packages (v4l-utils, ffmpeg, etc.)
    - Adds your user to the 'video' group (camera access)
    - Creates a Python virtual environment
    - Installs Python packages (opencv, mediapipe, numpy)
    - Downloads the hand detection model (8 MB)
    - Generates the calibration board image

  *** IMPORTANT: If this is your first time, LOG OUT and LOG BACK IN
  after setup finishes. This activates the 'video' group for camera
  access. Then come back to Step 3. ***


  STEP 3: ACTIVATE THE ENVIRONMENT
  ---------------------------------

  Every time you open a new terminal, run this first:

    $ cd ~/vision_deploy
    $ source venv/bin/activate

  You should see (venv) at the start of your terminal prompt.


  STEP 4: DETECT CAMERAS
  -----------------------

  Plug in all your stereo cameras, then:

    $ python launch.py

  Select option 1 (Detect cameras). This will:
    - Find all connected cameras
    - Show their supported resolutions
    - Pick a default stereo resolution for each
    - Save configuration to configs/cameras.json

  If a camera is NOT detected:
    - Unplug and re-plug the USB cable
    - Try a different USB port
    - Check: ls /dev/video*  (should show devices)
    - Check: lsusb  (should show the camera)


  STEP 5: PRINT THE CALIBRATION BOARD
  ------------------------------------

  A calibration board image was generated at:

    calibration/charuco_board.png

  Print it:
    1. Open the file (double-click or: eog calibration/charuco_board.png)
    2. Print at EXACTLY 100% scale (disable "fit to page")
    3. Measure one white square with a ruler — should be 30mm
       If different, note the actual measurement for Step 6
    4. Tape the printed board flat onto rigid cardboard or clipboard
       (it must be FLAT — no bending or curling)


  STEP 6: CALIBRATE EACH CAMERA
  ------------------------------

  In launch.py, select option 2 (Calibrate a camera).
  Pick the camera you want to calibrate.

  The calibration window will open showing left and right eye views.

  Hold the calibration board in front of the camera:
    - The system auto-captures when you hold still
    - Move to a NEW position after each capture
    - Cover different angles, distances, and positions:
      * Close (30 cm) and far (1 m)
      * Tilted left, right, up, down
      * All four corners of the view
      * Center of the view
    - Need 30 frames — takes about 2 minutes

  If your printed square is not exactly 30mm:
    $ python calibrate_camera.py cam_0 --square-mm 28.5
    (replace 28.5 with your measured size)

  Good calibration: RMS < 1.0 pixels
  Repeat for each camera.


  STEP 7: LIVE 3D HAND TRACKING
  ------------------------------

  In launch.py, select option 3 (Live 3D tracker).
  Pick a calibrated camera.

  The live view shows:
    - Skeleton overlay on both eyes (colored joints and bones)
    - FPS counter
    - Detection rate (L=left eye, R=right eye)
    - Reprojection error (lower = better calibration)
    - 3D wrist position (X, Y, Z in millimeters)
    - Quality grade: GOOD / OK / POOR

  For camera angle adjustment:
    - Aim for detection rate > 70% in both eyes
    - Aim for reprojection error < 2.0 pixels
    - Move your hands through the working area to verify coverage

  Keys:
    Q = quit
    R = toggle stereo rectification
    S = save screenshot


  STEP 8: RUN ALL CAMERAS
  ------------------------

  In launch.py, select option 4 (Run all cameras).
  This launches one tracker window per calibrated camera.
  Press Q in any window to close it, or Ctrl+C in the terminal
  to stop all.


========================================================================
  TROUBLESHOOTING
========================================================================

  Run the health check first (launch.py option 5) to diagnose issues.

  PROBLEM: "Cannot open camera"
  FIX:
    - Check USB connection (unplug/replug)
    - Run: ls /dev/video*
    - Run: python detect_cameras.py
    - Device numbers change on replug — re-detect after reconnecting

  PROBLEM: "Permission denied" for /dev/video*
  FIX:
    - Run: sudo usermod -aG video $USER
    - LOG OUT and LOG BACK IN (this is required!)
    - Verify: groups  (should include 'video')

  PROBLEM: Camera shows black/no image
  FIX:
    - Some cameras need a few seconds to warm up
    - Try a different USB port (prefer USB 3.0 blue ports)
    - Check if another program is using the camera

  PROBLEM: Low FPS (< 15)
  FIX:
    - Use a lower resolution (edit configs/cameras.json)
    - Use USB 3.0 ports
    - Don't run all 4 cameras on the same USB controller
      (spread across different USB ports/hubs)
    - Close other applications

  PROBLEM: Poor hand detection
  FIX:
    - Ensure good lighting (avoid strong backlighting)
    - Hands should be clearly visible (not too close/far)
    - Optimal range: 30cm to 100cm from camera
    - Avoid gloves or very dark skin in low light

  PROBLEM: High reprojection error (> 3.0 px)
  FIX:
    - Re-calibrate at the same resolution you're running
    - Use more calibration frames (40+)
    - Ensure calibration board is truly flat
    - Ensure the board doesn't move while capturing

  PROBLEM: "ModuleNotFoundError"
  FIX:
    - Make sure you activated the venv:
      source venv/bin/activate
    - If packages are missing:
      pip install -r requirements.txt


========================================================================
  CHANGING CAMERA RESOLUTION
========================================================================

  If you want to use a different resolution:

  1. Run: python detect_cameras.py
     This shows all supported resolutions per camera.

  2. Edit configs/cameras.json
     Find your camera and change "selected_resolution":

     Before:
       "selected_resolution": {
         "width_total": 2560,
         "height": 720,
         ...
       }

     After (example: switching to lower res):
       "selected_resolution": {
         "width_total": 1280,
         "height": 480,
         "width_per_eye": 640,
         "height_per_eye": 480,
         "fps": 60,
         "format": "MJPG"
       }

  3. RE-CALIBRATE at the new resolution!
     Calibration is resolution-specific. You must recalibrate
     whenever you change resolution.

     $ python calibrate_camera.py cam_0


========================================================================
  USB BANDWIDTH NOTES (IMPORTANT FOR 4 CAMERAS)
========================================================================

  USB 2.0 cameras share bandwidth per USB controller (hub).
  A typical laptop has 1-2 USB controllers.

  If running 4 cameras:
    - Spread cameras across different USB ports
    - Use a POWERED USB 3.0 hub if needed
    - If FPS drops, lower resolution or reduce cameras per port
    - Check USB topology: lsusb -t

  For best results:
    - Put 2 cameras on one USB controller, 2 on another
    - Use USB 3.0 (blue) ports when available
    - Avoid USB extension cables longer than 2 meters


========================================================================
  FILES REFERENCE
========================================================================

  configs/cameras.json
    Auto-generated camera configuration. Edit to change resolution,
    camera names, or mounting type. Re-generated by detect_cameras.py.

  calibration/<cam_name>_stereo.npz
    Per-camera stereo calibration data. Resolution-specific.
    Generated by calibrate_camera.py.

  calibration/charuco_board.png
    Print this for calibration. 7x5 ChArUco board, 30mm squares.

  models/hand_landmarker.task
    Google MediaPipe hand detection model (8 MB). Downloaded by setup.sh.


========================================================================
  CONTACT
========================================================================

  If you encounter issues not covered above, contact us with:
    1. The output of: python launch.py -> option 5 (Health check)
    2. The output of: lsusb
    3. The output of: v4l2-ctl --list-devices
    4. Screenshot of any error messages

========================================================================
