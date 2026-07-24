"""裸调 DeepSeek API —— 看看没有 RAG、没有 Agent、没有包装时，LLM 实际返回什么。

Usage:
    source .venv/bin/activate
    python examples/raw_deepseek_call.py
"""

from phoenix.config.settings import settings
from openai import OpenAI

client = OpenAI(
    api_key=settings.deepseek_api_key,
    base_url=settings.deepseek_base_url,
)

print("=" * 60)
print("场景 1：LLM 知识范围内的问题")
print("=" * 60)

response = client.chat.completions.create(
    model=settings.deepseek_default_model,
    messages=[
        {"role": "user", "content": "Python 的 GIL 是什么？一句话回答。"},
    ],
)

print(f"模型:     {response.model}")
print(f"回答:     {response.choices[0].message.content}")
print(f"finish:   {response.choices[0].finish_reason}")
print(f"tool_calls: {response.choices[0].message.tool_calls}")
print()

print("=" * 60)
print("场景 2：LLM 不知道的事情（没有 RAG）")
print("=" * 60)

response = client.chat.completions.create(
    model=settings.deepseek_default_model,
    messages=[
        {
            "role": "user",
            "content": "Project Phoenix 项目的默认 Provider 配置是什么？",
        },
    ],
)

print(f"模型:     {response.model}")
print(f"回答:     {response.choices[0].message.content}")
print(f"finish:   {response.choices[0].finish_reason}")
print(f"tool_calls: {response.choices[0].message.tool_calls}")
print()

print("=" * 60)
print("场景 3：问实时数据（没有 Agent/tool）")
print("=" * 60)

response = client.chat.completions.create(
    model=settings.deepseek_default_model,
    messages=[
        {"role": "user", "content": "深圳今天天气怎么样？"},
    ],
)

print(f"模型:     {response.model}")
print(f"回答:     {response.choices[0].message.content}")
print(f"finish:   {response.choices[0].finish_reason}")
print(f"tool_calls: {response.choices[0].message.tool_calls}")
print()

print("=" * 60)
print("观察：")
print("- 场景 1：LLM 知道 GIL → 直接回答")
print("- 场景 2：LLM 不知道 Project Phoenix → 可能编造或说实话")
print("- 场景 3：LLM 没有实时数据 → 可能编造天气或告诉你它不知道")
print("")
print("这三个场景就是你需要 RAG 和 Agent 的原因。")
print("=" * 60)
