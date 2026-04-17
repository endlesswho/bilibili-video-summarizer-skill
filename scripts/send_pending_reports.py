#!/usr/bin/env python3
"""
检查并发送待处理的B站视频报告
在 heartbeat 中调用，确保报告不会遗漏

使用方法:
  python3 send_pending_reports.py
"""

import os
import subprocess
from datetime import datetime

下载目录 = "/workspace/projects/workspace/downloads/bilibili"


def check_and_send_pending():
    """检查并发送待处理的报告"""
    
    if not os.path.exists(下载目录):
        print(f"❌ 下载目录不存在: {下载目录}")
        return 0
    
    pending_files = [
        f for f in os.listdir(下载目录) 
        if f.endswith('_notify_pending.txt')
    ]
    
    if not pending_files:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] 没有待处理的报告")
        return 0
    
    sent_count = 0
    
    for filename in pending_files:
        filepath = os.path.join(下载目录, filename)
        # 从文件名提取UP主名称
        up_name = filename.replace('_notify_pending.txt', '')
        
        print(f"[{datetime.now().strftime('%H:%M:%S')}] 发现待发送报告: {up_name}")
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                report_content = f.read()
            
            # 发送报告 - 使用 openclaw message 命令
            result = subprocess.run(
                ["openclaw", "message", "send", report_content],
                capture_output=True, text=True, timeout=30,
                cwd="/workspace/projects/workspace"
            )
            
            if result.returncode == 0:
                # 发送成功，删除待发送文件
                os.remove(filepath)
                print(f"✅ {up_name} 报告已发送并移除队列")
                sent_count += 1
            else:
                print(f"⚠️ {up_name} 发送失败: {result.stderr}")
                    
        except Exception as e:
            print(f"❌ {up_name} 发送异常: {e}")
    
    return sent_count


if __name__ == "__main__":
    print("="*60)
    print(f"📤 检查待发送报告")
    print(f"⏰ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)
    
    count = check_and_send_pending()
    
    print("\n" + "="*60)
    if count > 0:
        print(f"✅ 共发送 {count} 份待处理报告")
    else:
        print("⏭️ 没有需要处理的报告")
    print("="*60)
