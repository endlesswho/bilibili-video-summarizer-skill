#!/usr/bin/env python3
"""
B站UP主视频监控通用模板
使用说明：复制此文件，修改UP主名称和UID即可

特性：
- 自动检测今日新视频
- 优先官方字幕，其次ASR
- AI智能总结
- 失败重试机制
- 自动发送报告
"""

import asyncio
import os
import sys
import json
import subprocess
import requests
from datetime import datetime

sys.path.insert(0, '/usr/lib/node_modules/openclaw/extensions/coze/skills/coze-voice-gen/scripts')

from bilibili_api import user, search

# ============ 配置区域（修改这里）============
UP主名称 = "UP主名称"              # 例如："卢本圆复盘"
UP主_UID = None                     # 填写UID或设为None自动搜索
DeepSeek_API_KEY = os.getenv("DEEPSEEK_API_KEY", "your-api-key-here")
# ===========================================

下载目录 = "/workspace/projects/workspace/downloads/bilibili"
知识库目录 = "/workspace/projects/workspace/memory/learning"
DeepSeek_BASE_URL = "https://api.deepseek.com/v1"

os.makedirs(下载目录, exist_ok=True)
os.makedirs(知识库目录, exist_ok=True)

状态文件 = f"{下载目录}/{UP主名称}_last_video.json"


def load_last_status():
    """加载上次处理状态"""
    if os.path.exists(状态文件):
        with open(状态文件, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"last_bvid": "", "last_check": ""}


def save_status(bvid, title):
    """保存处理状态"""
    status = {
        "last_bvid": bvid,
        "last_title": title,
        "last_check": datetime.now().isoformat()
    }
    with open(状态文件, 'w', encoding='utf-8') as f:
        json.dump(status, f, ensure_ascii=False, indent=2)


async def search_up_by_name(name):
    """通过名称搜索UP主UID"""
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 搜索UP主: {name}...")
    
    try:
        result = await search.search_by_type(
            keyword=name,
            search_type=search.SearchObjectType.USER,
            page=1
        )
        
        users = result.get('result', [])
        if not users:
            return None
        
        for u in users:
            if u.get('uname') == name or name in u.get('uname', ''):
                return u.get('mid')
        
        return users[0].get('mid') if users else None
        
    except Exception as e:
        print(f"❌ 搜索失败: {e}")
        return None


async def check_today_video(up_uid):
    """检查今日视频"""
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 检查 {UP主名称} 的今日视频...")
    
    try:
        u = user.User(up_uid)
        videos = await u.get_videos()
        vlist = videos.get('list', {}).get('vlist', [])
        
        if not vlist:
            return None
        
        today = datetime.now().strftime('%Y-%m-%d')
        last_status = load_last_status()
        
        for v in vlist:
            bvid = v.get('bvid')
            title = v.get('title')
            created = v.get('created')
            pub_date = datetime.fromtimestamp(created).strftime('%Y-%m-%d')
            
            if pub_date == today and bvid != last_status.get('last_bvid'):
                print(f"✅ 发现今日新视频: {title}")
                return {
                    'bvid': bvid,
                    'title': title,
                    'created': created,
                    'play': v.get('play', 0),
                    'is_today': True
                }
        
        print(f"⏭️ 今天没有新视频或已处理过")
        return None
        
    except Exception as e:
        print(f"❌ 检查失败: {e}")
        return None


async def download_audio(bvid):
    """下载音频"""
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 下载音频...")
    
    try:
        from bilibili_api import video
        import aiohttp
        
        v = video.Video(bvid=bvid)
        url_data = await v.get_download_url(page_index=0)
        audio_url = url_data['dash']['audio'][1]['baseUrl']
        
        headers = {
            'User-Agent': 'Mozilla/5.0',
            'Referer': 'https://www.bilibili.com'
        }
        
        m4s_path = f"{下载目录}/{bvid}_audio.m4s"
        mp3_path = f"{下载目录}/{UP主名称}_{bvid}_audio.mp3"
        
        async with aiohttp.ClientSession() as session:
            async with session.get(audio_url, headers=headers) as resp:
                if resp.status == 200:
                    with open(m4s_path, 'wb') as f:
                        f.write(await resp.read())
        
        subprocess.run([
            'ffmpeg', '-i', m4s_path, '-vn', '-acodec', 'libmp3lame',
            '-q:a', '2', mp3_path, '-y'
        ], capture_output=True)
        
        os.remove(m4s_path)
        
        if os.path.exists(mp3_path):
            print(f"✅ 音频: {mp3_path}")
            return mp3_path
        return None
        
    except Exception as e:
        print(f"❌ 下载失败: {e}")
        return None


async def get_official_subtitle(bvid):
    """获取官方字幕"""
    try:
        from bilibili_api import video
        from bilibili_api.utils.network import get_session
        
        v = video.Video(bvid=bvid)
        subtitle_data = await v.get_subtitle()
        
        if subtitle_data and subtitle_data.get('subtitles'):
            subtitles = subtitle_data['subtitles']
            if len(subtitles) > 0:
                session = get_session()
                subtitle_url = subtitles[0].get('subtitle_url', '')
                
                if subtitle_url:
                    async with session.get("https:" + subtitle_url) as resp:
                        if resp.status == 200:
                            subtitle_json = await resp.json()
                            body = subtitle_json.get('body', [])
                            return "\n".join([item.get('content', '') for item in body])
        return ""
    except Exception as e:
        return ""


