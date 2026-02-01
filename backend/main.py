from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from datetime import datetime
from openai import OpenAI
import json
import asyncio

from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL
from prompts import get_planner_prompt, get_executor_prompt, get_summarizer_prompt, get_verify_prompt
from tools import TOOLS, tool_executor, format_search_results

app = FastAPI(title="OpenManus API")

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 初始化 DeepSeek 客户端
client = OpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url=DEEPSEEK_BASE_URL
)


class ChatMessage(BaseModel):
    message: str


def parse_json_from_content(content: str) -> dict | None:
    """从回复内容中提取 JSON"""
    try:
        json_start = content.find('{')
        json_end = content.rfind('}') + 1
        if json_start != -1 and json_end > json_start:
            json_str = content[json_start:json_end]
            return json.loads(json_str)
    except json.JSONDecodeError:
        pass
    return None


def call_planner(user_message: str) -> tuple[str, str | None, dict | None]:
    """调用 Planner 智能体"""
    response = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": get_planner_prompt()},
            {"role": "user", "content": user_message}
        ]
    )
    
    choice = response.choices[0].message
    content = choice.content or ""
    reasoning_content = getattr(choice, 'reasoning_content', None)
    plan_dict = parse_json_from_content(content)
    
    return content, reasoning_content, plan_dict


def call_executor(task: dict, context: str = "") -> tuple[str, dict | None]:
    """调用 Executor 智能体执行单个任务"""
    task_type = task.get('task_type')
    description = task.get('description')
    
    user_prompt = f"""请执行以下子任务：

任务类型: {task_type}
任务描述: {description}

{f"上下文信息:{chr(10)}{context}" if context else ""}
"""
    
    response = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": get_executor_prompt()},
            {"role": "user", "content": user_prompt}
        ]
    )
    
    choice = response.choices[0].message
    content = choice.content or ""
    result_dict = parse_json_from_content(content)
    
    return content, result_dict


def call_summarizer(user_message: str, task_results: dict) -> str:
    """
    调用 Summarizer 智能体汇总答案
    
    Args:
        user_message: 用户原始问题
        task_results: 所有任务的执行结果 {task_id: result}
    
    Returns:
        汇总后的回答
    """
    # 构建上下文
    context_parts = []
    for task_id, result in task_results.items():
        context_parts.append(f"=== Task {task_id} 执行结果 ===\n{result}")
    
    all_results = "\n\n".join(context_parts)
    
    user_prompt = f"""用户问题：{user_message}

以下是各个子任务的执行结果：

{all_results}

请根据以上信息，生成一个完整、准确、有条理的回答。"""

    # 打印 Summarizer 输入（用户要求查看）
    print("\n" + "=" * 60)
    print("📝 [Summarizer] 汇总答案 - 输入内容：")
    print("-" * 60)
    print(user_prompt)
    print("=" * 60)
    
    response = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": get_summarizer_prompt()},
            {"role": "user", "content": user_prompt}
        ]
    )
    
    choice = response.choices[0].message
    content = choice.content or ""
    
    return content


