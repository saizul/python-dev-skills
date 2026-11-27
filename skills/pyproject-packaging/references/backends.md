# Build backends and version sources

| Backend | `requires` | `build-backend` | Good for | Notes |
| --- | --- | --- | --- | --- |
| hatchling | `hatchling>=1.27` | `hatchling.build` | Pure Python, the sensible default | Finds `src/<pkg>` automatically; `hatch-vcs` for git-tag versions |
| setuptools | `setuptools>=77` | `setuptools.build_meta` | Existing setuptools projects, C extensions | 77+ supports PEP 639 license strings; `setuptools-scm` for git versions |
| flit-core | `flit_core>=3.12` | `flit_core.buildapi` | Tiny pure-Python libraries | Version and description read from the module docstring/`__version__` |
| pdm-backend | `pdm-backend>=2.4` | `pdm.backend` | PDM users | Dynamic versions from SCM or file |
| uv_build | `uv_build>=0.8,<0.10` | `uv_build` | Teams on uv | Strict: module must be `src/<name>`; upper bound recommended by uv |
| poetry-core | `poetry-core>=2.0` | `poetry.core.masonry.api` | Poetry projects | 2.x reads `[project]` |
| maturin | `maturin>=1.8` | `maturin` | Rust extensions (PyO3) | |
| scikit-build-core | `scikit-build-core>=0.11` | `scikit_build_core.build` | CMake / C++ | |
| meson-python | `meson-python>=0.17` | `mesonpy` | Meson builds (scientific) | |

The versions above are reasonable lower bounds at the time of writing; use the version you
actually build with.

## Single-sourcing the version

Pick exactly one source of truth.

1. **Static** (simplest): `version = "1.4.0"` in `[project]`. Read it at runtime with
   `importlib.metadata.version("dist-name")`; do not also keep `__version__` by hand.
2. **From git tags**:
   ```toml
   [build-system]
   requires = ["hatchling>=1.27", "hatch-vcs>=0.4"]
   build-backend = "hatchling.build"

   [project]
   dynamic = ["version"]

   [tool.hatch.version]
   source = "vcs"
   ```
   setuptools equivalent: `requires = ["setuptools>=77", "setuptools-scm>=8"]` and an
   empty `[tool.setuptools_scm]` table. CI checkouts need full history (`fetch-depth: 0`).
3. **From a file** (hatchling): `[tool.hatch.version] path = "src/pkg/__about__.py"`.

## Migrating

- `setup.py` with only static `setup(...)` arguments: move every argument to `[project]`,
  delete `setup.py` and `setup.cfg`, set `build-backend = "setuptools.build_meta"`.
- `install_requires` -> `dependencies`, `extras_require` -> `optional-dependencies`,
  `entry_points={"console_scripts": [...]}` -> `[project.scripts]`,
  `python_requires` -> `requires-python`, `package_data` -> backend-specific include rules.
- `[tool.poetry.dependencies]` `^1.2` means `>=1.2,<2`; for libraries prefer `>=1.2`.
- Development dependencies -> `[dependency-groups] dev = [...]` (pip 25.1+, uv, PDM, Poetry 2.1+ read it).
