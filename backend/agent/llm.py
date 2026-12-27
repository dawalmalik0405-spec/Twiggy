import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_nvidia_ai_endpoints import ChatNVIDIA


def create_llm() -> ChatNVIDIA:
    """Create a model only when a conversation starts."""
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    if not os.getenv("NVIDIA_API_KEY"):
        raise RuntimeError("Set NVIDIA_API_KEY in the project .env file.")
    return ChatNVIDIA(
        model=os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"),
        temperature=0.1,
        top_p=0.95,
        max_completion_tokens=8192,
        model_kwargs={"chat_template_kwargs": {"enable_thinking": False}},
    )
