"""Project Phoenix — First Demo.

Prerequisites:
    1. cp .env.example .env
    2. Edit .env with your real API keys
    3. source .venv/bin/activate

Usage:
    python examples/demo.py
"""

from __future__ import annotations

from phoenix import LLM
from phoenix.llm.types import Message, Role


def demo_simple_chat():
    """Simplest possible call — string in, response out."""
    print("=" * 50)
    print("Demo 1: Simple Chat")
    print("=" * 50)

    llm = LLM("deepseek")
    response = llm.chat("用一句话介绍深圳")

    print(f"Model:   {response.model}")
    print(f"Reply:   {response.content}")
    print(f"Tokens:  {response.usage.total_tokens if response.usage else 'N/A'}")
    print(f"Cost:    ${llm.total_cost:.6f}")
    print()


def demo_multi_turn():
    """Multi-turn conversation — messages with history."""
    print("=" * 50)
    print("Demo 2: Multi-turn Conversation")
    print("=" * 50)

    llm = LLM()

    response = llm.chat("用三个词形容深圳")
    print(f"Q: 用三个词形容深圳")
    print(f"A: {response.content}")
    print(f"   Cost so far: ${llm.total_cost:.6f}\n")

    response = llm.chat("把这三个词翻译成英文")
    print(f"Q: 把这三个词翻译成英文")
    print(f"A: {response.content}")
    print(f"   Cost so far: ${llm.total_cost:.6f}\n")


def demo_provider_switch():
    """One line to switch providers."""
    print("=" * 50)
    print("Demo 3: Provider Switching")
    print("=" * 50)

    for name in ["openai", "anthropic"]:
        try:
            llm = LLM(name)
            response = llm.chat("Say 'hello' in exactly 3 words.")
            print(f"{name:>10}: {response.content}")
            print(f"{'':>10}  cost: ${llm.total_cost:.6f}")
        except Exception as e:
            print(f"{name:>10}: SKIPPED ({type(e).__name__}: {e})")
    print()


def demo_with_system_prompt():
    """System prompt for controlling LLM behavior."""
    print("=" * 50)
    print("Demo 4: System Prompt")
    print("=" * 50)

    from phoenix.llm.types import LLMRequest

    llm = LLM("openai")
    request = LLMRequest(
        messages=[
            Message(role=Role.SYSTEM, content="你是一个深圳本地导游。用一句话回答，不超过 30 个字。"),
            Message(role=Role.USER, content="深圳有什么好玩的？"),
        ],
    )
    response = llm.chat(request)

    print(f"Reply:   {response.content}")
    print(f"Tokens:  {response.usage.total_tokens if response.usage else 'N/A'}")
    print(f"Cost:    ${llm.total_cost:.6f}")
    print()


def demo_cost_summary():
    """Show accumulated cost across all demos."""
    print("=" * 50)
    print("Demo 5: Cost Summary")
    print("=" * 50)

    llm = LLM()
    for q in ["Hello", "What is Python?", "Say goodbye"]:
        response = llm.chat(q)
        print(f"  Q: {q}")
        print(f"  A: {response.content[:50]}...")

    print()
    print(llm.cost_summary())


if __name__ == "__main__":
    import sys

    demos = {
        "1": demo_simple_chat,
        "2": demo_multi_turn,
        "3": demo_provider_switch,
        "4": demo_with_system_prompt,
        "5": demo_cost_summary,
        "all": None,
    }

    if len(sys.argv) > 1:
        choice = sys.argv[1]
    else:
        print("Available demos: 1 2 3 4 5 all")
        print("Usage: python examples/demo.py [demo_number|all]")
        choice = input("Which demo? ").strip()

    if choice == "all":
        for fn in [demo_simple_chat, demo_multi_turn, demo_provider_switch, demo_with_system_prompt, demo_cost_summary]:
            fn()
    elif choice in demos:
        demos[choice]()
    else:
        print(f"Unknown demo: {choice}")
