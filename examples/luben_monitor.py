#!/usr/bin/env python3
"""
卢本圆复盘B站视频自动监控脚本
每天11:00自动执行

特点：
- 重试机制：下载/转录失败自动重试（最多3次）
- 补发机制：报告发送失败时保存队列，下次自动补发
- 知识库：自动保存到 memory/learning/
"""

import asyncio
import os
import sys
import json
import subprocess
import requests
from datetime import datetime
from pathlib import Path

sys.path.insert(0, '/usr/lib/node_modules/openclaw/extensions/coze/skills/coze-voice-gen/scripts')

from bilibili_api import user

# 导入重试队列
sys.path.insert(0, '/workspace/projects/workspace/scripts')
from retry_queue import (
    add_retry_task, get_pending_retries, mark_task_completed,
    mark_task_failed, get_task_status, remove_task
)

# ============ 配置 ============
UP主_UID = 550494308              # 卢本圆复盘UID
UP主名称 = "卢本圆复盘"            # UP主名称
下载目录 = "/workspace/projects/workspace/downloads/bilibili"
知识库目录 = "/workspace/projects/workspace/memory/learning"
DeepSeek_API_KEY = os.getenv("DEEPSEEK_API_KEY", "your-api-key-here")
DeepSeek_BASE_URL = "https://api.deepseek.com/v1"
最大重试次数 = 3
# ==============================

os.makedirs(下载目录, exist_ok=True)
os.makedirs(知识库目录, exist_ok=True)

状态文件 = f"{下载目录}/luben_last_video.json"


def load_last_status():
    """加载上次监控状态"""
    if os.path.exists(状态文件):
        with open(状态文件, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"last_bvid": "", "last_check": ""}


def save_status(bvid, title):
    """保存监控状态"""
    status = {
        "last_bvid": bvid,
        "last_title": title,
        "last_check": datetime.now().isoformat()
    }
    with open(状态文件, 'w', encoding='utf-8') as f:
        json.dump(status, f, ensure_ascii=False, indent=2)


async def check_update():
    """检查是否有新视频"""
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 检查 {UP主名称} 的更新...")
    
    try:
        u = user.User(UP主_UID)
        videos = await u.get_videos()
        vlist = videos.get('list', {}).get('vlist', [])
        
        if not vlist:
            return None
        
        latest = vlist[0]
        latest_bvid = latest.get('bvid')
        latest_title = latest.get('title')
        latest_created = latest.get('created')
        
        today = datetime.now().strftime('%Y-%m-%d')
        pub_date = datetime.fromtimestamp(latest_created).strftime('%Y-%m-%d')
        
        print(f"最新视频: {latest_title}")
        print(f"发布时间: {pub_date} | BV: {latest_bvid}")
        
        last_status = load_last_status()
        
        # 检查是否是今天的新视频且未处理过
        if pub_date == today and latest_bvid != last_status.get('last_bvid'):
            print(f"✅ 发现今日新视频！")
            return {
                'bvid': latest_bvid,
                'title': latest_title,
                'created': latest_created,
                'play': latest.get('play', 0)
            }
        else:
            print(f"⏭️ 今天没有新视频或已处理过")
            return None
            
    except Exception as e:
        print(f"❌ 检查失败: {e}")
        return None


def download_audio(bvid):
    """下载视频音频"""
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 下载音频...")
    
    try:
        cmd = f"""
python3 -c "
import asyncio
from bilibili_api import video
import aiohttp
import os
import subprocess

async def download():
    v = video.Video(bvid='{bvid}')
    url_data = await v.get_download_url(page_index=0)
    audio_url = url_data['dash']['audio'][1]['baseUrl']
    
    headers = {{
        'User-Agent': 'Mozilla/5.0',
        'Referer': 'https://www.bilibili.com'
    }}
    
    async with aiohttp.ClientSession() as session:
        async with session.get(audio_url, headers=headers) as resp:
            if resp.status == 200:
                m4s_path = '{下载目录}/{bvid}_audio.m4s'
                with open(m4s_path, 'wb') as f:
                    f.write(await resp.read())
                
                # 转MP3
                subprocess.run([
                    'ffmpeg', '-i', m4s_path, '-vn', '-acodec', 'libmp3lame',
                    '-q:a', '2', '{下载目录}/luben_{bvid}_audio.mp3', '-y'
                ], capture_output=True)
                
                os.remove(m4s_path)
                print('下载完成')

asyncio.run(download())
"
"""
        subprocess.run(cmd, shell=True, capture_output=True, timeout=300)
        
        mp3_path = f"{下载目录}/luben_{bvid}_audio.mp3"
        if os.path.exists(mp3_path):
            print(f"✅ 音频: {mp3_path}")
            return mp3_path
        return None
        
    except Exception as e:
        print(f"❌ 下载失败: {e}")
        return None


