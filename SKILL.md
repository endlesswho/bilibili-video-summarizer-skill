---
name: bilibili-video-summarizer
description: |
  自动监控B站UP主视频更新，下载音频，转录字幕，AI总结核心观点并发送报告。
  支持：股票复盘视频自动总结、财经UP主监控、定时任务调度、失败重试机制。
version: 2.0.0
author: openclaw
homepage: https://github.com/openclaw/openclaw
tags: [bilibili, video, asr, ai-summary, stock, trading]
metadata:
  openclaw:
    emoji: 📺
    requires:
      bins: [npx, ffmpeg, python3, pip3]
      pip: [bilibili-api-python, requests, aiohttp]
      apt: [ffmpeg]
---

# B站视频自动监控与AI总结 Skill

全自动的B站视频处理管道，从视频监控到AI总结报告的一站式解决方案。

## 🎯 功能特性

| 功能 | 说明 |
|------|------|
| 📺 **UP主监控** | 自动检测指定UP主的新视频发布 |
| 🎵 **音频下载** | 下载视频音频并转码为MP3 |
| 📝 **智能转录** | 优先官方字幕，其次ASR语音识别 |
| 🤖 **AI总结** | 使用DeepSeek API生成结构化报告 |
| 📤 **自动推送** | 处理完成后自动发送报告给用户 |
| 🔄 **失败重试** | 下载/转录失败自动重试（最多3次） |
| 📚 **知识库** | 自动保存到日期索引的JSON知识库 |
| ⏰ **定时调度** | 支持多UP主分时段监控 |

## 📁 文件结构

```
bilibili-video-summarizer/
├── SKILL.md                          # 本技能文档
├── scripts/
│   ├── monitor_template.py           # 监控脚本模板
│   ├── retry_queue.py                # 重试队列管理器
│   ├── send_pending_reports.py       # 补发报告脚本
│   └── heartbeat_scheduler.py        # 定时任务调度器
├── examples/
│   ├── luben_monitor.py              # 卢本圆复盘示例
│   ├── miduo_monitor.py              # 米来哆哆示例
│   └── qinlong_monitor.py            # 擒龙先生示例
└── install.sh                        # 一键安装脚本
```

## 🚀 快速开始

### 1. 安装依赖

```bash
# 安装系统依赖
sudo apt-get update
sudo apt-get install -y ffmpeg

# 安装Python依赖
pip3 install bilibili-api-python requests aiohttp
```

### 2. 配置DeepSeek API Key

```bash
# 编辑监控脚本，设置你的API Key
export DEEPSEEK_API_KEY="sk-your-api-key-here"
```

### 3. 创建你的第一个监控脚本

```bash
# 复制模板
cp scripts/monitor_template.py my_monitor.py

# 编辑配置
vim my_monitor.py
# 修改: UP主名称 = "你的UP主名称"
# 修改: UP主_UID = UP主的UID (或设为None自动搜索)
```

### 4. 运行监控

```bash
python3 my_monitor.py
```

## 📖 详细配置

### UP主UID获取方法

1. **方式一：直接填写UID**
   ```python
   UP主_UID = 550494308  # 卢本圆复盘
   ```

2. **方式二：自动搜索**（推荐）
   ```python
   UP主_UID = None  # 脚本会自动搜索
   ```

3. **方式三：手动查找**
   - 打开UP主主页: `https://space.bilibili.com/550494308`
   - 数字部分即为UID

### 常见财经UP主UID参考

| UP主名称 | UID | 更新时间 |
|---------|-----|---------|
| 卢本圆复盘 | 550494308 | 每日11:00 |
| 米来哆哆 | 3546669224298959 | 每日22:00 |
| 擒龙先生 | 3546929266952873 | 每日18:00 |
| 短线复利鸭 | 搜索获取 | 不定时 |

## 🔧 核心API使用

### 1. 检查UP主今日视频

```python
import asyncio
from bilibili_api import user
from datetime import datetime

async def check_today_video(up_uid):
    """检查UP主今天是否发布新视频"""
    u = user.User(up_uid)
    videos = await u.get_videos()
    vlist = videos.get('list', {}).get('vlist', [])
    
    today = datetime.now().strftime('%Y-%m-%d')
    
    for v in vlist:
        created = v.get('created')
        pub_date = datetime.fromtimestamp(created).strftime('%Y-%m-%d')
        
        if pub_date == today:
            return {
                'bvid': v.get('bvid'),
                'title': v.get('title'),
                'created': created,
                'play': v.get('play', 0)
            }
    return None

# 使用
# video = asyncio.run(check_today_video(550494308))
```

### 2. 下载视频音频

```python
import asyncio
from bilibili_api import video
import aiohttp
import subprocess
import os

async def download_audio(bvid, output_dir):
    """下载视频音频为MP3"""
    v = video.Video(bvid=bvid)
    url_data = await v.get_download_url(page_index=0)
    audio_url = url_data['dash']['audio'][1]['baseUrl']
    
    headers = {
        'User-Agent': 'Mozilla/5.0',
        'Referer': 'https://www.bilibili.com'
    }
    
    m4s_path = f"{output_dir}/{bvid}_audio.m4s"
    mp3_path = f"{output_dir}/{bvid}_audio.mp3"
    
    # 下载
    async with aiohttp.ClientSession() as session:
        async with session.get(audio_url, headers=headers) as resp:
            with open(m4s_path, 'wb') as f:
                f.write(await resp.read())
    
    # 转码
    subprocess.run([
        'ffmpeg', '-i', m4s_path, '-vn', '-acodec', 'libmp3lame',
        '-q:a', '2', mp3_path, '-y'
    ], capture_output=True)
    
    os.remove(m4s_path)
    return mp3_path
```

