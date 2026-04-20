#!/usr/bin/env python3
"""
Auto-detect all USB cameras and query their supported resolutions.

Identifies stereo (dual-eye) cameras by looking for wide aspect ratio
formats (2:1 or wider). Generates configs/cameras.json for use by
calibrate_camera.py and live_tracker.py.

Usage:
    python detect_cameras.py
"""

import json
import os
import re
import subprocess
import sys

SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
CONFIGS_DIR  = os.path.join(SCRIPT_DIR, 'configs')
CAMERAS_JSON = os.path.join(CONFIGS_DIR, 'cameras.json')


def run_cmd(cmd):
    """Run shell command, return stdout or empty string on failure."""
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
        return r.stdout
    except Exception:
        return ''


def list_v4l2_devices():
    """Parse v4l2-ctl --list-devices into {name: [/dev/videoN, ...]}."""
    out = run_cmd('v4l2-ctl --list-devices')
    if not out.strip():
        return {}

    devices = {}
    current_name = None
    for line in out.splitlines():
        if line and not line.startswith('\t') and not line.startswith(' '):
            current_name = line.rstrip(':').strip()
        elif line.strip().startswith('/dev/video'):
            dev = line.strip()
            if current_name:
                devices.setdefault(current_name, []).append(dev)
    return devices


def get_usb_info(dev_path):
    """Get USB VID:PID for a video device via udevadm."""
    out = run_cmd(f'udevadm info --query=all --name={dev_path}')
    vid = pid = ''
    for line in out.splitlines():
        m = re.search(r'ID_VENDOR_ID=(\w+)', line)
        if m:
            vid = m.group(1)
        m = re.search(r'ID_MODEL_ID=(\w+)', line)
        if m:
            pid = m.group(1)
    return vid, pid


def get_supported_formats(dev_path):
    """Query supported formats/resolutions for a V4L2 device."""
    out = run_cmd(f'v4l2-ctl --list-formats-ext -d {dev_path}')
    formats = []
    current_fmt = None

    for line in out.splitlines():
        # Detect pixel format line like "[0]: 'MJPG'"
        m = re.search(r"\[\d+\]:\s+'(\w+)'", line)
        if m:
            current_fmt = m.group(1)
            continue

        # Detect resolution line like "Size: Discrete 2560x720"
        m = re.search(r'Size:\s+Discrete\s+(\d+)x(\d+)', line)
        if m and current_fmt:
            w, h = int(m.group(1)), int(m.group(2))
            formats.append({'format': current_fmt, 'width': w, 'height': h, 'fps': []})
            continue

        # Detect FPS line like "Interval: Discrete 0.033s (30.000 fps)"
        m = re.search(r'\((\d+(?:\.\d+)?)\s*fps\)', line)
        if m and formats:
            formats[-1]['fps'].append(float(m.group(1)))

    return formats


def is_stereo_resolution(w, h):
    """Check if a resolution looks like a side-by-side stereo frame."""
    if h == 0:
        return False
    ratio = w / h
    # Stereo side-by-side: aspect ratio >= 2.5 (e.g., 2560x720=3.56, 1280x480=2.67)
    # But also 2:1 ratio like 2560x960=2.67
    # Single-eye cameras typically 4:3 (1.33) or 16:9 (1.78)
    return ratio >= 2.4


