# tachar

**Saca los datos personales latinoamericanos de tus prompts antes de que lleguen a un modelo, y devuélvelos en la respuesta.**

![demo de tachar](docs/demo.gif)

tachar encuentra RUT chilenos, CPF y CNPJ brasileños, CURP, RFC y CLABE mexicanos, CUIT y CBU argentinos, NIT colombianos, RUC peruanos, cédulas uruguayas, tarjetas, correos y teléfonos. Los cambia por marcadores antes de que el prompt salga de tu máquina y pone los valores reales de vuelta en la respuesta del modelo, también cuando llega por partes (streaming).

[English](README.md)

## Por qué

Las herramientas de datos personales están pensadas para identificadores de Estados Unidos y Europa. Un RUT (`12.345.678-5`), un CPF o una CURP suelen pasar sin que los detecten. Y las reglas para enviar estos datos a terceros son cada vez más estrictas: en Chile la Ley 21.719 rige desde el 1 de diciembre de 2026, y en Brasil y México ya hay leyes vigentes.

- **Dígito verificador, no solo patrones.** Cada identificador se valida con el algoritmo de quien lo emite, comparado contra python-stdnum en las pruebas. Números de pedido, montos y fechas no se tocan.
- **Reversible.** Al modelo le llega `[[CL_RUT_1]]` y de vuelta llega el valor real. La misma persona recibe el mismo marcador aunque su RUT aparezca escrito de dos formas.
- **Proxy listo para usar.** Apunta un cliente compatible con OpenAI o Anthropic a `tachar proxy` y cada pedido sale tachado y cada respuesta vuelve restaurada.
- **Sin dependencias, sin red, sin modelo.** Solo la biblioteca estándar de Python.

## Instalación

```bash
pip install git+https://github.com/victorbarrera1/tachar
```

## Uso

```bash
tachar scan tickets/*.txt                    # informa datos personales, sale con 1 si hay
tachar redact ticket.txt --vault v.json      # pone marcadores y guarda el mapeo en v.json
tachar restore respuesta.txt --vault v.json  # devuelve los valores reales
tachar redact ticket.txt --mode fake         # valores falsos realistas con dígito válido
tachar proxy --upstream https://api.openai.com
```

```python
from tachar import Redactor

r = Redactor()
prompt = r.redact("Mi RUT es 12.345.678-5, escríbeme a ana@empresa.cl")
# 'Mi RUT es [[CL_RUT_1]], escríbeme a [[EMAIL_1]]'
print(r.restore(llamar_al_modelo(prompt)))
```

## Qué no hace

- **Nombres y direcciones.** Necesitan un modelo de lenguaje o un reconocedor de entidades; tachar no los toca. Combínalo con una herramienta como Presidio si los necesitas.
- **Cumplimiento legal por sí solo.** Reduce lo que envías, pero no reemplaza una base legal, un contrato con el proveedor ni la asesoría de un abogado.

Más detalles en el [README en inglés](README.md).

## Licencia

[MIT](LICENSE)
