#!/usr/bin/env python3
"""
Live 3D hand tracking with stereo triangulation.

Runs MediaPipe on both eyes of a stereo camera, triangulates matched
hands into 3D coordinates, and displays a live skeleton overlay with
quality metrics.

Usage:
    # From cameras.json
    python live_tracker.py cam_0

    # Direct device (needs calibration file)
    python live_tracker.py --device 2 --width 2560 --height 720 \
        --calib calibration/cam_0_stereo.npz
"""

import argparse
import json
import os
import sys
import time

import cv2
import mediapipe as mp
import numpy as np

SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
CONFIGS_DIR  = os.path.join(SCRIPT_DIR, 'configs')
CAMERAS_JSON = os.path.join(CONFIGS_DIR, 'cameras.json')
MODEL_PATH   = os.path.join(SCRIPT_DIR, 'models', 'hand_landmarker.task')

# ── MediaPipe setup ──────────────────────────────────────────────────────────
BaseOptions           = mp.tasks.BaseOptions
HandLandmarker        = mp.tasks.vision.HandLandmarker
HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
VisionRunningMode     = mp.tasks.vision.RunningMode

# ── Skeleton drawing ─────────────────────────────────────────────────────────
FINGER_CONNECTIONS = [
    (0,1),(1,2),(2,3),(3,4),
    (0,5),(5,6),(6,7),(7,8),
    (0,9),(9,10),(10,11),(11,12),
    (0,13),(13,14),(14,15),(15,16),
    (0,17),(17,18),(18,19),(19,20),
    (5,9),(9,13),(13,17),
]

CONN_COLORS = (
    [(0,128,255)]*4 +     # thumb  orange
    [(0,255,0)]*4   +     # index  green
    [(255,0,0)]*4   +     # middle blue
    [(255,0,255)]*4 +     # ring   magenta
    [(0,255,255)]*4 +     # pinky  yellow
    [(180,180,180)]*3     # palm   grey
)

LABEL_COLORS = {'Left': (0, 200, 255), 'Right': (255, 200, 0)}


def draw_skeleton(frame, kpts, label='', color_override=None):
    """Draw 21-keypoint hand skeleton on frame. kpts: (21,2) pixels."""
    for ci, (i, j) in enumerate(FINGER_CONNECTIONS):
        pt1 = tuple(kpts[i].astype(int))
        pt2 = tuple(kpts[j].astype(int))
        c = color_override or CONN_COLORS[ci]
        cv2.line(frame, pt1, pt2, c, 2, cv2.LINE_AA)
    for pt in kpts:
        cv2.circle(frame, tuple(pt.astype(int)), 4, (255,255,255), -1, cv2.LINE_AA)
        cv2.circle(frame, tuple(pt.astype(int)), 2, (40, 40, 40), -1, cv2.LINE_AA)
    if label:
        color = LABEL_COLORS.get(label, (200, 200, 200))
        org = (int(kpts[0, 0]) - 10, int(kpts[0, 1]) - 12)
        cv2.putText(frame, label, org, cv2.FONT_HERSHEY_SIMPLEX,
                    0.6, color, 2, cv2.LINE_AA)


# ── Stereo triangulation ─────────────────────────────────────────────────────
class StereoTriangulator:
    def __init__(self, calib_path):
        c = np.load(calib_path)
        self.P1       = c['P1']
        self.P2       = c['P2']
        self.map1_l   = c['map1_l'];  self.map2_l = c['map2_l']
        self.map1_r   = c['map1_r'];  self.map2_r = c['map2_r']
        self.img_size = tuple(c['img_size'])
        self.baseline_mm = float(c['baseline_mm'])
        self.rms = float(c.get('rms_stereo', 0.0))

    def rectify(self, left, right):
        rl = cv2.remap(left, self.map1_l, self.map2_l, cv2.INTER_LINEAR)
        rr = cv2.remap(right, self.map1_r, self.map2_r, cv2.INTER_LINEAR)
        return rl, rr

    def triangulate(self, pts_l, pts_r):
        """pts_l, pts_r: [21,2] float. Returns [21,3] in mm."""
        pts_l = np.asarray(pts_l, dtype=np.float64).T   # (2,21)
        pts_r = np.asarray(pts_r, dtype=np.float64).T
        pts4d = cv2.triangulatePoints(self.P1, self.P2, pts_l, pts_r)
        pts3d = (pts4d[:3] / pts4d[3]).T   # (21,3) metres
        return pts3d * 1000.0              # mm

    def reprojection_error(self, pts_l, pts_r, pts3d_mm):
        """Compute mean reprojection error in pixels."""
        pts3d_m = pts3d_mm / 1000.0
        pts3d_h = np.hstack([pts3d_m, np.ones((len(pts3d_m), 1))]).T  # (4,21)
        proj_l = self.P1 @ pts3d_h   # (3,21)
        proj_r = self.P2 @ pts3d_h
        proj_l = (proj_l[:2] / proj_l[2]).T  # (21,2)
        proj_r = (proj_r[:2] / proj_r[2]).T
        err_l = np.linalg.norm(pts_l - proj_l, axis=1).mean()
        err_r = np.linalg.norm(pts_r - proj_r, axis=1).mean()
        return (err_l + err_r) / 2


