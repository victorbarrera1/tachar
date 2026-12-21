# Contributing to tachar

Thanks for helping. A few things make a contribution easy to accept.

## Reporting a miss or a false alarm

Open an issue with the smallest text that shows the problem. **Use fake values**: generate
them with `tachar redact --mode fake` or change digits until the check digit fails. Never
paste someone's real ID.

## Adding a country or a kind

1. Link the issuer's specification of the format and the check digit.
2. Add the validator and a generator to `src/tachar/checksums.py`.
3. Add the recognizer to `src/tachar/recognizers.py`. Bare digit runs without a check digit
   must set `needs_context=True`.
4. Add tests: generated values, mutated values, and at least one look-alike that must not
   match. If python-stdnum supports the identifier, compare against it.

## Development

```bash
git clone https://github.com/victorbarrera1/tachar && cd tachar
python -m venv .venv && . .venv/bin/activate
pip install -e . pytest python-stdnum ruff
pytest
ruff check src tests && ruff format --check src tests
```

## Branches and commits

- Branch from `develop` as `feature/<topic>` or `fix/<topic>`, and open the pull request
  against `develop`. `main` only receives releases.
- Keep commits small, one topic each, written as `type(scope): description`
  (`feat`, `fix`, `docs`, `test`, `refactor`, `chore`).

## Code of conduct

Be kind and assume good faith. Maintainers may remove comments or contributions that aren't.
