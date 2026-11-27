# dep_check.py checks

| Check | Severity | Meaning | Fix |
| --- | --- | --- | --- |
| `index.credentials` | high | `--index-url https://user:token@...` in a requirements file (value hidden) | Rotate it; use `PIP_INDEX_URL`, `.netrc` or keyring |
| `conflict` | high | No version satisfies every specifier for a package across the files read | Align specifiers; compile pins from one input |
| `lock.mismatch` | high | `uv.lock` version is outside the range in `pyproject.toml` | `uv lock` |
| `lock.missing` | medium | Declared in `pyproject.toml` but not in `uv.lock` | `uv lock` |
| `unpinned` | medium | Requirements file entry without any version | Pin (`==`) via a compile step |
| `lib_pinned` | medium | `==` in library metadata (`[project]` deps or extras) | Use `>=` ranges |
| `duplicate` | medium | Same normalized name twice in one file or group (same marker) | Keep one |
| `vcs.unpinned` | medium | `git+...` without a 40-character commit sha | Pin `@<sha>` |
| `hashes.partial` | medium | Some lines have `--hash`, others not | Regenerate with `--generate-hashes` |
| `include.missing` | medium | `-r`/`-c` target does not exist | Fix the path |
| `range_only` | low | Range (`>=`) in a `.txt` requirements file used for deployment | Ranges in `.in`, pins in `.txt` |
| `no_lower_bound` | low/info | Library or dev-group dependency without `>=` | Add the oldest tested version |
| `url.no_hash` | low | `https://...whl` without `#sha256=` | Add the hash |
| `upper_cap` | info | `<X` in `[project]` dependencies | Keep only for known breakage |
| `lock.multiple_versions` | info | `uv.lock` holds several versions (marker forks) | Usually fine |

Names are compared after PEP 503 normalization (`Django`, `django`, `DJANGO` are one package).
Requirements with environment markers (`; python_version < "3.11"`) are excluded from
conflict and lock checks, because they apply to different environments.

Version comparison follows PEP 440 for release numbers, pre-releases, post and dev
releases, `==X.*` wildcards and `~=`; local versions and epochs are approximated.

`requirements.in` files passed explicitly are only checked for duplicates and conflicts
(ranges are expected there).
