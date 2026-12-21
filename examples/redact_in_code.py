"""Redact before calling any model, restore after. No proxy needed."""

from tachar import Redactor, StreamRestorer

r = Redactor(countries=["BR"])
prompt = r.redact("Cliente CPF 123.456.789-09, empresa CNPJ 12.ABC.345/01DE-35")
print(prompt)  # Cliente CPF [[BR_CPF_1]], empresa CNPJ [[BR_CNPJ_1]]

# Pretend the model streams this back in small pieces:
chunks = ["Cadastro do CPF [[BR_", "CPF_1]] atualiza", "do para a empresa [[BR_CNPJ_1]]."]
s = StreamRestorer(r)
print("".join(s.feed(c) for c in chunks) + s.flush())
