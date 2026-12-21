"""Send a support ticket to an OpenAI-compatible model through tachar.

tachar proxy --upstream https://api.openai.com      # or http://localhost:11434 for Ollama
python examples/openai_through_proxy.py
"""

import os

from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8787/v1")
MODEL = os.environ.get("MODEL", "llama3.1:8b")

ticket = (
    "Hola, soy cliente con RUT 12.345.678-5. Mi tarjeta 4111 1111 1111 1111 fue cobrada dos "
    "veces. Escríbanme a ana@empresa.cl o al +56 9 8765 4321."
)

reply = client.chat.completions.create(
    model=MODEL,
    messages=[
        {"role": "system", "content": "Eres agente de soporte. Repite los datos de contacto."},
        {"role": "user", "content": ticket},
    ],
)
# The provider only saw [[CL_RUT_1]], [[CARD_1]], [[EMAIL_1]] and [[PHONE_1]].
print(reply.choices[0].message.content)