def classify_camera(formats):
    """Determine if camera supports stereo and find best resolutions."""
    stereo_modes = []
    mono_modes = []

    for fmt in formats:
        w, h = fmt['width'], fmt['height']
        fps_list = sorted(fmt['fps'], reverse=True) if fmt['fps'] else [30]
        entry = {
            'format': fmt['format'],
            'width': w,
            'height': h,
            'fps': fps_list,
            'per_eye': [w // 2, h] if is_stereo_resolution(w, h) else None,
        }
        if is_stereo_resolution(w, h):
            stereo_modes.append(entry)
        else:
            mono_modes.append(entry)

    return stereo_modes, mono_modes


def pick_default_resolution(stereo_modes):
    """Pick a reasonable default from available stereo modes. Prefer MJPG, then highest per-eye."""
    if not stereo_modes:
        return None
    # Prefer MJPG
    mjpg = [m for m in stereo_modes if m['format'] == 'MJPG']
    candidates = mjpg if mjpg else stereo_modes
    # Sort by per-eye pixel count descending
    candidates.sort(key=lambda m: m['per_eye'][0] * m['per_eye'][1], reverse=True)
    return candidates[0]


def main():
    print("=" * 56)
    print("  Camera Detection")
    print("=" * 56)
    print()

    # Check v4l2-ctl is available
    if not run_cmd('which v4l2-ctl').strip():
        print("ERROR: v4l2-ctl not found. Run setup.sh first or:")
        print("  sudo apt-get install v4l-utils")
        sys.exit(1)

    devices = list_v4l2_devices()
    if not devices:
        print("ERROR: No video devices found.")
        print("  - Check USB camera connections")
        print("  - Run: ls /dev/video*")
        sys.exit(1)

    # Process each camera group
    cameras = []
    cam_idx = 0

    print(f"Found {len(devices)} camera group(s):\n")

    for name, dev_paths in devices.items():
        # Use the first /dev/videoN (capture device, not metadata)
        dev = dev_paths[0]
        vid, pid = get_usb_info(dev)
        dev_index = int(re.search(r'(\d+)$', dev).group(1))

        formats = get_supported_formats(dev)
        stereo_modes, mono_modes = classify_camera(formats)

        has_stereo = len(stereo_modes) > 0
        default = pick_default_resolution(stereo_modes) if has_stereo else None

        cam = {
            'name': f'cam_{cam_idx}',
            'label': name.split('(')[0].strip(),
            'device': dev,
            'device_index': dev_index,
            'usb_vid_pid': f'{vid}:{pid}' if vid else 'unknown',
            'has_stereo_modes': has_stereo,
            'stereo_modes': stereo_modes,
            'mono_modes': mono_modes,
            'selected_resolution': {
                'width_total': default['width'],
                'height': default['height'],
                'width_per_eye': default['per_eye'][0],
                'height_per_eye': default['per_eye'][1],
                'fps': int(default['fps'][0]),
                'format': default['format'],
            } if default else None,
            'mounting': 'unknown',
            'calibration_file': None,
        }

        cameras.append(cam)

        # Print summary
        status = "STEREO" if has_stereo else "MONO ONLY"
        print(f"  Camera {cam_idx}: {name}")
        print(f"    Device : {dev}  (index {dev_index})")
        print(f"    USB ID : {vid}:{pid}" if vid else "    USB ID : unknown")
        print(f"    Type   : {status}")

        if stereo_modes:
            print(f"    Stereo resolutions:")
            for m in stereo_modes:
                fps_str = '/'.join(f'{f:.0f}' for f in m['fps'])
                eye_w, eye_h = m['per_eye']
                marker = " <-- DEFAULT" if default and m['width'] == default['width'] and m['height'] == default['height'] and m['format'] == default['format'] else ""
                print(f"      {m['format']} {m['width']}x{m['height']} ({eye_w}x{eye_h}/eye) @ {fps_str} fps{marker}")

        if mono_modes:
            print(f"    Mono resolutions:")
            for m in mono_modes[:5]:  # show up to 5
                fps_str = '/'.join(f'{f:.0f}' for f in m['fps'])
                print(f"      {m['format']} {m['width']}x{m['height']} @ {fps_str} fps")
            if len(mono_modes) > 5:
                print(f"      ... and {len(mono_modes) - 5} more")

        print()
        cam_idx += 1

    # Filter to stereo-capable cameras
    stereo_cameras = [c for c in cameras if c['has_stereo_modes']]

    if not stereo_cameras:
        print("WARNING: No stereo (dual-eye) cameras detected.")
        print("  If your camera supports side-by-side stereo,")
        print("  you can manually edit configs/cameras.json.")
        print()

    # Save config
    os.makedirs(CONFIGS_DIR, exist_ok=True)
    config = {
        '_comment': 'Auto-generated by detect_cameras.py. Edit as needed.',
        '_instructions': [
            "Set 'mounting' to 'head' or 'table' for each camera.",
            "Change 'selected_resolution' if you want a different mode.",
            "After calibration, 'calibration_file' will be filled automatically.",
        ],
        'cameras': cameras,
    }

    with open(CAMERAS_JSON, 'w') as f:
        json.dump(config, f, indent=2)

    print(f"Config saved: {CAMERAS_JSON}")
    print()
    print("NEXT STEPS:")
    print(f"  1. Edit {CAMERAS_JSON} if you want to:")
    print("     - Change 'mounting' to 'head' or 'table'")
    print("     - Change 'selected_resolution' to a different mode")
    print("     - Rename cameras for easier identification")
    print("  2. Run: python calibrate_camera.py <camera_name>")
    print("     Example: python calibrate_camera.py cam_0")


if __name__ == '__main__':
    main()