# ── Hand detector (per-eye) ─────────────────────────────────────────────────
class HandDetector:
    """MediaPipe HandLandmarker in VIDEO mode."""

    def __init__(self, model_path, max_hands=2):
        opts = HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model_path),
            running_mode=VisionRunningMode.VIDEO,
            num_hands=max_hands,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._det = HandLandmarker.create_from_options(opts)
        self._last_ts = 0

    def detect(self, bgr, ts_ms):
        """Returns {'Left': kp[21,2] or None, 'Right': kp[21,2] or None}."""
        h, w = bgr.shape[:2]
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        # Ensure monotonic timestamp
        ts_ms = max(self._last_ts + 1, int(ts_ms))
        self._last_ts = ts_ms
        result = self._det.detect_for_video(mp_img, ts_ms)
        out = {'Left': None, 'Right': None}
        for hi, hand_lms in enumerate(result.hand_landmarks):
            if hi >= len(result.handedness):
                continue
            side = result.handedness[hi][0].display_name
            if side not in out:
                continue
            kp = np.array([[lm.x * w, lm.y * h] for lm in hand_lms],
                          dtype=np.float32)
            out[side] = kp
        return out

    def close(self):
        self._det.close()


# ── Quality tracker ──────────────────────────────────────────────────────────
class QualityTracker:
    """Rolling window of detection and quality stats."""

    def __init__(self, window=60):
        self.window = window
        self.detections_l = []   # bool per frame
        self.detections_r = []
        self.reproj_errors = []  # float per frame where both detected
        self.depths = []         # wrist depth mm

    def update(self, det_l, det_r, reproj=None, depth=None):
        self.detections_l.append(det_l)
        self.detections_r.append(det_r)
        if reproj is not None:
            self.reproj_errors.append(reproj)
        if depth is not None:
            self.depths.append(depth)
        # Trim
        for lst in (self.detections_l, self.detections_r,
                    self.reproj_errors, self.depths):
            while len(lst) > self.window:
                lst.pop(0)

    @property
    def det_rate_l(self):
        return sum(self.detections_l) / max(1, len(self.detections_l))

    @property
    def det_rate_r(self):
        return sum(self.detections_r) / max(1, len(self.detections_r))

    @property
    def mean_reproj(self):
        return np.mean(self.reproj_errors) if self.reproj_errors else 0.0

    @property
    def mean_depth(self):
        return np.mean(self.depths) if self.depths else 0.0


# ── Config loading ───────────────────────────────────────────────────────────
def load_camera_config(name):
    if not os.path.exists(CAMERAS_JSON):
        return None
    with open(CAMERAS_JSON) as f:
        config = json.load(f)
    for cam in config.get('cameras', []):
        if cam['name'] == name:
            return cam
    return None


