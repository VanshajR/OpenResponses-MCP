from fastapi import HTTPException
from starlette.status import HTTP_400_BAD_REQUEST

from ...clients.litellm import get_model_list

CUSTOM_PROVIDER_PREFIXES = (
    'ollama/',
    'groq/',
    'anthropic/',
    'gemini/',
    'openrouter/',
    'bedrock/',
    'vertex_ai/',
    'huggingface/',
    'together_ai/',
    'mistral/',
    'cohere/',
    'perplexity/',
)


async def validate_model(model_name: str | None) -> None:
    if model_name is None:
        return
    # Allow any provider-prefixed model (ollama, groq, etc.) without allowlist check
    if any(model_name.startswith(prefix) for prefix in CUSTOM_PROVIDER_PREFIXES):
        return
    models = await get_model_list()
    available_models = [model['id'] for model in models]
    if model_name not in available_models:
        raise HTTPException(
            status_code=HTTP_400_BAD_REQUEST,
            detail=f'Model {model_name} not available. Available models: {available_models}',
        )
