# OpenManus

一个基于多智能体架构的 AI 助手，支持任务规划、执行、汇总和校验。

## 架构

```
用户消息
    ↓
📋 Planner  → 规划子任务
    ↓
⚡ Executor → 执行任务（调用搜索工具或直接处理）
    ↓
📝 Summarizer → 汇总结果，生成回答
    ↓
✅ Verify   → 校验优化，输出最终答案
```

## 技术栈

- **后端**: Python + FastAPI
- **前端**: HTML + CSS + JavaScript
- **LLM**: DeepSeek Reasoner
- **搜索**: DuckDuckGo（免费，无需 API Key）

## 快速开始

### 1. 安装依赖

```bash
cd backend
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 文件，填入你的 DeepSeek API Key
```

### 3. 启动后端

```bash
cd backend
uvicorn main:app --reload
```

### 4. 打开前端

直接用浏览器打开 `frontend/index.html`

## 项目结构

```
OpenManus/
├── backend/
│   ├── main.py          # FastAPI 主程序
│   ├── config.py        # 配置管理
│   ├── prompts.py       # 智能体提示词
│   ├── tools.py         # 工具定义与实现
│   ├── requirements.txt # Python 依赖
│   ├── .env.example     # 环境变量示例
│   └── .env             # 环境变量（不上传）
├── frontend/
│   ├── index.html       # 页面结构
│   ├── style.css        # 样式
│   └── script.js        # 交互逻辑
├── .gitignore
└── README.md
```

## API 接口

- `POST /chat` - 聊天接口（SSE 流式返回）
- `GET /tools` - 获取可用工具列表
- `GET /` - 健康检查

## License

MIT
