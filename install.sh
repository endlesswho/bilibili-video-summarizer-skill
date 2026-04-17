#!/bin/bash
# B站视频自动监控与AI总结 Skill 一键安装脚本

set -e

echo "=============================================="
echo "📺 B站视频自动监控与AI总结 Skill 安装"
echo "=============================================="
echo ""

# 检查Python版本
echo "[1/5] 检查Python环境..."
if ! command -v python3 &> /dev/null; then
    echo "❌ Python3 未安装，请先安装Python3"
    exit 1
fi

PYTHON_VERSION=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1-2)
echo "✅ Python版本: $PYTHON_VERSION"

# 安装系统依赖
echo ""
echo "[2/5] 安装系统依赖..."
if command -v apt-get &> /dev/null; then
    sudo apt-get update
    sudo apt-get install -y ffmpeg
elif command -v yum &> /dev/null; then
    sudo yum install -y ffmpeg
elif command -v brew &> /dev/null; then
    brew install ffmpeg
else
    echo "⚠️ 请手动安装 ffmpeg"
fi
echo "✅ ffmpeg 已安装"

# 安装Python依赖
echo ""
echo "[3/5] 安装Python依赖..."
pip3 install --user bilibili-api-python requests aiohttp
echo "✅ Python依赖已安装"

# 创建工作目录
echo ""
echo "[4/5] 创建工作目录..."
WORKSPACE_DIR="${WORKSPACE_DIR:-$HOME/openclaw-workspace}"
mkdir -p "$WORKSPACE_DIR/downloads/bilibili"
mkdir -p "$WORKSPACE_DIR/memory/learning"
mkdir -p "$WORKSPACE_DIR/scripts"
echo "✅ 工作目录已创建: $WORKSPACE_DIR"

# 复制脚本
echo ""
echo "[5/5] 复制监控脚本..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp "$SCRIPT_DIR/scripts/monitor_template.py" "$WORKSPACE_DIR/scripts/"
cp "$SCRIPT_DIR/scripts/retry_queue.py" "$WORKSPACE_DIR/scripts/"
cp "$SCRIPT_DIR/scripts/send_pending_reports.py" "$WORKSPACE_DIR/scripts/"
cp "$SCRIPT_DIR/scripts/heartbeat_scheduler.py" "$WORKSPACE_DIR/scripts/"
echo "✅ 脚本已复制到: $WORKSPACE_DIR/scripts/"

# 配置提示
echo ""
echo "=============================================="
echo "✅ 安装完成！"
echo "=============================================="
echo ""
echo "📋 下一步："
echo ""
echo "1. 设置DeepSeek API Key:"
echo "   export DEEPSEEK_API_KEY='your-api-key-here'"
echo ""
echo "2. 创建你的第一个监控脚本:"
echo "   cd $WORKSPACE_DIR/scripts"
echo "   cp monitor_template.py my_monitor.py"
echo "   vim my_monitor.py  # 修改UP主名称和UID"
echo ""
echo "3. 运行测试:"
echo "   python3 my_monitor.py"
echo ""
echo "4. 设置定时任务（可选）:"
echo "   crontab -e"
echo "   0 11 * * * python3 $WORKSPACE_DIR/scripts/my_monitor.py"
echo ""
echo "📖 详细文档: $SCRIPT_DIR/SKILL.md"
echo "=============================================="
