#!/bin/bash

# 获取脚本所在目录的绝对路径
PROJECT_ROOT="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

# 定义颜色
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${BLUE}=========================================${NC}"
echo -e "${BLUE}      Starting Project Services          ${NC}"
echo -e "${BLUE}=========================================${NC}"

# 尝试找到可用的 python 命令
if command -v python3 &> /dev/null; then
    PYTHON_CMD=python3
elif command -v python &> /dev/null; then
    PYTHON_CMD=python
else
    echo -e "${RED}Error: Python not found.${NC}"
    exit 1
fi

# 检查端口占用
check_port() {
    local port=$1
    $PYTHON_CMD -c "import socket; s = socket.socket(socket.AF_INET, socket.SOCK_STREAM); result = s.connect_ex(('localhost', $port)); exit(0 if result == 0 else 1)"
    if [ $? -eq 0 ]; then
        echo -e "${YELLOW}Warning: Port $port is already in use.${NC}"
        return 1
    fi
    return 0
}

# 1. 启动后端 (Flask)
echo -e "\n${GREEN}[1/2] Starting Backend Service...${NC}"
check_port 5000

cd "$PROJECT_ROOT/backend"

# 尝试查找并激活虚拟环境 (兼容多种常见位置)
if [ -f "$PROJECT_ROOT/.venv/bin/activate" ]; then
    echo "Activating venv from .venv..."
    source "$PROJECT_ROOT/.venv/bin/activate"
elif [ -f "$PROJECT_ROOT/src/backend/venv/bin/activate" ]; then
    echo "Activating venv from src/backend/venv..."
    source "$PROJECT_ROOT/src/backend/venv/bin/activate"
elif [ -d "venv" ]; then
    echo "Activating venv from backend/venv..."
    source venv/bin/activate
else
    echo "No virtual environment found, using system $PYTHON_CMD."
fi

# 在后台启动 Flask，将日志重定向
# 使用 unbuffered python 输出
nohup $PYTHON_CMD -u app.py > "$PROJECT_ROOT/log/backend.log" 2>&1 &
BACKEND_PID=$!
echo "Backend started with PID $BACKEND_PID"
echo "Backend logs: $PROJECT_ROOT/log/backend.log"

# 2. 启动前端 (Vue/Vite)
echo -e "\n${GREEN}[2/2] Starting Frontend Service...${NC}"
check_port 20201

cd "$PROJECT_ROOT/frontend"
# 简单检查 node_modules
if [ ! -d "node_modules" ]; then
    echo -e "${YELLOW}First run detected. Installing dependencies...${NC}"
    npm install
fi

# 在后台启动 Vite
nohup npm run dev > "$PROJECT_ROOT/log/frontend.log" 2>&1 &
FRONTEND_PID=$!
echo "Frontend started with PID $FRONTEND_PID"
echo "Frontend logs: $PROJECT_ROOT/log/frontend.log"

# 3. 准备退出处理
cleanup() {
    echo -e "\n${BLUE}Stopping services...${NC}"
    if ps -p $BACKEND_PID > /dev/null; then
        echo "Killing Backend ($BACKEND_PID)..."
        kill $BACKEND_PID
    fi
    if ps -p $FRONTEND_PID > /dev/null; then
        echo "Killing Frontend ($FRONTEND_PID)..."
        kill $FRONTEND_PID
    fi
    echo -e "${GREEN}Services stopped. Goodbye!${NC}"
    exit
}

# 捕获 Ctrl+C (SIGINT) 和 kill (SIGTERM)
trap cleanup SIGINT SIGTERM

echo -e "\n${BLUE}=========================================${NC}"
echo -e "${GREEN}All systems go!${NC}"
echo -e "Backend API:   http://localhost:5000"
echo -e "Frontend UI:   http://localhost:20201"
echo -e "Frontend LAN:  http://192.168.2.230:20201"
echo -e "${BLUE}=========================================${NC}"
echo -e "Press ${RED}Ctrl+C${NC} to stop all services."

# 实时输出后端日志到当前终端
echo -e "\n${BLUE}--- Live Backend Logs (backend.log) ---${NC}"
echo -e "${YELLOW}(按 Ctrl+C 可同时停止服务并退出)${NC}"

# 确保日志文件存在，避免 tail 报错
if [ ! -f "$PROJECT_ROOT/log/backend.log" ]; then
    touch "$PROJECT_ROOT/log/backend.log"
fi

tail -f "$PROJECT_ROOT/log/backend.log"
