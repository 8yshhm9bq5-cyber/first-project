# 微信 AI 聊天机器人 — 技术方案

## 一、方案概述

使用 **wxauto**（Windows UI 自动化）接入微信个人号 + **DeepSeek API** 作为大模型大脑，实现一个能和你聊天的微信 AI 智能体。

## 二、技术选型对比

### 微信接入方案

| 方案 | 原理 | 优点 | 缺点 |
|------|------|------|------|
| **wxauto** (推荐) | 基于 Windows UI 自动化，模拟操作微信客户端 | 免费、简单、稳定性好 | 仅 Windows，需微信窗口保持运行 |
| **Wechaty** | 通过协议（iPad/PC）接入微信 | 功能最全、社区活跃 | 需付费 Token（PadLocal），PC 协议免费但限制多 |
| **Gewechat** | Hook 微信 PC 客户端 | 功能强大、支持 Docker 部署 | 需特定微信版本，有封号风险 |

### 大模型选择

| 模型 | 说明 | 价格参考 |
|------|------|----------|
| **DeepSeek API** (推荐) | 国产模型，中文能力强，兼容 OpenAI SDK | ~$0.14/百万 token |
| Claude API | Anthropic 官方，能力最强 | 较高 |
| OpenAI API | GPT 系列，全球通用 | 中等 |
| 本地模型 (Ollama) | 完全免费离线运行 | 免费，但需要显卡 |

## 三、前置准备

### 3.1 硬件/环境

- Windows 10/11 电脑
- 已登录的微信 PC 版客户端
- Python 3.7+（排除 3.7.6 和 3.8.1）
- 两个微信号：一个当机器人，一个用来测试聊天

### 3.2 DeepSeek API Key