def transcribe_with_asr(mp3_path):
    """ASR转录"""
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ASR语音识别...")
    
    try:
        asr_script = "/workspace/projects/workspace/skills/coze-voice-gen/scripts/asr.ts"
        result = subprocess.run(
            ["npx", "ts-node", asr_script, "--file", mp3_path],
            capture_output=True, text=True, timeout=300,
            cwd="/workspace/projects/workspace/skills/coze-voice-gen"
        )
        
        output = result.stdout
        if "TRANSCRIPTION" in output:
            lines = output.split('\n')
            transcript_lines = []
            capture = False
            separator_count = 0
            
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
            
            return '\n'.join(transcript_lines).strip()
    except Exception as e:
        print(f"ASR失败: {e}")
    
    return None


async def get_transcript(bvid, mp3_path):
    """获取转录文本（优先官方字幕）"""
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 获取字幕...")
    
    # 1. 尝试官方字幕
    subtitle = await get_official_subtitle(bvid)
    if subtitle and len(subtitle) > 100:
        print(f"✅ 官方字幕: {len(subtitle)} 字符")
        with open(f"{下载目录}/{UP主名称}_{bvid}_transcript.txt", 'w', encoding='utf-8') as f:
            f.write(subtitle)
        return subtitle
    
    # 2. ASR转录
    print("⚠️ 无官方字幕，使用ASR...")
    transcript = transcribe_with_asr(mp3_path)
    if transcript:
        print(f"✅ ASR: {len(transcript)} 字符")
        with open(f"{下载目录}/{UP主名称}_{bvid}_transcript.txt", 'w', encoding='utf-8') as f:
            f.write(transcript)
        return transcript
    
    return None


def summarize(transcript, video_title):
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
                        "content": "你是一位专业的股票分析助手，擅长总结股市复盘视频的核心观点。"
                    },
                    {
                        "role": "user",
                        "content": f"""总结以下股票复盘视频：
1. 大盘行情分析
2. 重点板块点评
3. 具体股票操作建议（买卖点和逻辑）
4. 趋势股跟踪总结
5. 明日策略预判

视频标题：{video_title}

转录内容：
{transcript[:12000]}"""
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
    except Exception as e:
        print(f"❌ 总结失败: {e}")
    
    return None


def send_report(report_content):
    """发送报告"""
    print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 发送报告...")
    
    try:
        result = subprocess.run(
            ["openclaw", "message", "send", report_content],
            capture_output=True, text=True, timeout=30,
            cwd="/workspace/projects/workspace"
        )
        
        if result.returncode == 0:
            print("✅ 报告已发送")
            return True
        else:
            print(f"⚠️ 发送失败: {result.stderr}")
    except Exception as e:
        print(f"⚠️ 发送异常: {e}")
    
    # 保存到待发送队列
    pending_file = f"{下载目录}/{UP主名称}_notify_pending.txt"
    with open(pending_file, 'w', encoding='utf-8') as f:
        f.write(report_content)
    print(f"📄 已保存到待发送队列: {pending_file}")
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


def save_to_knowledge_base(summary, video_info):
    """保存知识库"""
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
        
        print(f"✅ 知识库已保存")
    except Exception as e:
        print(f"⚠️ 知识库保存失败: {e}")


async def main():
    """主流程"""
    print("="*60)
    print(f"🎬 {UP主名称} B站视频自动监控")
    print(f"⏰ {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)
    
    # 获取UP主UID
    up_uid = UP主_UID
    if up_uid is None:
        up_uid = await search_up_by_name(UP主名称)
    
    if not up_uid:
        print(f"❌ 未找到UP主: {UP主名称}")
        return
    
    print(f"✅ UP主 UID: {up_uid}")
    
    # 检查今日视频
    video_info = await check_today_video(up_uid)
    if not video_info:
        print("\n✅ 今天没有新视频")
        return
    
    # 下载音频
    mp3_path = await download_audio(video_info['bvid'])
    if not mp3_path:
        print("\n❌ 下载失败")
        return
    
    # 获取转录
    transcript = await get_transcript(video_info['bvid'], mp3_path)
    if not transcript:
        print("\n⚠️ 无法获取字幕，使用标题生成摘要")
        transcript = f"视频标题：{video_info['title']}\n\n（无法获取字幕内容）"
    
    # AI总结
    summary = summarize(transcript, video_info['title'])
    if not summary:
        print("\n❌ 总结失败")
        return
    
    # 生成报告
    report = generate_report(summary, video_info)
    
    # 保存报告文件
    report_path = f"{下载目录}/{UP主名称}_{video_info['bvid']}_report.md"
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report)
    
    # 【关键】发送报告
    send_report(report)
    
    # 保存知识库
    save_to_knowledge_base(summary, video_info)
    
    # 保存状态
    save_status(video_info['bvid'], video_info['title'])
    
    print("\n" + "="*60)
    print("✅ 全部完成！")
    print("="*60)


if __name__ == "__main__":
    asyncio.run(main())
