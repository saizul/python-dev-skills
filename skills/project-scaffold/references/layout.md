# Generated layout and why

```
acme-report/
  pyproject.toml          metadata, build backend, ruff/pytest/mypy config, dev group
  README.md  CHANGELOG.md  LICENSE  .gitignore
  src/acme_report/
    __init__.py           __version__ via importlib.metadata, public API in __all__
    core.py               example function with a doctest-style docstring
    cli.py                argparse CLI: main(argv) -> int  (with --cli)
    __main__.py           python -m acme_report             (with --cli)
    py.typed              PEP 561 marker: ship type information
  tests/
    test_core.py          parametrize + pytest.raises(match=)
    test_cli.py           calls main([...]) and checks stdout/stderr/exit code
  .github/workflows/ci.yml
```

| Choice | Reason |
| --- | --- |
| `src/` layout | Tests import the installed package, so missing files in the wheel are caught; no accidental imports from the working directory |
| Static `version = "0.1.0"` | One source of truth; read at runtime with `importlib.metadata.version()`. Switch to `hatch-vcs`/`setuptools-scm` for git-tag versions |
| `pythonpath = ["src"]` in pytest config | `pytest` works in a fresh clone before `pip install -e .`; CI still installs the package |
| `[dependency-groups] dev` | PEP 735: dev tools are not published as an extra; `pip install --group dev` (pip 25.1+), `uv sync` |
| ruff `E,F,W,I,B,UP,SIM,RUF`, `E501` ignored | Common bug-finding rules; the formatter owns line length |
| mypy `strict = true` | Easy to keep strict from day one; loosen per module if needed |
| `filterwarnings = ["error"]` | Deprecations fail tests early instead of breaking on the next upgrade |
| CI matrix min..3.14 | Tests every supported version; extend when a new Python is released |
| `twine check` in CI | Catches README/metadata problems before publishing |

## Add-ons

### pre-commit

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.8.0            # replace with the latest tag
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format
```

### Dependabot

```yaml
# .github/dependabot.yml
version: 2
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule: { interval: weekly }
  - package-ecosystem: pip
    directory: /
    schedule: { interval: weekly }
```

### Release to PyPI with trusted publishing

Configure the trusted publisher on PyPI (project settings -> Publishing), then:

```yaml
# .github/workflows/release.yml
on:
  release:
    types: [published]
jobs:
  pypi:
    runs-on: ubuntu-latest
    environment: pypi
    permissions:
      id-token: write
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-python@v6
        with: { python-version: "3.13" }
      - run: pip install build && python -m build
      - uses: pypa/gh-action-pypi-publish@release/v1
```

No API token is stored anywhere.

### Coverage

`pip install pytest-cov`, then `pytest --cov=acme_report --cov-branch --cov-report=term-missing`.

### Moving an existing flat project

1. Generate into a temporary directory with the same name.
2. `git mv mypkg src/mypkg`; copy `pyproject.toml` sections over the old metadata.
3. Fix imports in tests that relied on the working directory.
4. Build the wheel and inspect it: `python -m build && python -m zipfile -l dist/*.whl`.
