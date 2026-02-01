import os
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

# DeepSeek API 配置
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-reasoner"  # 使用 reasoner 模型

# 验证 API Key
if not DEEPSEEK_API_KEY:
    print("⚠️  警告: DEEPSEEK_API_KEY 未设置，请在 .env 文件中配置")
