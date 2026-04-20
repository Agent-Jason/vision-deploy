#!/usr/bin/env python3
"""
Vision System — Menu-driven launcher.

Provides a simple interface for all system operations:
detect cameras, calibrate, run live tracking, and health check.

Usage:
    python launch.py
"""

import json
import os
import subprocess
import sys

SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
CONFIGS_DIR  = os.path.join(SCRIPT_DIR, 'configs')
CAMERAS_JSON = os.path.join(CONFIGS_DIR, 'cameras.json')
CALIB_DIR    = os.path.join(SCRIPT_DIR, 'calibration')
MODEL_PATH   = os.path.join(SCRIPT_DIR, 'models', 'hand_landmarker.task')


def load_cameras():
    if not os.path.exists(CAMERAS_JSON):
        return []
    with open(CAMERAS_JSON) as f:
        config = json.load(f)
    return config.get('cameras', [])


def print_header():
    print()
    print("=" * 56)
    print("  Vision System - Hand Tracking Setup")
    print("=" * 56)
    print()


def print_menu():
    cameras = load_cameras()
    n_cams = len(cameras)
    n_stereo = sum(1 for c in cameras if c.get('has_stereo_modes'))
    n_calib = sum(1 for c in cameras if c.get('calibration_file'))

    print(f"  Cameras: {n_cams} detected, {n_stereo} stereo, {n_calib} calibrated")
    print()
    print("  1. Detect cameras        (find connected cameras)")
    print("  2. Calibrate a camera    (stereo calibration)")
    print("  3. Live 3D tracker       (single camera)")
    print("  4. Run all cameras       (launch all trackers)")
    print("  5. Health check          (verify everything works)")
    print("  6. Quit")
    print()


def choose_camera(cameras, prompt="Select camera"):
    """Let user pick from available cameras. Returns camera dict or None."""
    if not cameras:
        print("  No cameras in config. Run 'Detect cameras' first.")
        return None

    print()
    for i, cam in enumerate(cameras):
        calib = "CALIBRATED" if cam.get('calibration_file') else "not calibrated"
        stereo = "stereo" if cam.get('has_stereo_modes') else "mono"
        res = cam.get('selected_resolution', {})
        res_str = f"{res.get('width_total', '?')}x{res.get('height', '?')}" if res else "?"
        mounting = cam.get('mounting', '?')
        print(f"    {i+1}. {cam['name']} - {cam.get('label', '?')}")
        print(f"       {stereo} | {res_str} | {mounting} mount | {calib}")
    print(f"    0. Cancel")
    print()

    while True:
        try:
            choice = input(f"  {prompt} [1-{len(cameras)}, 0=cancel]: ").strip()
            if choice == '0' or choice == '':
                return None
            idx = int(choice) - 1
            if 0 <= idx < len(cameras):
                return cameras[idx]
        except (ValueError, EOFError):
            pass
        print("  Invalid choice. Try again.")


def run_detect():
    print("\n  Running camera detection...\n")
    subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, 'detect_cameras.py')])


def run_calibrate():
    cameras = load_cameras()
    cam = choose_camera(cameras, "Select camera to calibrate")
    if cam is None:
        return
    print(f"\n  Calibrating {cam['name']}...\n")
    subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, 'calibrate_camera.py'),
                    cam['name']])


def run_single_tracker():
    cameras = load_cameras()
    cam = choose_camera(cameras, "Select camera for live tracking")
    if cam is None:
        return
    print(f"\n  Starting tracker for {cam['name']}...\n")
    subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, 'live_tracker.py'),
                    cam['name']])


def run_all_trackers():
    cameras = load_cameras()
    calibrated = [c for c in cameras if c.get('calibration_file')]

    if not calibrated:
        print("\n  No calibrated cameras found.")
        print("  Calibrate at least one camera first (option 2).")
        return

    print(f"\n  Launching trackers for {len(calibrated)} calibrated camera(s)...")
    print("  Each camera opens in its own window.")
    print("  Press Q in any window to close it.\n")

    procs = []
    for cam in calibrated:
        print(f"    Starting {cam['name']}...")
        p = subprocess.Popen([
            sys.executable, os.path.join(SCRIPT_DIR, 'live_tracker.py'),
            cam['name']
        ])
        procs.append((cam['name'], p))

    print(f"\n  All {len(procs)} tracker(s) running.")
    print("  Press Ctrl+C here to stop all.\n")

    try:
        for name, p in procs:
            p.wait()
            print(f"    {name} stopped.")
    except KeyboardInterrupt:
        print("\n  Stopping all trackers...")
        for name, p in procs:
            p.terminate()
        for name, p in procs:
            p.wait()
        print("  All stopped.")


