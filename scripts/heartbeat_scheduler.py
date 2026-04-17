#!/usr/bin/env python3
"""
Heartbeat任务调度器
检查是否到了执行B站监控脚本的时间

配置说明：
- 在 SCRIPTS 字典中添加时间和对应的脚本路径
- 每天每个时间点只执行一次
- 自动记录执行历史，防止重复执行
"""

import os
import json
from datetime import datetime

STATE_FILE = "/workspace/projects/workspace/memory/heartbeat-scheduler.json"

# ============ 配置监控时间表 ============
# 格式: "HH:MM": "/path/to/script.py"
SCRIPTS = {
    "11:00": "/workspace/projects/workspace/scripts/luben_monitor.py",
    "18:00": "/workspace/projects/workspace/scripts/qinlong_monitor.py",
    "22:00": "/workspace/projects/workspace/scripts/miduo_monitor.py",
}
# =======================================


def load_state():
    """加载调度器状态"""
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, 'r') as f:
            return json.load(f)
    return {"last_run": {}}


def save_state(state):
    """保存调度器状态"""
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, 'w') as f:
        json.dump(state, f, indent=2)


def check_and_run():
    """检查并执行到期的任务"""
    now = datetime.now()
    current_time = now.strftime("%H:%M")
    today = now.strftime("%Y-%m-%d")
    
    state = load_state()
    executed = []
    
    for time_str, script_path in SCRIPTS.items():
        # 检查是否到达执行时间且今天未执行过
        if current_time >= time_str:
            last_run = state["last_run"].get(time_str)
            if last_run != today:
                if os.path.exists(script_path):
                    print(f"[调度器] 执行 {time_str} 任务: {script_path}")
                    os.system(f"python3 {script_path}")
                    state["last_run"][time_str] = today
                    executed.append(time_str)
                else:
                    print(f"[调度器] ⚠️ 脚本不存在: {script_path}")
    
    if executed:
        save_state(state)
        print(f"[调度器] 已执行: {executed}")
    else:
        print("[调度器] 暂无任务需要执行")
    
    # 始终执行补发检查
    send_pending_script = "/workspace/projects/workspace/scripts/send_pending_reports.py"
    if os.path.exists(send_pending_script):
        os.system(f"python3 {send_pending_script}")


if __name__ == "__main__":
    check_and_run()
