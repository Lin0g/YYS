# -*- coding: utf-8 -*-
"""绘卷(15) 实测驱动：TANSUO_COUNT=1，验证 探索→突破→回图→再探索 循环。"""
import os, sys, time, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'yys'))

import action

ADB = r"D:/app/MuMuPlayer/nx_main/adb.exe"
DEVICE = "emulator-5560"
THREAD = 0
RUN_SECONDS = 900          # 实测总时长上限(秒)，需容纳券归零+多轮循环
LOG = os.path.join(ROOT, 'capture', 'huijuan_test.log')

# ---- 初始化 action ADB 环境 ----
action.init_thread_variable(1)
action.adb_path = ADB
action.devices_tab[THREAD] = DEVICE
action.adb_enable[THREAD] = True
# 当前 display 已是横屏 1136x640，与模板基准一致，不改动分辨率

import yys

def log(msg):
    ts = datetime.datetime.now().strftime('%H:%M:%S')
    line = '[%s] %s' % (ts, msg)
    print(line, flush=True)
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write(line + '\n')

if __name__ == '__main__':
    open(LOG, 'w', encoding='utf-8').close()
    w = yys.Worker(thread_id=THREAD, index=15, cishu_max=2, load_images=True)
    w.hj_loop_max = 3           # 循环3轮，复现收起章节bug
    # 绕开 Qt 信号：message_output 直接写日志
    w.message_output = log
    w.isRunning = True
    log('=== 绘卷实测启动：探索1次 → 突破 → 回图 → 循环，上限%d秒 ===' % RUN_SECONDS)

    start = time.time()
    import threading
    timer = threading.Thread(target=lambda: (
        time.sleep(RUN_SECONDS),
        setattr(w, 'isRunning', False),
        log('到达%d秒上限，停止脚本' % RUN_SECONDS),
    ), daemon=True)
    timer.start()

    try:
        w.huijuan()
    except Exception as e:
        log('EXCEPTION: %s: %s' % (type(e).__name__, e))
    finally:
        w.isRunning = False
        log('=== 绘卷实测结束，用时 %.1f 秒 ===' % (time.time() - start))
