from llama_index.llms.openai_like import OpenAILike
from config import settings

llm = OpenAILike(
    model=settings.LLM_MODEL_NAME,
    api_base=settings.LLM_API_BASE,
    api_key=settings.LLM_API_KEY,
    context_window=settings.LLM_CONTEXT_WINDOW,
    max_new_tokens=settings.LLM_MAX_NEW_TOKENS,
    is_chat_model=True,
    is_function_calling_model=False,
    temperature=settings.LLM_TEMPERATURE,
    stream=True
)