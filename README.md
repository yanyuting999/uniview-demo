# UniView Core Code

UniView is an interactive system for evidence-gated knowledge evolution, ontology-constrained investigation, and dependency-aware multi-view execution.

## Included

- `frontend/`: browser interface and interaction logic.
- `src/`: UniView services, API routes, ontology, and investigation logic.
- `scripts/`: utility and verification code.
- `tests/`: automated checks.
- Root-level Python files: supporting build and synchronization utilities.

## Excluded from this public repository

The public snapshot deliberately excludes demonstration data, document collections, figures, videos, design material, generated session state, backups, deployment configuration, and credentials. The service reads LLM credentials from runtime configuration; never commit `DEEPSEEK_API_KEY` or other secrets.

The code assumes the host application's FastAPI bootstrap and deployment environment for a full local service launch.
