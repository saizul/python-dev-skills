# lint_pyproject.py checks

| Check id | Severity | Meaning | Fix |
| --- | --- | --- | --- |
| `build-system.missing` | high | No `[build-system]`; pip uses legacy setuptools behaviour | Add `requires` + `build-backend` |
| `build-system.requires` | high | `requires` missing/empty, or the backend's distribution is not listed | List the backend package (`hatchling`, `setuptools`, ...) |
| `build-system.unpinned` | medium | A build requirement has no version bound | Add a lower bound you tested (`hatchling>=1.27`); upper caps only for known breakage |
| `build-system.backend` | medium/info | No `build-backend` (pip assumes `setuptools.build_meta:__legacy__`) or an uncommon one | Set it explicitly |
| `project.missing` | high | No `[project]` table | Add PEP 621 metadata |
| `project.poetry_only` | low | Metadata only in `[tool.poetry]` | Poetry 2 reads `[project]`; move it |
| `project.name` | high | Missing or invalid distribution name | Letters, digits, `-`, `_`, `.`; start and end alphanumeric |
| `project.version` | high | No version and not dynamic, or not PEP 440 | `version = "1.2.0"` or `dynamic = ["version"]` |
| `project.dynamic` | high/medium | `name` dynamic, field both static and dynamic, unknown field | Keep each field in one place |
| `project.description` | low | No one-line summary | `description = "..."` |
| `project.readme` | low/high | No readme, or the file does not exist | `readme = "README.md"` |
| `project.license` | low | No license, or deprecated table form | `license = "MIT"`, `license-files = ["LICENSE"]` |
| `classifiers.license` | high/low | `License ::` classifiers with an SPDX string (rejected) or at all (deprecated) | Remove them |
| `project.requires_python` | medium/low/info | Missing, no lower bound, upper cap, or an end-of-life minimum | `requires-python = ">=3.10"` |
| `classifiers.unknown` | medium | Not a trove classifier (bad root, empty part, double space, bad Development Status) | Copy from https://pypi.org/classifiers/ |
| `classifiers.python` | low | `Programming Language :: Python :: 3.8` below `requires-python` | Drop it |
| `classifiers.duplicate` | low | Same classifier twice | Remove one |
| `entry_points.format` | high | Script target is not `module:function` | `tool = "pkg.cli:main"` |
| `entry_points.reserved` | high | `[project.entry-points.console_scripts]` is forbidden | Use `[project.scripts]` |
| `dependencies.pinned` | low | `==` pin in `project.dependencies` | Ranges for libraries, pins in a lock file |
| `project.authors` / `project.urls` | info | Missing authors or URLs | Add them for the PyPI sidebar |
| `legacy.setup_py` | info | `setup.py` next to `pyproject.toml` | Keep only for build logic; static metadata goes to `[project]` |

The classifier check is structural (it cannot download the trove list offline). For a
complete check run `python -m build && python -m twine check dist/*`, and for classifier
names compare with the `trove-classifiers` package if it is installed.

Known false positives: projects that generate `[project]` fields with a custom backend
(`backend-path`) and projects that intentionally cap `requires-python` because of a
compiled dependency.
