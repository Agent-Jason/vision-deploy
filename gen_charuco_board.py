#!/usr/bin/env python3
"""
Generate a ChArUco calibration board for stereo camera calibration.

Prints as a PNG at 300 DPI — open in an image viewer and print at 100% scale
(no fit-to-page). Measure the actual printed square size with a ruler and pass
it to calibrate_camera.py with --square-mm.

Output: calibration/charuco_board.png
        calibration/charuco_board_params.txt
"""

import argparse
import os
import cv2
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CALIB_DIR  = os.path.join(SCRIPT_DIR, 'calibration')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cols',      type=int,   default=7)
    parser.add_argument('--rows',      type=int,   default=5)
    parser.add_argument('--square-mm', type=float, default=30.0)
    parser.add_argument('--marker-mm', type=float, default=22.0)
    parser.add_argument('--dpi',       type=int,   default=300)
    args = parser.parse_args()

    os.makedirs(CALIB_DIR, exist_ok=True)

    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    board = cv2.aruco.CharucoBoard(
        (args.cols, args.rows),
        args.square_mm / 1000.0,
        args.marker_mm / 1000.0,
        dictionary,
    )

    mm_per_inch = 25.4
    px_per_mm = args.dpi / mm_per_inch
    sq_px = int(round(args.square_mm * px_per_mm))
    img_w = args.cols * sq_px
    img_h = args.rows * sq_px

    img = board.generateImage((img_w, img_h), marginSize=0, borderBits=1)

    out_png = os.path.join(CALIB_DIR, 'charuco_board.png')
    cv2.imwrite(out_png, img)

    params_path = os.path.join(CALIB_DIR, 'charuco_board_params.txt')
    with open(params_path, 'w') as f:
        f.write(f"cols={args.cols}\n")
        f.write(f"rows={args.rows}\n")
        f.write(f"square_mm={args.square_mm}\n")
        f.write(f"marker_mm={args.marker_mm}\n")
        f.write(f"dict=DICT_4X4_50\n")

    print(f"  Board saved : {out_png}")
    print(f"  Board size  : {img_w} x {img_h} px @ {args.dpi} DPI")
    print(f"  Print size  : {img_w/px_per_mm:.0f} x {img_h/px_per_mm:.0f} mm")
    print()
    print("  PRINTING INSTRUCTIONS:")
    print("    1. Open charuco_board.png in an image viewer")
    print("    2. Print at EXACTLY 100% scale (disable 'fit to page')")
    print(f"    3. After printing, measure one white square with a ruler")
    print(f"       Expected: {args.square_mm:.1f} mm")
    print("    4. Mount the printed board flat on rigid surface (clipboard, cardboard)")

if __name__ == '__main__':
    main()
