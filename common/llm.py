"""LLM factory. Returns an OpenAI-compatible chat model wired to OpenRouter."""

import os

from langchain_openai import ChatOpenAI


def get_llm(temperature: float = 0.2) -> ChatOpenAI:
    # Support both OpenRouter (OPENROUTER_API_KEY) and direct OpenAI (OPENAI_API_KEY)
    api_key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Set OPENROUTER_API_KEY or OPENAI_API_KEY in .env")

    using_openrouter = bool(os.environ.get("OPENROUTER_API_KEY"))
    default_base_url = "https://openrouter.ai/api/v1" if using_openrouter else "https://api.openai.com/v1"
    default_model = "openai/gpt-4o-mini" if using_openrouter else "gpt-4o-mini"

    return ChatOpenAI(
        model=os.environ.get("LLM_MODEL", default_model),
        base_url=os.environ.get("LLM_BASE_URL", default_base_url),
        api_key=api_key,
        temperature=temperature,
    )
