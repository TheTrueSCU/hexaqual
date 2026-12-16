<!-- Managed by hexaqual - DO NOT EDIT MANUALLY -->
---
trigger: always_on
description: Enforce module size discipline (<= 800 lines) and cohesive subpackage organization.
---

## Module Size & Cohesive Subpackages

Keep source modules focused, readable, and fast to mutation-test.

### Directives
1. **800-Line Module Ceiling**:
   - Keep `src/` Python modules at **`<= 800` lines**.
   - When a module grows past 800 lines, split it into a cohesive subpackage (`<module>/`) with `__init__.py` re-exports preserving existing import paths and 1:1 `tests/unit/<module>/` parity.

2. **One Primary Responsibility / Independent Class per Module**:
   - Prefer one independent public class (or cohesive responsibility) per module. If a file accumulates multiple unrelated classes (e.g., separate handlers, views, or adapters), split them into dedicated files in a subpackage directory.
   - **Exemption**: Keep tightly coupled helper, value, or protocol types together in the same module (e.g., a `Node`/`Edge` class for a `Graph` class, domain DTOs/enums/exceptions, or internal mixins/builders) rather than creating micro-files.
