# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-21

### Added
- Check-digit validators for Chilean RUT, Brazilian CPF and CNPJ (including the
  alphanumeric CNPJ), Mexican CURP, RFC and CLABE, Argentinian CUIT/CUIL and CBU,
  Colombian NIT, Peruvian RUC and Uruguayan cédula, cross-checked against python-stdnum.
- Detector for those identifiers plus emails, payment cards and phone numbers, with
  keyword-gated detection for IDs that have no check digit.
- Four modes: `pseudonymize`, `fake`, `mask` and `redact`, with a vault to restore values.
- `StreamRestorer` for streamed model output.
- `tachar proxy` for OpenAI-compatible and Anthropic APIs, JSON and server-sent events.
- CLI commands `scan` (text, JSON, SARIF), `redact`, `restore` and `kinds`.
- GitHub Action and pre-commit hook.

[Unreleased]: https://github.com/victorbarrera1/tachar/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/victorbarrera1/tachar/releases/tag/v0.1.0
