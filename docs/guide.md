# SyncMesh learning guide

SyncMesh is an educational offline-first inventory replication lab. Each node writes to its own SQLite database and exchanges immutable operations with its peers when they are reachable. The current prototype demonstrates per-origin sequence numbers, version vectors, additive stock changes, and deterministic field conflict handling; it does not yet promise strong consistency or production-grade convergence.

## Start the lab

Requirements: Docker Desktop with its engine running.

```sh
docker compose up --build
```

The node APIs are available at <http://localhost:8001/docs>, <http://localhost:8002/docs>, and <http://localhost:8003/docs>. The separate static walkthrough and browser-only simulator are at <https://nihalmachhi.github.io/SyncMesh/>. Stop the API lab with `docker compose down`; remove demo databases only with `docker compose down -v`.

## Follow a change

1. A client sends an inventory request to one node.
2. The node appends an operation and updates its local SQLite view in a transaction.
3. The synchronizer compares peer version vectors and exchanges missing operations.
4. A replica ignores duplicate operation IDs and buffers gaps in an origin's sequence.
5. Field changes use causal context plus a deterministic tie-break; stock changes apply signed deltas.

The API and storage implementation live under `src/syncmesh/node/`; wire message and vector-clock types live under `src/syncmesh/protocol/`. The static walkthrough in `site/` is independent of the API. Admin routes use a bearer token and peer routes use timestamped HMAC-SHA256 when secrets are configured; production mode fails closed if either secret is missing. These controls do not encrypt traffic. Keep node ports on a trusted network and use TLS outside a lab.

## Development

Install development dependencies with `uv sync --extra dev`, then run `uv run pytest -q`, `uv run ruff check .`, and `uv run mypy src`.