def call_verify(user_message: str, draft_answer: str, task_results: dict) -> str:
    """
    调用 Verify 智能体校验和优化答案
    
    Args:
        user_message: 用户原始问题
        draft_answer: Summarizer 生成的初稿回答
        task_results: 所有任务的执行结果（用于事实核查）
    
    Returns:
        优化后的最终回答
    """
    # 构建上下文
    context_parts = []
    for task_id, result in task_results.items():
        # 只取结果的前500字作为参考
        result_preview = result[:500] + "..." if len(result) > 500 else result
        context_parts.append(f"Task {task_id}: {result_preview}")
    
    reference_info = "\n".join(context_parts)
    
    user_prompt = f"""用户问题：{user_message}

参考信息（用于事实核查）：
{reference_info}

待校验的回答：
{draft_answer}

请检查并优化这个回答。"""

    response = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": get_verify_prompt()},
            {"role": "user", "content": user_prompt}
        ]
    )
    
    choice = response.choices[0].message
    content = choice.content or ""
    verify_result = parse_json_from_content(content)
    
    # 打印 Verify 输出（用户要求查看）
    print("\n" + "=" * 60)
    print("✅ [Verify] 校验结果：")
    print("-" * 60)
    if verify_result:
        print(f"   通过校验: {verify_result.get('is_valid', 'N/A')}")
        issues = verify_result.get('issues', [])
        if issues:
            print(f"   发现问题: {issues}")
        else:
            print("   发现问题: 无")
        optimized = verify_result.get('optimized_answer', '')
        preview = optimized[:300] + "..." if len(optimized) > 300 else optimized
        print(f"   优化后答案预览: {preview}")
    else:
        print(f"   原始输出: {content[:300]}...")
    print("=" * 60)
    
    # 返回优化后的答案
    if verify_result and verify_result.get('optimized_answer'):
        return verify_result.get('optimized_answer')
    else:
        # 如果解析失败，返回原始回答
        return draft_answer


def execute_task_with_tool(task: dict, executor_result: dict, context: str = "") -> str:
    """根据 Executor 的结果执行任务"""
    task_id = task.get('task_id')
    description = task.get('description')
    
    if not executor_result:
        return f"[Task {task_id}] 执行失败：无法解析执行计划"
    
    need_tool = executor_result.get('need_tool', False)
    
    if need_tool:
        tool_name = executor_result.get('tool_name')
        tool_params = executor_result.get('tool_params', {})
        
        # 执行工具
        tool_result = tool_executor.execute(tool_name, tool_params)
        
        # 打印工具执行结果
        print("=" * 60)
        print(f"🔧 [工具执行] Task {task_id}: {description}")
        print(f"   工具: {tool_name}")
        print(f"   参数: {json.dumps(tool_params, ensure_ascii=False)}")
        
        if tool_result.get('success'):
            data = tool_result.get('data', {})
            print(f"   ✅ 执行成功")
            print(f"   查询: {data.get('query', 'N/A')}")
            print(f"   结果数: {data.get('results_count', 0)}")
            for i, r in enumerate(data.get('results', [])[:2], 1):
                print(f"   [{i}] {r.get('title', '')[:50]}")
        else:
            print(f"   ❌ 执行失败: {tool_result.get('error')}")
        print("=" * 60)
        
        return format_search_results(tool_result)
    
    else:
        direct_result = executor_result.get('direct_result', '')
        
        print("=" * 60)
        print(f"💬 [直接执行] Task {task_id}: {description}")
        result_preview = direct_result[:300] + "..." if len(direct_result) > 300 else direct_result
        print(f"   结果: {result_preview}")
        print("=" * 60)
        
        return direct_result