# ── Main ─────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description='Live 3D hand tracker')
    parser.add_argument('camera_name', nargs='?', default=None,
                        help='Camera name from cameras.json')
    parser.add_argument('--device', type=int, default=None,
                        help='V4L2 device index')
    parser.add_argument('--width', type=int, default=None,
                        help='Total frame width')
    parser.add_argument('--height', type=int, default=None,
                        help='Frame height')
    parser.add_argument('--fps', type=int, default=30)
    parser.add_argument('--calib', default=None,
                        help='Path to stereo calibration .npz')
    parser.add_argument('--model', default=MODEL_PATH)
    parser.add_argument('--no-rectify', action='store_true',
                        help='Skip stereo rectification')
    args = parser.parse_args()

    # Check model
    if not os.path.exists(args.model):
        print(f"ERROR: Model not found: {args.model}")
        print("  Run setup.sh first.")
        sys.exit(1)

    # Resolve camera config
    cam_config = None
    cam_name = args.camera_name

    if cam_name:
        cam_config = load_camera_config(cam_name)
        if cam_config is None:
            print(f"ERROR: Camera '{cam_name}' not found in {CAMERAS_JSON}")
            print("  Run: python detect_cameras.py")
            sys.exit(1)

    if cam_config and cam_config.get('selected_resolution'):
        dev_index = cam_config['device_index']
        res = cam_config['selected_resolution']
        cam_w = args.width or res['width_total']
        cam_h = args.height or res['height']
        fps = args.fps or res.get('fps', 30)
        calib_file = args.calib
        if not calib_file and cam_config.get('calibration_file'):
            calib_file = os.path.join(SCRIPT_DIR, cam_config['calibration_file'])
    elif args.device is not None:
        dev_index = args.device
        cam_w = args.width or 1280
        cam_h = args.height or 480
        fps = args.fps
        calib_file = args.calib
        cam_name = cam_name or f'dev_{dev_index}'
    else:
        print("Usage: python live_tracker.py cam_0")
        print("       python live_tracker.py --device 2 --width 2560 --height 720 --calib calibration/cam_0_stereo.npz")
        sys.exit(1)

    eye_w = cam_w // 2
    eye_h = cam_h

    # Load calibration (optional but needed for 3D)
    triangulator = None
    if calib_file and os.path.exists(calib_file):
        triangulator = StereoTriangulator(calib_file)
        # Check resolution match
        calib_w, calib_h = triangulator.img_size
        if calib_w != eye_w or calib_h != eye_h:
            print(f"WARNING: Calibration is for {calib_w}x{calib_h} but camera eye is {eye_w}x{eye_h}")
            print(f"  3D accuracy will be degraded. Re-calibrate at this resolution.")
            print()
    elif calib_file:
        print(f"WARNING: Calibration file not found: {calib_file}")
        print(f"  Running in 2D-only mode. Run calibrate_camera.py first for 3D.")
        print()
    else:
        print("NOTE: No calibration file. Running in 2D-only mode.")
        print(f"  To enable 3D: python calibrate_camera.py {cam_name}")
        print()

    # Open camera
    print("=" * 56)
    print(f"  Live 3D Tracker: {cam_name}")
    print("=" * 56)
    print(f"  Device    : /dev/video{dev_index}")
    print(f"  Resolution: {cam_w}x{cam_h} ({eye_w}x{eye_h}/eye)")
    print(f"  3D mode   : {'YES (calibrated)' if triangulator else 'NO (2D only)'}")
    if triangulator:
        print(f"  Baseline  : {triangulator.baseline_mm:.1f} mm")
        print(f"  Calib RMS : {triangulator.rms:.3f} px")
    print()
    print("  Keys: Q=quit  R=toggle rectification  S=screenshot")
    print()

    cap = cv2.VideoCapture(dev_index, cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam_w)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam_h)
    cap.set(cv2.CAP_PROP_FPS, fps)

    if not cap.isOpened():
        print(f"ERROR: Cannot open /dev/video{dev_index}")
        sys.exit(1)

    # Two separate MediaPipe detectors (one per eye, independent timestamps)
    det_l = HandDetector(args.model, max_hands=2)
    det_r = HandDetector(args.model, max_hands=2)

    quality = QualityTracker(window=90)  # 3 seconds at 30fps
    do_rectify = not args.no_rectify and triangulator is not None

    fps_t0 = time.time()
    fps_count = 0
    fps_display = 0.0
    frame_idx = 0

    try:
        while True:
            ret, raw = cap.read()
            if not ret or raw is None:
                continue

            h, w = raw.shape[:2]
            left  = raw[:, :w // 2]
            right = raw[:, w // 2:]

            # Optionally rectify
            if do_rectify:
                left, right = triangulator.rectify(left, right)

            now_ms = time.time() * 1000

            # Detect hands in both eyes (separate detector instances)
            hands_l = det_l.detect(left, now_ms)
            hands_r = det_r.detect(right, now_ms)

            # FPS
            fps_count += 1
            now = time.time()
            if now - fps_t0 >= 1.0:
                fps_display = fps_count / (now - fps_t0)
                fps_count = 0
                fps_t0 = now

            vis_l = left.copy()
            vis_r = right.copy()

            # Process each hand side
            info_lines = []
            any_det_l = False
            any_det_r = False

            for side in ('Left', 'Right'):
                kp_l = hands_l.get(side)
                kp_r = hands_r.get(side)

                if kp_l is not None:
                    draw_skeleton(vis_l, kp_l, label=f'{side}')
                    any_det_l = True
                if kp_r is not None:
                    draw_skeleton(vis_r, kp_r, label=f'{side}')
                    any_det_r = True

                # 3D triangulation if both eyes see this hand
                if kp_l is not None and kp_r is not None and triangulator:
                    pts3d = triangulator.triangulate(kp_l, kp_r)
                    reproj = triangulator.reprojection_error(kp_l, kp_r, pts3d)

                    wrist = pts3d[0]
                    depth = wrist[2]

                    # Compute hand span (wrist to middle fingertip)
                    span = np.linalg.norm(pts3d[12] - pts3d[0])

                    quality.update(True, True, reproj, depth)

                    side_short = 'L' if side == 'Left' else 'R'
                    info_lines.append(
                        f'{side_short}: wrist=({wrist[0]:.0f},{wrist[1]:.0f},{wrist[2]:.0f})mm  '
                        f'span={span:.0f}mm  reproj={reproj:.1f}px'
                    )
                else:
                    quality.update(kp_l is not None, kp_r is not None)

            # HUD on left eye
            y = 25
            hud_color = (200, 255, 200)
            mode_str = "3D" if triangulator else "2D"
            cv2.putText(vis_l,
                        f'{cam_name} | {mode_str} | {fps_display:.0f} FPS',
                        (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, hud_color, 2, cv2.LINE_AA)

            y += 22
            det_l_pct = quality.det_rate_l * 100
            det_r_pct = quality.det_rate_r * 100
            det_color = (0, 255, 0) if det_l_pct > 70 and det_r_pct > 70 else (0, 200, 255) if det_l_pct > 40 else (0, 0, 255)
            cv2.putText(vis_l,
                        f'Det: L={det_l_pct:.0f}% R={det_r_pct:.0f}%  '
                        f'Reproj={quality.mean_reproj:.1f}px  Depth={quality.mean_depth:.0f}mm',
                        (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.45, det_color, 1, cv2.LINE_AA)

            for line in info_lines:
                y += 20
                cv2.putText(vis_l, line, (10, y),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 200), 1, cv2.LINE_AA)

            # Quality assessment bar
            if triangulator:
                y += 25
                if quality.mean_reproj < 2.0 and det_l_pct > 60 and det_r_pct > 60:
                    grade = "GOOD"
                    grade_color = (0, 255, 0)
                elif quality.mean_reproj < 5.0 and det_l_pct > 30:
                    grade = "OK - adjust angle for better detection"
                    grade_color = (0, 200, 255)
                else:
                    grade = "POOR - reposition camera"
                    grade_color = (0, 0, 255)
                cv2.putText(vis_l, f'Quality: {grade}', (10, y),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, grade_color, 2, cv2.LINE_AA)

            # Combine and display
            combined = np.hstack([vis_l, vis_r])
            dw = min(1400, combined.shape[1])
            scale = dw / combined.shape[1]
            disp = cv2.resize(combined, (dw, int(combined.shape[0] * scale)))
            cv2.imshow(f'Live Tracker - {cam_name}', disp)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord('q'), ord('Q'), 27):
                break
            elif key == ord('r'):
                if triangulator:
                    do_rectify = not do_rectify
                    print(f"  Rectification: {'ON' if do_rectify else 'OFF'}")
            elif key == ord('s'):
                fname = f'screenshot_{cam_name}_{frame_idx:06d}.jpg'
                cv2.imwrite(fname, combined)
                print(f"  Screenshot saved: {fname}")

            frame_idx += 1

    finally:
        cap.release()
        det_l.close()
        det_r.close()
        cv2.destroyAllWindows()
        print(f"\nDone. {frame_idx} frames processed.")


if __name__ == '__main__':
    main()