async def get_bilibili_subtitle(bvid):
    """获取B站官方字幕"""
    try:
        from bilibili_api import video
        from bilibili_api.utils.network import get_session
        
        v = video.Video(bvid=bvid)
        subtitle_data = await v.get_subtitle()
        
        if subtitle_data and subtitle_data.get('subtitles'):
            subtitles = subtitle_data['subtitles']
            if len(subtitles) > 0:
                session = get_session()
                subtitle_url_str = subtitles[0].get('subtitle_url', '')
                
                if subtitle_url_str:
                    async with session.get("https:" + subtitle_url_str) as resp:
                        if resp.status == 200:
                            subtitle_json = await resp.json()
                            body = subtitle_json.get('body', [])
                            full_text = "\n".join([item.get('content', '') for item in body])
                            return full_text
        return ""
    except Exception as e:
        print(f"获取字幕失败: {e}")
        return ""


async def transcribe_audio(mp3_path, bvid):
    """语音识别 - 优先使用官方字幕"""
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 获取字幕...")
    
    # 首先尝试获取B站官方字幕
    try:
        subtitle = await get_bilibili_subtitle(bvid)
        if subtitle and len(subtitle) > 100:
            print(f"✅ 获取到官方字幕，共 {len(subtitle)} 字符")
            
            with open(f"{下载目录}/luben_{bvid}_transcript.txt", 'w', encoding='utf-8') as f:
                f.write(subtitle)
            
            return subtitle
    except Exception as e:
        print(f"官方字幕获取失败: {e}")
    
    # 如果没有官方字幕，尝试ASR
    print("⚠️ 没有官方字幕，尝试语音识别...")
    
    try:
        asr_script = "/workspace/projects/workspace/skills/coze-voice-gen/scripts/asr.ts"
        result = subprocess.run(
            ["npx", "ts-node", asr_script, "--file", mp3_path],
            capture_output=True, text=True, timeout=60,
            cwd="/workspace/projects/workspace/skills/coze-voice-gen"
        )
        
        output = result.stdout
        if "TRANSCRIPTION" in output:
            lines = output.split('\n')
            transcript_lines = []
            separator_count = 0
            capture = False
            for line in lines:
                if "===" in line:
                    separator_count += 1
                    if separator_count == 2:
                        capture = True
                    elif separator_count == 3:
                        break
                    continue
                if capture:
                    transcript_lines.append(line)
            
            transcript = '\n'.join(transcript_lines).strip()
            
            if transcript and len(transcript) > 50:
                with open(f"{下载目录}/luben_{bvid}_transcript.txt", 'w', encoding='utf-8') as f:
                    f.write(transcript)
                
                print(f"✅ ASR转录完成: {len(transcript)} 字符")
                return transcript
    except Exception as e:
        print(f"ASR失败: {e}")
    
    print("❌ 无法获取字幕")
    return None


def summarize(transcript, video_info):
    """AI总结"""
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] AI总结...")
    
    try:
        response = requests.post(
            f"{DeepSeek_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {DeepSeek_API_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "model": "deepseek-chat",
                "messages": [
                    {
                        "role": "system",
                        "content": "你是一位专业的股票分析助手，擅长总结股市复盘视频的核心观点。请用中文输出结构化的总结报告。"
                    },
                    {
                        "role": "user",
                        "content": f"""总结以下股票复盘视频的核心内容：
1. 大盘行情分析
2. 重点板块点评
3. 具体股票操作建议
4. 趋势股跟踪总结
5. 明日策略预判

视频标题：{video_info['title']}

转录内容：
{transcript[:8000]}"""
                    }
                ],
                "temperature": 0.7
            },
            timeout=120
        )
        
        if response.status_code == 200:
            summary = response.json()["choices"][0]["message"]["content"]
            print(f"✅ 总结完成: {len(summary)} 字符")
            return summary
        return None
        
    except Exception as e:
        print(f"❌ 总结失败: {e}")
        return None


