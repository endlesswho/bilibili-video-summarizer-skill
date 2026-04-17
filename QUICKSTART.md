# 快速开始指南

## 1. 安装

```bash
cd bilibili-video-summarizer-v2
bash install.sh
```

## 2. 配置API Key

```bash
export DEEPSEEK_API_KEY="sk-your-api-key-here"
```

## 3. 创建监控脚本

```bash
cd ~/openclaw-workspace/scripts
cp monitor_template.py my_monitor.py
vim my_monitor.py
```

修改以下配置：
```python
UP主名称 = "你想监控的UP主名称"
UP主_UID = None  # 或填写具体UID
```

## 4. 运行测试

```bash
python3 my_monitor.py
```

## 5. 设置定时任务

编辑crontab：
```bash
crontab -e
```

添加定时任务：
```bash
# 每天11:00执行
0 11 * * * cd ~/openclaw-workspace && python3 scripts/my_monitor.py >> logs/monitor.log 2>&1
```

## 6. 查看知识库

处理完成的视频总结保存在：
```
~/openclaw-workspace/memory/learning/YYYY-MM-DD.json
```