def run_health_check():
    print()
    print("=" * 56)
    print("  Health Check")
    print("=" * 56)
    print()

    ok_count = 0
    total = 0

    # 1. Python version
    total += 1
    v = sys.version_info
    if v.major == 3 and v.minor >= 10:
        print(f"  [OK] Python {v.major}.{v.minor}.{v.micro}")
        ok_count += 1
    else:
        print(f"  [!!] Python {v.major}.{v.minor}.{v.micro} (need 3.10+)")

    # 2. OpenCV
    total += 1
    try:
        import cv2
        print(f"  [OK] OpenCV {cv2.__version__}")
        ok_count += 1
    except ImportError:
        print("  [!!] OpenCV not installed (pip install opencv-python)")

    # 3. MediaPipe
    total += 1
    try:
        import mediapipe
        print(f"  [OK] MediaPipe {mediapipe.__version__}")
        ok_count += 1
    except ImportError:
        print("  [!!] MediaPipe not installed (pip install mediapipe)")

    # 4. NumPy
    total += 1
    try:
        import numpy
        print(f"  [OK] NumPy {numpy.__version__}")
        ok_count += 1
    except ImportError:
        print("  [!!] NumPy not installed")

    # 5. v4l2-ctl
    total += 1
    r = subprocess.run(['which', 'v4l2-ctl'], capture_output=True)
    if r.returncode == 0:
        print(f"  [OK] v4l2-ctl found")
        ok_count += 1
    else:
        print("  [!!] v4l2-ctl not found (sudo apt install v4l-utils)")

    # 6. Model file
    total += 1
    if os.path.exists(MODEL_PATH):
        size_mb = os.path.getsize(MODEL_PATH) / 1024 / 1024
        print(f"  [OK] Hand model ({size_mb:.1f} MB)")
        ok_count += 1
    else:
        print(f"  [!!] Hand model missing: {MODEL_PATH}")
        print("       Run setup.sh to download it.")

    # 7. Charuco board
    total += 1
    board_path = os.path.join(CALIB_DIR, 'charuco_board.png')
    if os.path.exists(board_path):
        print(f"  [OK] Calibration board: {board_path}")
        ok_count += 1
    else:
        print(f"  [!!] Calibration board not generated")
        print(f"       Run: python gen_charuco_board.py")

    # 8. Camera config
    total += 1
    cameras = load_cameras()
    if cameras:
        print(f"  [OK] Camera config: {len(cameras)} camera(s)")
        ok_count += 1
    else:
        print(f"  [--] No camera config yet (run option 1 to detect)")
        ok_count += 1  # not a failure, just not done yet

    # 9. Check video devices
    total += 1
    r = subprocess.run(['ls', '/dev/video0'], capture_output=True)
    devs = subprocess.run('ls /dev/video* 2>/dev/null', shell=True,
                          capture_output=True, text=True)
    if devs.stdout.strip():
        dev_list = devs.stdout.strip().split('\n')
        print(f"  [OK] Video devices: {', '.join(dev_list)}")
        ok_count += 1
    else:
        print("  [!!] No /dev/video* devices found")
        print("       Check USB camera connections.")

    # 10. Permissions
    total += 1
    r = subprocess.run('groups', shell=True, capture_output=True, text=True)
    groups = r.stdout.strip()
    if 'video' in groups:
        print(f"  [OK] User in 'video' group")
        ok_count += 1
    else:
        print(f"  [!!] User NOT in 'video' group")
        print(f"       Run: sudo usermod -aG video $USER")
        print(f"       Then LOG OUT and LOG BACK IN.")

    # 11. Per-camera calibration status
    if cameras:
        print()
        print("  Camera status:")
        for cam in cameras:
            calib = cam.get('calibration_file')
            if calib and os.path.exists(os.path.join(SCRIPT_DIR, calib)):
                print(f"    {cam['name']}: CALIBRATED ({calib})")
            elif calib:
                print(f"    {cam['name']}: calib file MISSING ({calib})")
            else:
                print(f"    {cam['name']}: NOT CALIBRATED")

    print()
    print(f"  Result: {ok_count}/{total} checks passed")
    if ok_count == total:
        print("  System is ready!")
    else:
        print("  Fix the [!!] items above before proceeding.")
    print()


def main():
    print_header()

    while True:
        print_menu()
        try:
            choice = input("  Select [1-6]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  Bye.")
            break

        if choice == '1':
            run_detect()
        elif choice == '2':
            run_calibrate()
        elif choice == '3':
            run_single_tracker()
        elif choice == '4':
            run_all_trackers()
        elif choice == '5':
            run_health_check()
        elif choice == '6':
            print("  Bye.")
            break
        else:
            print("  Invalid choice.")


if __name__ == '__main__':
    main()