def save_to_knowledge_base(summary, video_info):
    """保存到知识库"""
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 保存知识库...")
    
    try:
        today = datetime.now().strftime('%Y-%m-%d')
        kb_file = f"{知识库目录}/{today}.json"
        
        if os.path.exists(kb_file):
            with open(kb_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        else:
            data = {"date": today, "entries": []}
        
        entry = {
            "time": datetime.now().isoformat(),
            "type": "bilibili_video",
            "source": UP主名称,
            "title": video_info['title'],
            "bvid": video_info['bvid'],
            "summary": summary
        }
        data["entries"].append(entry)
        
        with open(kb_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        print(f"✅ 已保存: {kb_file}")
        return True
        
    except Exception as e:
        print(f"❌ 保存失败: {e}")
        return False


def generate_report(summary, video_info):
    """生成报告"""
    report = f"""## 📊 {UP主名称} B站视频学习报告

**视频**: {video_info['title']}  
**发布时间**: {datetime.fromtimestamp(video_info['created']).strftime('%Y-%m-%d %H:%M')}  
**播放量**: {video_info['play']:,}  
**处理时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

{summary}

---

📁 已保存到知识库"""
    return report


def send_report(report_content):
    """发送报告到用户 - 写入待发送队列，由主会话读取后发送"""
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 准备发送报告...")
    
    try:
        # 写入通知文件，由heartbeat检测并发送
        notify_file = f"{下载目录}/luben_notify_pending.txt"
        with open(notify_file, 'w', encoding='utf-8') as f:
            f.write(report_content)
        print(f"✅ 报告已保存到待发送队列: {notify_file}")
        print(f"📤 将在下次heartbeat时自动推送给用户")
        return True
            
    except Exception as e:
        print(f"⚠️ 保存报告失败: {e}")
        return False


def generate_failure_report(video_info, reason):
    """生成失败报告"""
    report = f"""## ⚠️ {UP主名称} B站视频处理失败

**视频**: {video_info['title']}  
**BV号**: {video_info['bvid']}  
**发布时间**: {datetime.fromtimestamp(video_info['created']).strftime('%Y-%m-%d %H:%M')}  
**处理时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

**失败原因**: {reason}

**处理状态**: 
- 该视频将被加入重试队列
- 10分钟后会自动重试下载和转录
- 最多重试{最大重试次数}次

---

⏰ 请稍后查看重试结果，或手动查看视频: https://www.bilibili.com/video/{video_info['bvid']}
"""
    return report


async def process_video(video_info, is_retry=False):
    """处理视频的完整流程"""
    bvid = video_info['bvid']
    
    # 检查当前任务的重试状态
    task_status = get_task_status(bvid, UP主名称)
    if task_status:
        retry_count = task_status.get("retry_count", 0)
        if retry_count >= 最大重试次数:
            print(f"❌ 已超过最大重试次数({最大重试次数})，放弃处理")
            mark_task_failed(bvid, UP主名称, "超过最大重试次数")
            # 发送失败报告
            report = generate_failure_report(video_info, f"下载/转录失败，已重试{最大重试次数}次仍未成功")
            send_report(report)
            return False
    
    # 1. 下载音频
    mp3_path = download_audio(bvid)
    if not mp3_path:
        print(f"\n❌ 下载失败，加入重试队列")
        add_retry_task(UP主名称, bvid, video_info['title'], video_info['created'], "download")
        if is_retry:
            report = generate_failure_report(video_info, "音频下载失败")
            send_report(report)
        return False
    
    # 2. 语音识别（获取字幕）
    transcript = await transcribe_audio(mp3_path, bvid)
    if not transcript:
        print(f"\n❌ 转录失败，加入重试队列")
        add_retry_task(UP主名称, bvid, video_info['title'], video_info['created'], "transcribe")
        if is_retry:
            report = generate_failure_report(video_info, "语音识别/字幕获取失败")
            send_report(report)
        return False
    
    # 3. AI总结
    summary = summarize(transcript, video_info)
    if not summary:
        print(f"\n❌ 总结失败")
        if is_retry:
            report = generate_failure_report(video_info, "AI总结失败")
            send_report(report)
        return False
    
    # 4. 保存知识库
    save_to_knowledge_base(summary, video_info)
    
    # 5. 保存状态
    save_status(bvid, video_info['title'])
    
    # 6. 标记任务完成（如果是重试任务）
    if task_status:
        mark_task_completed(bvid, UP主名称)
    
    # 7. 生成并发送报告
    report = generate_report(summary, video_info)
    
    # 保存报告文件
    report_path = f"{下载目录}/luben_{bvid}_report.md"
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)
    
    # 发送报告给用户
    send_report(report)
    
    print("\n" + "="*60)
    print("✅ 全部完成！")
    print(f"📄 报告: {report_path}")
    print("="*60)
    return True


async def process_retries():
    """处理重试队列中的任务"""
    print("\n" + "="*60)
    print("🔄 检查重试队列...")
    print("="*60)
    
    pending_tasks = get_pending_retries()
    if not pending_tasks:
        print("没有待处理的重试任务")
        return
    
    print(f"发现 {len(pending_tasks)} 个待重试任务")
    
    for task in pending_tasks:
        if task["up主名称"] != UP主名称:
            continue
        
        print(f"\n重试任务: {task['title']} (BV: {task['bvid']})")
        print(f"重试次数: {task.get('retry_count', 0)}")
        
        video_info = {
            'bvid': task['bvid'],
            'title': task['title'],
            'created': task['created'],
            'play': 0
        }
        
        await process_video(video_info, is_retry=True)


async def main():
    """主流程"""
    print("="*60)
    print(f"🎬 {UP主名称} B站视频自动监控")
    print(f"⏰ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)
    
    # 先处理重试队列
    await process_retries()
    
    # 检查新视频
    video_info = await check_update()
    if not video_info:
        print("\n✅ 今天没有新视频")
        return
    
    # 处理新视频
    await process_video(video_info, is_retry=False)


if __name__ == "__main__":
    asyncio.run(main())
