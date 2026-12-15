<!-- Managed by hexaqual - DO NOT EDIT MANUALLY -->
---
trigger: always_on
description: Modern Python 3.13 typing standards, PEP 695 generic syntax, and boundary contract rigor.
---

## Modern Python Typing Contracts

This ecosystem targets Python 3.12+ and is validated by `ty` and Ruff (`UP007`, `UP045`, `UP046`, `UP047`, `RUF013`).

### Directives & Idioms
1. **No Bare `Any` Across Domain Boundaries**:
   - Forbid bare `Any` or unstructured `dict[str, Any]` across domain and port boundaries.
   - Use strongly typed Pydantic models, immutable `@dataclass(frozen=True)` value objects, or `TypedDict`.

2. **Self-Documenting Custom Exception Hierarchies**:
   - Never raise generic `RuntimeError`, `ValueError`, or `Exception` for domain violations.
   - Define expressive exception hierarchies rooted in a package base error (e.g. `class HexaqueueError(Exception):`).
