import logging

from decouple import config
from django.db import transaction
from openai import OpenAI

from ..models import IAInteraction
from .retry_utils import retry_with_backoff

logger = logging.getLogger(__name__)


def get_ai_client():
    """Configura el cliente de IA dependiendo del proveedor elegido en el .env"""
    provider = config("AI_PROVIDER", default="openrouter").lower()

    if provider == "openai":
        api_key = config("OPENAI_API_KEY", default="")
        base_url = None
        default_model = "gpt-3.5-turbo"
        if not api_key:
            logger.warning("Falta OPENAI_API_KEY en el .env")
    else:
        api_key = config("API_KEY_OPENROUTER", default="")
        base_url = "https://openrouter.ai/api/v1"
        default_model = "meta-llama/llama-3.1-8b-instruct"
        if not api_key:
            logger.warning("Falta API_KEY_OPENROUTER en el .env")

    client = OpenAI(api_key=api_key, base_url=base_url)
    return client, default_model


def registrar_interaccion(
    prompt, tema=None, usuario=None, respuesta=None, success=False, error=None
):
    try:
        with transaction.atomic():
            IAInteraction.objects.create(
                tema=tema,
                usuario=usuario,
                prompt=prompt,
                respuesta=respuesta,
                success=success,
                error=error,
            )
    except Exception:
        logger.exception("No se pudo registrar la interacción con IA.")


def generar_respuesta_llm(
    prompt, temperature=0.7, max_tokens=4000, tema=None, usuario=None
):
    model = "desconocido"

    try:
        client, model = get_ai_client()

        def call_api():
            return client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=30,
            )

        response = retry_with_backoff(call_api)

        texto = response.choices[0].message.content.strip()

        registrar_interaccion(
            tema=tema, usuario=usuario, prompt=prompt, respuesta=texto, success=True
        )

        return {"success": True, "text": texto}

    except Exception as e:
        logger.error(f"Error de conexión con la IA ({model}): {str(e)}")

        registrar_interaccion(
            tema=tema, usuario=usuario, prompt=prompt, success=False, error=str(e)
        )

        return {"success": False, "error": str(e)}
