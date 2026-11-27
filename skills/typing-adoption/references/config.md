# Checker configuration for gradual adoption

## mypy (pyproject.toml)

Baseline: permissive globally, strict where code is already typed.

```toml
[tool.mypy]
python_version = "3.12"
files = ["src"]
warn_unused_configs = true
warn_redundant_casts = true
warn_unused_ignores = true
show_error_codes = true            # default since mypy 0.990, harmless
enable_error_code = ["ignore-without-code", "redundant-expr", "truthy-bool"]
check_untyped_defs = true          # type-check bodies of unannotated functions
# Turn these on globally once the error count allows it:
# disallow_untyped_defs = true
# disallow_any_generics = true

# Strict islands: add modules here as they become clean.
[[tool.mypy.overrides]]
module = ["acme.utils.*", "acme.config"]
strict = true

# Third-party packages with no types and no stubs. Keep this list short and explicit.
[[tool.mypy.overrides]]
module = ["legacy_sdk.*"]
ignore_missing_imports = true
```

Useful commands:

```bash
mypy --install-types --non-interactive src/   # installs suggested types-* stubs (review the list)
mypy -O json src/                              # one JSON object per line (mypy 1.11+)
mypy --strict src/acme/utils/                  # try strict on one package
stubgen -p legacy_sdk -o stubs/                # draft stubs for an untyped dependency
```

`mypy_path = "stubs"` makes local stubs visible.

## pyright / basedpyright (pyproject.toml)

```toml
[tool.pyright]
include = ["src"]
pythonVersion = "3.12"
typeCheckingMode = "standard"      # "basic" for the first baseline, "strict" per file later
reportMissingTypeStubs = false
reportUnnecessaryTypeIgnoreComment = "warning"
strict = ["src/acme/utils", "src/acme/config.py"]
```

Per-file opt-in: `# pyright: strict` at the top of a module.

```bash
pyright --outputjson > pyright.json
pyright --verifytypes acme       # completeness score for a published library's public API
```

## Ratchet in CI (GitHub Actions)

```yaml
- run: pip install mypy types-requests
- run: mypy src/ > mypy.txt || true
- run: python3 path/to/type_report.py mypy.txt --max-errors 850
```

Lower the number in the same PR that fixes errors. When it reaches zero, drop the
script and make `mypy src/` itself the gate.

## pre-commit

The `mirrors-mypy` hook runs in an isolated environment: list every stub package and
typed dependency in `additional_dependencies`, or results differ from CI.
