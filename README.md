# tachar

[![CI](https://github.com/victorbarrera1/tachar/actions/workflows/ci.yml/badge.svg)](https://github.com/victorbarrera1/tachar/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue)
![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)

**Keep Latin American personal data out of your LLM prompts, and put it back in the answers.**

![tachar demo](docs/demo.gif)

*tachar* is Spanish for "to strike out". It finds Chilean RUTs, Brazilian CPFs and CNPJs,
Mexican CURPs, RFCs and CLABEs, Argentinian CUITs and CBUs, Colombian NITs, Peruvian RUCs,
Uruguayan cédulas, cards, emails and phone numbers. It swaps them for placeholders before a
prompt leaves your machine, and restores the real values in the model's reply, including
streamed replies.

[Español](README.es.md)

## Why

General-purpose PII tools are built around US and European identifiers. A Chilean RUT
(`12.345.678-5`), a Brazilian CPF (`123.456.789-09`) or a Mexican CURP usually goes straight
through them. Meanwhile, the rules on sending this data to third parties are getting stricter:
Chile's Ley 21.719 took effect on 1 December 2026, and Brazil's LGPD and Mexico's data
protection law already apply.

tachar is small and focused on that gap:

- **Check digits, not just patterns.** Every national ID with a check digit is validated with
  the issuer's algorithm, cross-checked against [python-stdnum](https://github.com/arthurdejong/python-stdnum)
  in the tests. Order numbers, prices and dates stay untouched.
- **Reversible.** Placeholders like `[[CL_RUT_1]]` go to the model and come back as the real
  value. The same person gets the same placeholder even when written in two formats.
- **A drop-in proxy.** Point an OpenAI-compatible or Anthropic client at `tachar proxy` and
  every request is redacted and every answer restored, streaming included.
- **No dependencies, no network, no model.** Pure Python standard library.

## Install

```bash
pip install git+https://github.com/victorbarrera1/tachar
```

Python 3.10 or newer, on Linux, macOS or Windows.

## Use it

### From the command line

```bash
tachar scan tickets/*.txt                    # report personal data, exit 1 if any
tachar redact ticket.txt --vault v.json      # placeholders out, mapping saved in v.json
tachar restore answer.txt --vault v.json     # real values back in
tachar redact ticket.txt --mode fake         # realistic fake values with valid check digits
tachar kinds                                 # everything tachar recognizes
```

`scan` can print `--format json` or `--format sarif` for GitHub code scanning, and masks
values in its output unless you pass `--show-values`.

### In Python

```python
from tachar import Redactor

r = Redactor()                                  # pseudonymize by default
prompt = r.redact("Mi RUT es 12.345.678-5, escríbeme a ana@empresa.cl")
# 'Mi RUT es [[CL_RUT_1]], escríbeme a [[EMAIL_1]]'

answer = call_your_llm(prompt)                  # the model never sees the real values
print(r.restore(answer))
```

For streamed answers, feed each chunk through `StreamRestorer`, which holds back a
placeholder until it has arrived whole:

```python
from tachar import StreamRestorer

s = StreamRestorer(r)
for chunk in stream:
    print(s.feed(chunk), end="")
print(s.flush())
```

### As a proxy in front of your provider

```bash
tachar proxy --upstream https://api.openai.com          # listens on 127.0.0.1:8787
```

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8787/v1")   # nothing else changes
```

For Anthropic's API:

```bash
tachar proxy --upstream https://api.anthropic.com
export ANTHROPIC_BASE_URL=http://127.0.0.1:8787
```

The proxy rewrites the text fields of the request (`messages`, `system`, `prompt`, `input`,
`instructions`) and restores JSON responses and server-sent events from the Chat Completions,
Responses and Messages APIs. Your API key is passed through untouched. It logs how many values
it replaced, never the values. Ollama, LM Studio, vLLM and other OpenAI-compatible servers
work the same way.

## Modes

| Mode | Output for `12.345.678-5` | Reversible |
| --- | --- | --- |
| `pseudonymize` (default) | `[[CL_RUT_1]]` | yes |
| `fake` | `21.614.790-1` (a different, valid RUT in the same format) | yes |
| `mask` | `**.***.678-5` | no |
| `redact` | `[CL_RUT]` | no |

`fake` is useful when the model or a downstream system expects real-looking values, for
example to build test data from production records. Fakes are deterministic for a given
`--seed`.

## What it recognizes

| Country | Kinds |
| --- | --- |
| Chile | RUT/RUN |
| Brazil | CPF, CNPJ (numeric and the alphanumeric format issued from July 2026) |
| Mexico | CURP, RFC, CLABE |
| Argentina | CUIT/CUIL, CBU/CVU, DNI (with a keyword nearby) |
| Colombia | NIT, cédula de ciudadanía (with a keyword nearby) |
| Peru | RUC, DNI (with a keyword nearby) |
| Uruguay | Cédula de identidad |
| Any | Email, payment card (Luhn and issuer prefix), phone numbers |

Bare digit runs need either a valid check digit with the right length and prefix, or a
keyword such as "RUT", "CPF" or "DNI" within a few words. Limit what is detected with
`--countries CL,BR` or `--kinds CL_RUT,EMAIL`. Add your own patterns with
`Redactor(extra=[Recognizer(...)])`.

## How well it works

- The test suite checks every validator against python-stdnum on thousands of generated and
  mutated values, and runs the proxy end to end against a simulated provider for JSON and
  streamed responses.
- As a false-positive check, `tachar scan` ran over 5,946 real files (93 MB of Python source,
  docs, JSON and CSV from a standard Python installation). Apart from email addresses and the
  ID examples in python-stdnum's own docs, it flagged one value: a 19-digit random seed that
  happens to be a valid Visa number.
- A separate benchmark with Spanish and Portuguese texts compares tachar with other tools:
  [latam-pii-bench](https://github.com/victorbarrera1/latam-pii-bench).

## What it doesn't do

- **Names and street addresses.** These need a language model or a named-entity recognizer.
  tachar leaves them alone. If you need them too, run tachar first for the structured IDs and
  an NER tool such as Presidio for names.
- **Legal compliance on its own.** Redaction lowers what you send; it doesn't replace a
  legal basis, a data processing agreement or advice from a lawyer.
- **A hosted service.** The proxy is meant to run on your machine or next to your app. Keep
  the vault file as protected as the data it holds.

## Status

Version 0.1. The proxy is tested against a simulated provider; it hasn't been run against
the live OpenAI or Anthropic APIs yet. Reports from real use are very welcome.

## Contributing

Bug reports with a sample (fake values, please) are the most useful contribution. A new
country or kind needs the issuer's algorithm, a link to its specification and tests. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
