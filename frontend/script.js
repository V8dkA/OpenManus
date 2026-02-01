// 配置
const API_BASE_URL = 'http://localhost:8000';

// DOM 元素
const chatMessages = document.getElementById('chatMessages');
const messageInput = document.getElementById('messageInput');
const sendButton = document.getElementById('sendButton');

// 初始化
document.addEventListener('DOMContentLoaded', () => {
    messageInput.focus();
    autoResizeTextarea();
});

// 自动调整输入框高度
function autoResizeTextarea() {
    messageInput.addEventListener('input', () => {
        messageInput.style.height = 'auto';
        messageInput.style.height = Math.min(messageInput.scrollHeight, 150) + 'px';
    });
}

// 获取当前时间
function getCurrentTime() {
    const now = new Date();
    const hours = now.getHours().toString().padStart(2, '0');
    const minutes = now.getMinutes().toString().padStart(2, '0');
    return `${hours}:${minutes}`;
}

// 转义 HTML 防止 XSS
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// 创建用户消息元素
function createUserMessage(content) {
    const messageDiv = document.createElement('div');
    messageDiv.className = 'message user';
    messageDiv.innerHTML = `
        <div class="message-avatar">
            <span>👤</span>
        </div>
        <div class="message-content">
            <div class="message-bubble">${escapeHtml(content)}</div>
            <div class="message-time">${getCurrentTime()}</div>
        </div>
    `;
    return messageDiv;
}

// 创建 AI 消息容器（包含状态、任务列表、回复）
function createAIMessageContainer() {
    const container = document.createElement('div');
    container.className = 'message assistant';
    container.innerHTML = `
        <div class="message-avatar">
            <span>🤖</span>
        </div>
        <div class="message-content">
            <div class="ai-response-container">
                <div class="status-indicator" id="statusIndicator">
                    <span class="status-icon">⏳</span>
                    <span class="status-text">正在思考...</span>
                </div>
                <div class="task-list-container" id="taskListContainer" style="display: none;">
                    <div class="task-list-header">
                        <span class="task-list-icon">📋</span>
                        <span class="task-list-title">任务计划</span>
                    </div>
                    <div class="task-list" id="taskList"></div>
                </div>
                <div class="message-bubble" id="finalReply" style="display: none;"></div>
            </div>
            <div class="message-time" id="messageTime" style="display: none;"></div>
        </div>
    `;
    return container;
}

// 更新状态指示器
function updateStatus(container, status, message) {
    const indicator = container.querySelector('#statusIndicator');
    const statusIcon = indicator.querySelector('.status-icon');
    const statusText = indicator.querySelector('.status-text');
    
    const icons = {
        'planning': '🧠',
        'executing': '⚡',
        'summarizing': '📝',
        'verifying': '✅',
        'complete': '🎉',
        'error': '❌'
    };
    
    statusIcon.textContent = icons[status] || '⏳';
    statusText.textContent = message;
    
    if (status === 'complete' || status === 'error') {
        setTimeout(() => {
            indicator.style.display = 'none';
        }, 1000);
    }
}

// 显示任务列表
function showTaskList(container, tasks, userIntent) {
    const taskListContainer = container.querySelector('#taskListContainer');
    const taskList = container.querySelector('#taskList');
    
    // 设置标题包含用户意图
    const header = taskListContainer.querySelector('.task-list-title');
    header.textContent = `任务计划 - ${userIntent}`;
    
    // 渲染任务列表
    taskList.innerHTML = tasks.map(task => {
        const typeIcons = {
            'search': '🔍',
            'analyze': '📊',
            'generate': '✍️',
            'answer': '💬'
        };
        const icon = typeIcons[task.task_type] || '📌';
        
        return `
            <div class="task-item" data-task-id="${task.task_id}">
                <span class="task-checkbox">⬜</span>
                <span class="task-icon">${icon}</span>
                <span class="task-description">${escapeHtml(task.description)}</span>
            </div>
        `;
    }).join('');
    
    taskListContainer.style.display = 'block';
}

