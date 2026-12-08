# SyncMesh

SyncMesh is an educational offline-first inventory replication lab. Each node accepts local writes into its own SQLite database and later exchanges immutable operations with peers. It demonstrates version vectors, causal buffering, deterministic field conflict handling, snapshots, and compaction.

The backend is a Python/FastAPI modular monolith. The single React project site lives in [`site/`](site/); its simulator runs in the browser and does not connect to the node APIs.

## Start the three-node API lab

Requires Docker Engine/Desktop:

```powershell
docker compose up --build
```

Open the node APIs at <http://localhost:8001/docs>, <http://localhost:8002/docs>, and <http://localhost:8003/docs>. Start the site separately with `cd site`, `npm ci`, and `npm run dev`.

## Learn the system

Read [howitsworks.md](howitsworks.md) for the architecture, data model, API, replication lifecycle, security, setup, limitations, and tested commands. The [migration plan and validation notes](docs/architecture-migration.md) summarize repository cleanup and architecture changes.

This is a learning prototype, not a production database. Authentication does not encrypt traffic; use a protected network and TLS for any deployment beyond a local lab.
