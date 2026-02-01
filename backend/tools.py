"""
工具定义与实现文件
维护所有可供模型调用的工具
"""

from typing import List, Dict, Any
from ddgs import DDGS

# 工具定义列表
TOOLS: List[Dict[str, Any]] = [
    {
        "name": "web_search",
        "description": "搜索互联网获取实时信息。当需要查找最新资讯、新闻、天气、技术文档、产品信息等实时或外部知识时使用此工具。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索关键词或查询语句，应该简洁明确，包含关键信息"
                },
                "max_results": {
                    "type": "integer",
                    "description": "返回的搜索结果数量，默认为 5，最大为 10",
                    "default": 5
                }
            },
            "required": ["query"]
        }
    }
]


def get_tools_description() -> str:
    """获取所有工具的文本描述，用于注入到提示词中"""
    descriptions = []
    for tool in TOOLS:
        param_desc = []
        props = tool["parameters"].get("properties", {})
        required = tool["parameters"].get("required", [])
        
        for param_name, param_info in props.items():
            is_required = "必填" if param_name in required else "可选"
            default = f"，默认值: {param_info.get('default')}" if "default" in param_info else ""
            param_desc.append(
                f"    - {param_name} ({param_info['type']}, {is_required}): {param_info['description']}{default}"
            )
        
        tool_desc = f"""工具名称: {tool['name']}
工具描述: {tool['description']}
参数:
{chr(10).join(param_desc)}"""
        descriptions.append(tool_desc)
    
    return "\n\n".join(descriptions)


def get_tool_by_name(name: str) -> Dict[str, Any] | None:
    """根据工具名称获取工具定义"""
    for tool in TOOLS:
        if tool["name"] == name:
            return tool
    return None


# ============== 工具执行器 ==============

class ToolExecutor:
    """工具执行器类，负责实际执行各种工具"""
    
    def __init__(self):
        # DDGS 不需要 API Key，直接可用
        self.ddgs = DDGS()
    
    def execute(self, tool_name: str, tool_params: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行指定工具
        
        Args:
            tool_name: 工具名称
            tool_params: 工具参数
            
        Returns:
            执行结果字典，包含 success, data, error 字段
        """
        if tool_name == "web_search":
            return self._execute_web_search(tool_params)
        else:
            return {
                "success": False,
                "data": None,
                "error": f"未知工具: {tool_name}"
            }
    
    def _execute_web_search(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """执行网络搜索（使用 DuckDuckGo）"""
        try:
            query = params.get("query", "")
            max_results = min(params.get("max_results", 5), 10)
            
            # 调用 DDGS 搜索
            results = self.ddgs.text(
                query=query,
                max_results=max_results,
                region="cn-zh",  # 中文区域
                safesearch="moderate"
            )
            
            # 格式化搜索结果
            formatted_results = []
            for item in results:
                formatted_results.append({
                    "title": item.get("title", ""),
                    "url": item.get("href", ""),
                    "content": item.get("body", "")
                })
            
            return {
                "success": True,
                "data": {
                    "query": query,
                    "results": formatted_results,
                    "results_count": len(formatted_results)
                },
                "error": None
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": None,
                "error": str(e)
            }


def format_search_results(result: Dict[str, Any]) -> str:
    """将搜索结果格式化为文本，供后续任务使用"""
    if not result.get("success"):
        return f"搜索失败: {result.get('error', '未知错误')}"
    
    data = result.get("data", {})
    output_parts = []
    
    output_parts.append(f"🔍 搜索 \"{data.get('query', '')}\" 的结果 ({data.get('results_count', 0)} 条):\n")
    
    for i, item in enumerate(data.get("results", []), 1):
        output_parts.append(f"{i}. 【{item['title']}】")
        output_parts.append(f"   链接: {item['url']}")
        content = item['content']
        if len(content) > 300:
            content = content[:300] + "..."
        output_parts.append(f"   摘要: {content}")
        output_parts.append("")
    
    return "\n".join(output_parts)


# 创建全局工具执行器实例
tool_executor = ToolExecutor()


# 用于测试
if __name__ == "__main__":
    print("=" * 50)
    print("可用工具列表:")
    print("=" * 50)
    print(get_tools_description())
    
    print("\n" + "=" * 50)
    print("测试搜索工具 (DuckDuckGo):")
    print("=" * 50)
    result = tool_executor.execute("web_search", {"query": "Python FastAPI 教程", "max_results": 3})
    print(format_search_results(result))
