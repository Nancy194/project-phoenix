"""Phoenix AI Platform — Enterprise AI Engineering.

Usage:
    from phoenix import LLM
    llm = LLM("openai")
    response = llm.chat("Hello, world!")
"""

from phoenix.llm.facade import LLM

__version__ = "0.1.0"

__all__ = ["LLM"]
