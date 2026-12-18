"""临时监测器：周期性抓取 emulator-5560 屏幕，画面变化时按时间戳保存帧。"""
import datetime
import os
import subprocess
import time

import cv2
import numpy as np

ADB = 'D:/app/MuMuPlayer/nx_main/adb.exe'
DEVICE = 'emulator-5560'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'liudao_monitor')
INTERVAL = 0.5
MAX_SECONDS = 900
DIFF_THRESHOLD = 2.0

os.makedirs(OUT, exist_ok=True)
log_path = os.path.join(OUT, 'timeline.txt')
log = open(log_path, 'w', encoding='utf-8')
prev = None
frame_no = 0
start = time.time()
log.write(f'start {datetime.datetime.now():%H:%M:%S} device={DEVICE}\n')
log.flush()

while time.time() - start < MAX_SECONDS:
    t0 = time.time()
    img = None
    try:
        result = subprocess.run(
            [ADB, '-s', DEVICE, 'shell', 'screencap', '-p'],
            capture_output=True, timeout=8,
        )
        data = result.stdout.replace(b'\r\n', b'\n')
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    except Exception as exc:
        log.write(f'{datetime.datetime.now():%H:%M:%S} capture_error={exc}\n')
        log.flush()
    if img is not None:
        small = cv2.resize(img, (284, 320), interpolation=cv2.INTER_AREA)
        diff = float(np.mean(cv2.absdiff(small, prev))) if prev is not None else 1e9
        if diff >= DIFF_THRESHOLD:
            frame_no += 1
            now = datetime.datetime.now()
            name = f'{now:%H%M%S}_{frame_no:03d}_d{diff:.1f}.png'
            cv2.imwrite(os.path.join(OUT, name), img)
            log.write(f'{now:%H:%M:%S.%f} {name} diff={diff:.2f}\n')
            log.flush()
            prev = small
    time.sleep(max(0, INTERVAL - (time.time() - t0)))

log.write(f'end {datetime.datetime.now():%H:%M:%S} frames={frame_no}\n')
log.close()
