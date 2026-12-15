<!-- Managed by hexaqual - DO NOT EDIT MANUALLY -->
---
trigger: always_on
description: Enforce strict hexagonal architecture layer isolation across domain, ports, adapters, and infra.
---

## Hexagonal Boundary Isolation

All code in this repository strictly adheres to Hexagonal Architecture (Ports and Adapters). The dependency flow is strictly unidirectional inward toward the domain.

### Layer Isolation Invariants
1. **`domain/`**: Pure business logic, value objects, and state machines; zero external framework or I/O dependencies.
2. **`ports/`**: Abstract ABC interfaces (`@abstractmethod`); must never import from `adapters/` or `infra/`.
3. **`adapters/`**: Concrete implementations; must never import from `infra/`.
4. **`infra/`**: Dependency injection wiring, pipelines, registries, and application bootstrap.

### Verification
- Boundary violations are strictly prohibited and checked by `uv run hexaqual deps linter` (or `import-linter`).