### 3. 获取官方字幕

```python
import asyncio
from bilibili_api import video
from bilibili_api.utils.network import get_session

async def get_official_subtitle(bvid):
    """获取B站官方字幕（如果视频有）"""
    v = video.Video(bvid=bvid)
    subtitle_data = await v.get_subtitle()
    
    if subtitle_data and subtitle_data.get('subtitles'):
        subtitles = subtitle_data['subtitles']
        if len(subtitles) > 0:
            session = get_session()
            subtitle_url = subtitles[0].get('subtitle_url', '')
            
            async with session.get("https:" + subtitle_url) as resp:
                subtitle_json = await resp.json()
                body = subtitle_json.get('body', [])
                return "\n".join([item.get('content', '') for item in body])
    return ""
```

### 4. AI总结视频内容

```python
import requests

def summarize_video(transcript, title, api_key):
    """使用DeepSeek AI总结视频"""
    response = requests.post(
        "https://api.deepseek.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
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
                    "content": f"""总结以下股票复盘视频的核心内容：
1. 大盘行情分析
2. 重点板块点评
3. 具体股票操作建议（买卖点和逻辑）
4. 趋势股跟踪总结
5. 明日策略预判

视频标题：{title}

转录内容：
{transcript[:12000]}"""
                }
            ],
            "temperature": 0.7
        },
        timeout=120
    )
    
    if response.status_code == 200:
        return response.json()["choices"][0]["message"]["content"]
    return None
```

## ⏰ 定时任务设置

### 使用Heartbeat调度器（推荐）

`heartbeat_scheduler.py` 会自动检查时间并执行对应的监控脚本：

```python
# 配置监控时间表
SCRIPTS = {
    "11:00": "/path/to/luben_monitor.py",      # 卢本圆复盘
    "18:00": "/path/to/qinlong_monitor.py",    # 擒龙先生
    "22:00": "/path/to/miduo_monitor.py",      # 米来哆哆
}
```

### 使用Cron定时任务

```bash
# 编辑crontab
crontab -e

# 添加定时任务（每天11:00和22:00执行）
0 11 * * * cd /workspace/projects/workspace && python3 scripts/luben_monitor.py >> logs/luben.log 2>&1
0 18 * * * cd /workspace/projects/workspace && python3 scripts/qinlong_monitor.py >> logs/qinlong.log 2>&1
0 22 * * * cd /workspace/projects/workspace && python3 scripts/miduo_monitor.py >> logs/miduo.log 2>&1
```

## 🔄 失败重试机制

### 重试队列工作原理

```
下载失败 → 加入队列 → 10分钟后重试 → 最多3次
                                    ↓
                              成功 → 发送报告
                              失败 → 发送失败通知
```

### 手动管理重试队列

```python
from retry_queue import (
    add_retry_task,      # 添加重试任务
    get_pending_retries, # 获取待重试任务
    mark_task_completed, # 标记完成
    mark_task_failed,    # 标记失败
    remove_task          # 移除任务
)

# 添加任务到重试队列
add_retry_task("卢本圆复盘", "BV1xx411c7mD", "视频标题", 1234567890, "download")

# 查看待重试任务
pending = get_pending_retries()
for task in pending:
    print(f"{task['up主名称']}: {task['title']}")
```

## 📊 知识库结构

处理完成的视频总结自动保存到：`memory/learning/YYYY-MM-DD.json`

```json
{
  "date": "2026-04-14",
  "entries": [
    {
      "time": "2026-04-14T11:37:44",
      "type": "bilibili_video",
      "source": "卢本圆复盘",
      "title": "抱团封死。聊聊电子布、反内卷、趋势票",
      "bvid": "BV1YRQYBLEG2",
      "summary": "AI生成的总结内容..."
    }
  ]
}
```

## 🐛 故障排查

### 常见问题

| 问题 | 可能原因 | 解决方案 |
|------|---------|---------|
| 无法下载音频 | 视频被删除或受限 | 检查视频是否可正常播放 |
| ASR转录失败 | 音频文件过大(>100MB) | 使用ffmpeg压缩音频 |
| AI总结失败 | API Key无效或网络问题 | 检查DEEPSEEK_API_KEY |
| 发送报告失败 | 消息通道配置错误 | 检查openclaw配置 |
| 重复处理视频 | 状态文件丢失 | 检查last_video.json文件 |

### 调试模式

```python
# 在脚本开头添加调试输出
import logging
logging.basicConfig(level=logging.DEBUG)

# 手动测试单个步骤
python3 -c "
import asyncio
from monitor_template import check_today_video
result = asyncio.run(check_today_video(550494308))
print(result)
"
```

## 📝 报告格式示例

```markdown
## 📊 卢本圆复盘 B站视频学习报告

**视频**: 抱团封死。聊聊电子布、反内卷、趋势票  
**发布时间**: 2026-04-14 10:09  
**播放量**: 12,345  
**处理时间**: 2026-04-14 11:37:44

---

### 1. 大盘行情分析
...

### 2. 重点板块点评
...

### 3. 具体股票操作建议
...

### 4. 趋势股跟踪总结
...

---

📁 已保存到知识库
```

## 🔒 安全提示

1. **API Key保护**: 不要将DeepSeek API Key提交到Git仓库
2. **频率限制**: B站API有访问频率限制，避免过于频繁的请求
3. **版权注意**: 仅用于个人学习，不要用于商业用途

## 📚 相关资源

- [bilibili-api-python文档](https://github.com/Nemo2011/bilibili-api)
- [DeepSeek API文档](https://platform.deepseek.com/)
- [ffmpeg文档](https://ffmpeg.org/documentation.html)

## 🤝 贡献

欢迎提交PR改进此Skill！

## 📄 许可证

MIT License
