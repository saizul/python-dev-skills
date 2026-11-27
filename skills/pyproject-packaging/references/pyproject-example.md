# Annotated pyproject.toml (library with a CLI)

```toml
[build-system]
requires = ["hatchling>=1.27"]          # lower bound you tested; no unbounded names
build-backend = "hatchling.build"

[project]
name = "acme-report"                     # distribution name (pip install acme-report)
version = "0.3.0"                        # or dynamic = ["version"], see backends.md
description = "Turn CSV exports into Markdown reports"
readme = "README.md"
requires-python = ">=3.10"               # lower bound only
license = "MIT"                          # SPDX expression (PEP 639)
license-files = ["LICENSE"]
authors = [{ name = "Jane Doe" }]
keywords = ["csv", "report", "markdown"]
classifiers = [
  "Development Status :: 4 - Beta",
  "Programming Language :: Python :: 3",
  "Programming Language :: Python :: 3.10",
  "Programming Language :: Python :: 3.13",
  "Operating System :: OS Independent",
  "Typing :: Typed",                     # ship src/acme_report/py.typed
]
dependencies = [
  "httpx>=0.27",                         # ranges, not pins, in a library
  "tomli>=2.0; python_version < '3.11'", # environment markers for backports
]

[project.optional-dependencies]          # user-facing extras: pip install acme-report[excel]
excel = ["openpyxl>=3.1"]

[project.scripts]                        # installed command -> function
acme-report = "acme_report.cli:main"

[project.urls]
Homepage = "https://example.com/acme-report"
Source = "https://github.com/example/acme-report"
Issues = "https://github.com/example/acme-report/issues"
Changelog = "https://github.com/example/acme-report/blob/main/CHANGELOG.md"

[dependency-groups]                      # PEP 735: never published, for contributors
dev = ["pytest>=8", "ruff>=0.8", "mypy>=1.13"]

[tool.ruff]
line-length = 100

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "SIM"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = ["-ra", "--strict-markers"]
```

Layout:

```
acme-report/
  pyproject.toml
  README.md
  LICENSE
  src/acme_report/__init__.py
  src/acme_report/cli.py
  src/acme_report/py.typed
  tests/test_cli.py
```

The src layout makes tests run against the installed package, which catches missing
package data before users do.