1. 访问 [platform.deepseek.com](https://platform.deepseek.com)
2. 注册账号并创建 API Key
3. 记录 API Key，代码中使用

### 3.3 安装依赖

```bash
pip install wxauto openai
```

## 四、核心架构

### 4.1 整体流程

```
[主循环 ~1秒] --> OpenChat(切换窗口) --> GetAllMessage(获取未读)
  |-- 过滤：跳过 msg.attr == 'self'（自己发的）和系统消息
  |-- 提取 sender + content
  |-- 更新该联系人的对话历史（保留最近 10 轮）
  |-- 调用 DeepSeek API（system prompt + 历史上下文）
  |-- SendMsg(回复给原联系人)
```

### 4.2 类设计：`WeChatBot`

**核心属性：**

| 属性 | 说明 |
|------|------|
| `wx` | wxauto.WeChat 实例，控制微信客户端 |
| `listen_list` | 要监听的联系人列表 |
| `conversation_history` | 按联系人维护的对话历史 dict |
| `client` | OpenAI SDK 客户端（指向 DeepSeek） |

**关键方法：**

| 方法 | 职责 |
|------|------|
| `__init__()` | 初始化微信连接、DeepSeek 客户端、加载配置 |
| `run()` | 主循环：轮询消息 -> 处理 -> 回复 |
| `_process_messages()` | 遍历监听列表，获取并处理新消息 |
| `_get_reply(sender, content)` | 调用 DeepSeek API 生成回复 |
| `_is_valid_message(msg)` | 过滤：跳过自己的消息、系统消息、空消息 |

## 五、关键技术细节

### 5.1 wxauto 核心 API

```python
from wxauto import WeChat

wx = WeChat()                              # 初始化，获取微信客户端控制权
wx.OpenChat("张三")                         # 切换到指定联系人聊天窗口
msgs = wx.GetAllMessage()                   # 获取当前窗口所有未读消息

for msg in msgs:
    print(msg.sender)                       # 发送者昵称
    print(msg.content)                      # 消息内容
    print(msg.attr)                         # 'self' / 'friend' / 'system'
    print(msg.type)                         # 'text' / 'image' / 'file'

wx.SendMsg("你好", who="张三")               # 发送文字消息到指定联系人
```

### 5.2 DeepSeek API 调用

```python
from openai import OpenAI

client = OpenAI(
    api_key="YOUR_API_KEY",
    base_url="https://api.deepseek.com/v1"  # DeepSeek 端点
)

response = client.chat.completions.create(
    model="deepseek-chat",
    messages=[
        {"role": "system", "content": "你是一个微信聊天助手"},
        {"role": "user", "content": "你好"},
    ]
)

reply = response.choices[0].message.content
```

### 5.3 消息过滤（避免回复自己的消息）

```python
# 通过 msg.attr 判断
if msg.attr == 'self':
    continue    # 跳过自己发的消息

if msg.attr == 'system':
    continue    # 跳过系统消息
```

### 5.4 对话历史管理

```python
# 每个联系人独立维护，保留最近 10 轮
conversation_history = {}  # {联系人昵称: [消息列表]}

# 追加用户消息
conversation_history[sender].append({
    "role": "user",
    "content": content
})

# 追加 AI 回复
conversation_history[sender].append({
    "role": "assistant",
    "content": reply
})

# 请求时只取最近 10 条
history = conversation_history[sender][-10:]
```

## 六、代码参考结构

```python
#!/usr/bin/env python3
"""微信 AI 聊天机器人 - wxauto + DeepSeek"""

import time
from wxauto import WeChat
from openai import OpenAI

# ── 配置 ──
DEEPSEEK_API_KEY = "your-api-key-here"
LISTEN_LIST = ["文件传输助手", "好友昵称"]
SYSTEM_PROMPT = "你是一个友好的微信聊天助手，请用简短自然的中文回复。"
POLL_INTERVAL = 1        # 轮询间隔（秒）
MAX_HISTORY = 10         # 每个联系人保留的最大对话轮数


class WeChatBot:
    def __init__(self):
        self.wx = WeChat()
        self.client = OpenAI(
            api_key=DEEPSEEK_API_KEY,
            base_url="https://api.deepseek.com/v1"
        )
        self.conversation_history = {}

    def run(self):
        """主循环"""
        print("=== 微信 AI 机器人已启动 ===")
        while True:
            try:
                self._process_messages()
            except Exception as e:
                print(f"错误: {e}")
            time.sleep(POLL_INTERVAL)

    def _process_messages(self):
        """遍历监听列表，处理新消息"""
        for contact in LISTEN_LIST:
            self.wx.OpenChat(contact)
            msgs = self.wx.GetAllMessage()
            for msg in msgs:
                if not self._is_valid_message(msg):
                    continue
                content = msg.content.strip()
                sender = contact
                print(f"[{sender}] {content}")

                reply = self._get_reply(sender, content)
                if reply:
                    self.wx.SendMsg(reply, who=sender)
                    print(f" -> {reply}")

    def _is_valid_message(self, msg):
        """过滤无效消息"""
        if msg.attr == 'self':
            return False
        if msg.attr == 'system':
            return False
        if msg.type != 'text':
            return False
        if not msg.content.strip():
            return False
        return True

    def _get_reply(self, sender, content):
        """调用 DeepSeek API 生成回复"""
        if sender not in self.conversation_history:
            self.conversation_history[sender] = []

        self.conversation_history[sender].append({
            "role": "user",
            "content": content
        })

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT}
        ] + self.conversation_history[sender][-MAX_HISTORY:]

        try:
            resp = self.client.chat.completions.create(
                model="deepseek-chat",
                messages=messages
            )
            reply = resp.choices[0].message.content
            self.conversation_history[sender].append({
                "role": "assistant",
                "content": reply
            })
            return reply
        except Exception as e:
            print(f"API 调用失败: {e}")
            return "抱歉，我现在无法回复，稍后再聊~"


if __name__ == "__main__":
    bot = WeChatBot()
    bot.run()
```

## 七、wxauto 注意事项

1. **仅限 Windows PC 微信**，不支持手机微信和网页版
2. 必须保持微信处于**登录状态**，不能关闭微信窗口
3. wxauto 底层使用 **UIAutomation** 模拟 UI 操作，只能获取当前聊天窗口中可见的消息
4. 没有真正的 WebSocket 实时推送，需要**轮询获取**
5. 消息发送频率不宜过高，避免被微信判定异常行为
6. 安装版本：微信 3.9.x 用 `wxauto`，微信 4.0.5+ 用 `wxautox4`

## 八、验证步骤

```bash
# 1. 安装依赖
pip install wxauto openai

# 2. 修改代码中的配置
#    - DEEPSEEK_API_KEY 填入你的 API Key
#    - LISTEN_LIST 填入要监听的联系人昵称

# 3. 确保微信 PC 版已登录

# 4. 运行
python D:\Claude\wechat_bot.py

# 5. 用另一个微信号给机器人号发消息，验证自动回复
```

## 九、参考资源

- wxauto GitHub: https://github.com/cluic/wxauto
- DeepSeek API 文档: https://api-docs.deepseek.com/
- DeepSeek 控制台: https://platform.deepseek.com
- [微信机器人完全指南 2026（掘金）](https://juejin.cn/post/7626945080696684544)
- [wxauto + AI 大模型实战（腾讯云）](https://cloud.tencent.com/developer/article/2442130)
- [wechaty 基于 PC 协议的免费方案（掘金）](https://juejin.cn/post/7475922443430248485)
- [把 AI 接入个人微信 2025.5 最新教程（知乎）](https://zhuanlan.zhihu.com/p/1901397850564305708)