// 标记任务开始
function markTaskStart(container, taskId) {
    const taskItem = container.querySelector(`.task-item[data-task-id="${taskId}"]`);
    if (taskItem) {
        taskItem.classList.add('executing');
        taskItem.querySelector('.task-checkbox').textContent = '🔄';
    }
}

// 标记任务完成
function markTaskComplete(container, taskId) {
    const taskItem = container.querySelector(`.task-item[data-task-id="${taskId}"]`);
    if (taskItem) {
        taskItem.classList.remove('executing');
        taskItem.classList.add('completed');
        taskItem.querySelector('.task-checkbox').textContent = '✅';
    }
}

// 显示最终回复
function showFinalReply(container, reply, timestamp) {
    const replyDiv = container.querySelector('#finalReply');
    const timeDiv = container.querySelector('#messageTime');
    
    replyDiv.textContent = reply;
    replyDiv.style.display = 'block';
    
    timeDiv.textContent = timestamp;
    timeDiv.style.display = 'block';
}

// 滚动到底部
function scrollToBottom() {
    chatMessages.scrollTo({
        top: chatMessages.scrollHeight,
        behavior: 'smooth'
    });
}

// 发送消息（使用 SSE）
async function sendMessage() {
    const content = messageInput.value.trim();
    if (!content) return;

    // 禁用输入
    messageInput.disabled = true;
    sendButton.disabled = true;

    // 添加用户消息
    const userMessage = createUserMessage(content);
    chatMessages.appendChild(userMessage);

    // 清空输入框
    messageInput.value = '';
    messageInput.style.height = 'auto';

    // 创建 AI 消息容器
    const aiContainer = createAIMessageContainer();
    chatMessages.appendChild(aiContainer);
    scrollToBottom();

    try {
        // 发起 SSE 请求
        const response = await fetch(`${API_BASE_URL}/chat/stream`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ message: content }),
        });

        const reader = response.body.getReader();
        const decoder = new TextDecoder();

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            const chunk = decoder.decode(value);
            const lines = chunk.split('\n');

            for (const line of lines) {
                if (line.startsWith('data: ')) {
                    try {
                        const data = JSON.parse(line.slice(6));
                        handleSSEMessage(aiContainer, data);
                        scrollToBottom();
                    } catch (e) {
                        console.error('解析 SSE 数据失败:', e);
                    }
                }
            }
        }

    } catch (error) {
        console.error('请求失败:', error);
        updateStatus(aiContainer, 'error', '连接服务器失败');
        showFinalReply(aiContainer, '抱歉，连接服务器失败。请确保后端服务正在运行。', getCurrentTime());
    } finally {
        messageInput.disabled = false;
        messageInput.focus();
        sendButton.disabled = !messageInput.value.trim();
    }
}

// 处理 SSE 消息
function handleSSEMessage(container, data) {
    switch (data.type) {
        case 'status':
            updateStatus(container, data.status, data.message);
            break;
            
        case 'plan':
            updateStatus(container, 'executing', '正在执行任务...');
            showTaskList(container, data.tasks, data.user_intent);
            break;
            
        case 'task_start':
            markTaskStart(container, data.task_id);
            break;
            
        case 'task_complete':
            markTaskComplete(container, data.task_id);
            break;
            
        case 'complete':
            updateStatus(container, 'complete', '完成');
            showFinalReply(container, data.reply, data.timestamp);
            break;
            
        case 'error':
            updateStatus(container, 'error', '出错了');
            showFinalReply(container, `错误: ${data.message}`, getCurrentTime());
            break;
    }
}

// 事件监听器
sendButton.addEventListener('click', sendMessage);

messageInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
    }
});

messageInput.addEventListener('input', () => {
    sendButton.disabled = !messageInput.value.trim();
});

sendButton.disabled = true;
