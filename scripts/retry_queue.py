#!/usr/bin/env python3
"""
B站视频下载重试队列管理器
当视频下载或转录失败时，将任务加入队列，10分钟后重试
"""

import os
import json
import asyncio
from datetime import datetime, timedelta
from pathlib import Path

下载目录 = "/workspace/projects/workspace/downloads/bilibili"
重试队列文件 = f"{下载目录}/retry_queue.json"


def load_retry_queue():
    """加载重试队列"""
    if os.path.exists(重试队列文件):
        with open(重试队列文件, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"tasks": []}


def save_retry_queue(queue):
    """保存重试队列"""
    os.makedirs(下载目录, exist_ok=True)
    with open(重试队列文件, 'w', encoding='utf-8') as f:
        json.dump(queue, f, ensure_ascii=False, indent=2)


def add_retry_task(up主名称, bvid, title, created, action="download"):
    """
    添加重试任务
    action: download(下载失败) 或 transcribe(转录失败)
    """
    queue = load_retry_queue()
    
    # 检查是否已有相同任务
    for task in queue["tasks"]:
        if task["bvid"] == bvid and task["up主名称"] == up主名称:
            task["retry_count"] = task.get("retry_count", 0) + 1
            task["next_retry"] = (datetime.now() + timedelta(minutes=10)).isoformat()
            task["action"] = action
            save_retry_queue(queue)
            print(f"⚠️ 任务已存在，更新重试次数: {up主名称} - {bvid} (第{task['retry_count']}次重试)")
            return
    
    # 添加新任务
    task = {
        "up主名称": up主名称,
        "bvid": bvid,
        "title": title,
        "created": created,
        "action": action,
        "added_at": datetime.now().isoformat(),
        "next_retry": (datetime.now() + timedelta(minutes=10)).isoformat(),
        "retry_count": 0,
        "status": "pending"
    }
    queue["tasks"].append(task)
    save_retry_queue(queue)
    print(f"✅ 已添加重试任务: {up主名称} - {bvid} (10分钟后重试)")


def get_pending_retries():
    """获取所有待处理的重试任务"""
    queue = load_retry_queue()
    now = datetime.now()
    pending = []
    
    for task in queue["tasks"]:
        if task["status"] == "pending":
            next_retry = datetime.fromisoformat(task["next_retry"])
            if now >= next_retry:
                pending.append(task)
    
    return pending


def mark_task_completed(bvid, up主名称):
    """标记任务为已完成"""
    queue = load_retry_queue()
    for task in queue["tasks"]:
        if task["bvid"] == bvid and task["up主名称"] == up主名称:
            task["status"] = "completed"
            task["completed_at"] = datetime.now().isoformat()
            save_retry_queue(queue)
            return True
    return False


def mark_task_failed(bvid, up主名称, error_msg=""):
    """标记任务为失败（超过重试次数）"""
    queue = load_retry_queue()
    for task in queue["tasks"]:
        if task["bvid"] == bvid and task["up主名称"] == up主名称:
            task["status"] = "failed"
            task["failed_at"] = datetime.now().isoformat()
            task["error"] = error_msg
            save_retry_queue(queue)
            return True
    return False


def remove_task(bvid, up主名称):
    """从队列中移除任务"""
    queue = load_retry_queue()
    queue["tasks"] = [t for t in queue["tasks"] if not (t["bvid"] == bvid and t["up主名称"] == up主名称)]
    save_retry_queue(queue)


def get_task_status(bvid, up主名称):
    """获取任务状态"""
    queue = load_retry_queue()
    for task in queue["tasks"]:
        if task["bvid"] == bvid and task["up主名称"] == up主名称:
            return task
    return None


if __name__ == "__main__":
    # 测试
    print("重试队列管理器测试")
    queue = load_retry_queue()
    print(f"当前队列中有 {len(queue['tasks'])} 个任务")
    for task in queue["tasks"]:
        print(f"  - {task['up主名称']}: {task['bvid']} ({task['status']})")