async def process_chat_stream(user_message: str):
    """处理聊天请求并生成 SSE 流"""
    
    yield f"data: {json.dumps({'type': 'status', 'status': 'planning', 'message': '正在规划任务...'}, ensure_ascii=False)}\n\n"
    await asyncio.sleep(0.1)
    
    if not DEEPSEEK_API_KEY:
        yield f"data: {json.dumps({'type': 'error', 'message': 'DeepSeek API Key 未配置'}, ensure_ascii=False)}\n\n"
        return
    
    try:
        # 调用 Planner
        print("\n" + "=" * 60)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 👤 用户: {user_message}")
        print("=" * 60)
        
        _, reasoning, plan_dict = call_planner(user_message)
        
        if not plan_dict:
            yield f"data: {json.dumps({'type': 'error', 'message': '任务规划失败'}, ensure_ascii=False)}\n\n"
            return
        
        # 打印 Planner 输出
        print(f"📋 [Planner] 任务规划完成")
        print(f"   用户意图: {plan_dict.get('user_intent', 'N/A')}")
        tasks = plan_dict.get('tasks', [])
        for t in tasks:
            print(f"   - Task {t.get('task_id')}: [{t.get('task_type')}] {t.get('description')}")
        
        # 发送任务列表
        task_list = [
            {
                'task_id': t.get('task_id'),
                'task_type': t.get('task_type'),
                'description': t.get('description'),
                'status': 'pending'
            }
            for t in tasks
        ]
        
        yield f"data: {json.dumps({'type': 'plan', 'user_intent': plan_dict.get('user_intent'), 'tasks': task_list}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.1)
        
        yield f"data: {json.dumps({'type': 'status', 'status': 'executing', 'message': '正在执行任务...'}, ensure_ascii=False)}\n\n"
        
        # 执行每个任务
        context_results = {}
        
        for task in tasks:
            task_id = task.get('task_id')
            depends_on = task.get('depends_on', [])
            
            # 收集依赖任务的结果作为上下文
            context_parts = []
            for dep_id in depends_on:
                if dep_id in context_results:
                    context_parts.append(f"Task {dep_id} 结果:\n{context_results[dep_id]}")
            context = "\n\n".join(context_parts)
            
            yield f"data: {json.dumps({'type': 'task_start', 'task_id': task_id}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.1)
            
            # 调用 Executor 分析如何执行
            _, exec_result = call_executor(task, context)
            
            # 根据 Executor 结果执行任务
            task_output = execute_task_with_tool(task, exec_result, context)
            
            context_results[task_id] = task_output
            
            # 发送任务完成
            result_summary = task_output[:200] + "..." if len(task_output) > 200 else task_output
            yield f"data: {json.dumps({'type': 'task_complete', 'task_id': task_id, 'result': result_summary}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.1)
        
        # ========== 阶段：汇总答案 ==========
        yield f"data: {json.dumps({'type': 'status', 'status': 'summarizing', 'message': '正在汇总答案...'}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.1)
        
        # 调用 Summarizer 汇总答案
        draft_answer = call_summarizer(user_message, context_results)
        
        # ========== 阶段：校验优化 ==========
        yield f"data: {json.dumps({'type': 'status', 'status': 'verifying', 'message': '正在校验优化...'}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.1)
        
        # 调用 Verify 校验和优化答案
        final_answer = call_verify(user_message, draft_answer, context_results)
        
        # 发送最终结果
        yield f"data: {json.dumps({'type': 'complete', 'reply': final_answer, 'timestamp': datetime.now().strftime('%H:%M')}, ensure_ascii=False)}\n\n"
        
        print(f"\n✅ 全部流程完成")
        print("=" * 60 + "\n")
        
    except Exception as e:
        print(f"❌ 处理失败: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"


@app.post("/chat/stream")
@app.post("/chat")
async def chat_stream(chat_message: ChatMessage):
    """SSE 流式聊天接口"""
    return StreamingResponse(
        process_chat_stream(chat_message.message),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )


@app.get("/")
async def root():
    """健康检查接口"""
    return {
        "status": "ok", 
        "message": "OpenManus API is running",
        "model": DEEPSEEK_MODEL,
        "api_configured": bool(DEEPSEEK_API_KEY),
        "tools_count": len(TOOLS),
        "search_engine": "DuckDuckGo (免费，无需 API Key)",
        "agents": ["Planner", "Executor", "Summarizer", "Verify"]
    }


@app.get("/tools")
async def list_tools():
    """获取可用工具列表"""
    from tools import get_tools_description
    return {
        "tools": TOOLS,
        "description": get_tools_description()
    }


if __name__ == "__main__":
    import uvicorn
    print(f"🚀 启动 OpenManus API 服务...")
    print(f"📦 使用模型: {DEEPSEEK_MODEL}")
    print(f"🔑 DeepSeek API: {'✅ 已配置' if DEEPSEEK_API_KEY else '❌ 未配置'}")
    print(f"🔍 搜索引擎: DuckDuckGo (免费，无需 API Key)")
    print(f"🤖 智能体: Planner → Executor → Summarizer → Verify")
    print(f"🔧 已加载工具数量: {len(TOOLS)}")
    uvicorn.run(app, host="0.0.0.0", port=8000)
