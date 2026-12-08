# SyncMesh: how it works

This document describes the code in this repository. It distinguishes the running API node from the separately deployed React site and labels simulation evidence as synthetic.

## 1. Project overview

SyncMesh is an educational offline-first inventory replication system. Each running node has its own SQLite database and can accept item changes while peers are unavailable. When communication returns, nodes exchange immutable operations and merge them into their local views. It is intended for developers learning replication, causality, conflict handling, and the trade-offs of disconnected systems; it is not a general-purpose inventory product or a production database.

## 2. Why SyncMesh exists

A centralized service cannot accept writes from a site that has lost its connection to that service. In a disconnected deployment, separately operating locations still need to record stock changes. SyncMesh demonstrates local writes followed by later peer synchronization, including duplicate delivery, out-of-order delivery, and concurrent edits. The implementation makes the operation history and merge decisions inspectable so they can be tested and discussed.

## 3. System design

SyncMesh is one deployable Python application using a modular monolith, feature-oriented packages, layers, and operation-driven replication. A node process exposes FastAPI, coordinates application behavior, invokes feature rules, and persists local state to SQLite. Its periodic synchronizer communicates with configured peer HTTP APIs.

The modular monolith keeps deployment and the SQLite transaction boundary simple. Feature packages group related business rules. The application service layer expresses inventory use cases; REST adapters translate HTTP requests and responses; infrastructure owns SQLite and Prometheus adapters. Replication records changes as operations rather than shipping whole rows for every ordinary update.

Microservices and a broker were not selected: the system is a teaching-scale single-process node with no demonstrated operational need for another distributed dependency. This keeps failure modes visible. The trade-off is that repository coordination has several responsibilities and each process is vertically scaled as a unit. A future deployment could split bounded capabilities only after measured load or independent scaling needs justify the added network and consistency complexity.

## 4. High-level design

```text
Browser
  └─ /site React walkthrough and simulator (local state; no API client)

Client / peer node
  └─ FastAPI interface (interfaces/rest_api)
       ├─ Application service (application/services)
       ├─ Feature rules (features/*)
       ├─ Shared settings, auth, rate limits (shared)
       └─ SQLite repository and schema (infrastructure/sqlite)
              ├─ immutable operation log
              ├─ pending causal operations
              ├─ materialized entities and registers
              ├─ conflicts, peer vectors, sync history
              └─ stable compacted vector

Peer synchronizer (features/peer_network) ── HTTP ──> peer FastAPI node
```

The React site is published separately (GitHub Pages). It does not call the FastAPI endpoints. Its browser simulator is a client-side teaching model tested against fixtures exported from the Python merge implementation.

## 5. Low-level design

- `interfaces/rest_api/app.py:create_app` validates settings, initializes the configured database, constructs one `Repository` and `Synchronizer`, registers lifecycle cleanup, metrics and routers, and exposes health/stat/debug routes. `node/main.py` is the stable Uvicorn factory.
- `application/services/inventory.py:InventoryService` coordinates list, create, field update, stock adjustment, and deletion use cases. It depends on an inventory repository protocol, not directly on SQLite. Missing items raise `InventoryItemNotFound` for the REST adapter to map to 404.
- `features/inventory/apply.py:apply_operation` is a pure transition over `EntityState`. It updates per-field registers, per-origin positive/negative stock components, and deletion tombstones; it performs no I/O.
- `features/operation_log/factory.py:create_operation` constructs a validated immutable operation from values supplied by the repository. The SQLite repository allocates the next sequence in its transaction; the factory does not allocate IDs or persist data.
- `features/replication/protocol/` owns Pydantic messages, vector comparison/merge, HLC values, hash range digests, and causal byte-budget selection.
- `features/conflict_resolution/rules.py` derives causal event vectors and stable conflict record contents. SQLite code finds candidate stored operations and persists those records.
- `features/peer_network/sync.py:Synchronizer` signs configured peer requests, checks digests/vectors, bootstraps snapshots when logs were compacted, exchanges bounded pages, records peer health, and retries failures with bounded jittered backoff.
- `features/snapshots/merge.py:merge_snapshot_entity` is a pure monotonic state merge. The SQLite repository persists its result and merges snapshot conflicts and vector baselines.
- `infrastructure/sqlite/repository.py:Repository` is the SQLite unit-of-work coordinator. Its connection context encloses writes so local operation creation plus projection update, and received batch plus conflict/view updates, commit or roll back together. It also handles pending gap draining, peer vectors, compaction and snapshot transfer. Helper modules `db.py`, `migrations.py`, `oplog.py`, `entities.py`, and `conflicts.py` contain SQLite-specific work.
- `features/graph_analysis/` analyzes causal histories and peer topologies. `features/simulation/` runs seeded schedules, gossip experiments, and deterministic report generation. `features/catalog_assistance/` has optional local text and image helpers; suggestions do not write to inventory.
- `infrastructure/observability/metrics.py` supplies Prometheus collectors. `shared/` contains validated environment settings, authentication helpers, and rate limiting.

## 6. Replication lifecycle

1. A client creates or changes an item through a node's REST API.
2. The inventory service delegates the use case to the repository. The repository allocates the next local sequence and gets the current version vector inside its SQLite connection.
3. `create_operation` builds an operation with ID `<origin_node_id>:<origin_seq>`, entity ID, operation kind and payload, base vector, HLC, and UTC wall clock.
4. In the same database transaction, the repository appends the operation, records any concurrent overlapping edits, applies the pure inventory transition, saves the materialized entity, and advances the local sequence.
5. The synchronizer periodically contacts configured peers. It compares bounded operation digest ranges and exchanges the peers' contiguous vectors and compacted prefixes.
6. It selects missing operations within the configured byte budget and sends exchange pages. A page is capped at 500 operations.
7. On receive, duplicate IDs or already-seen origin sequence numbers are ignored. New operations go into `pending_ops` first.
8. The repository repeatedly drains pending operations whose origin sequence is the next contiguous one and whose base-vector dependencies are available. A causal gap stays buffered.
9. Ready operations update the log and entity projection atomically. Stock changes merge as per-node positive/negative components. Field values use a per-field maximum over `(physical HLC, logical HLC, origin node, operation ID)`. Concurrent overlapping field updates also create stable conflict records.
10. Deletion creates a retained tombstone; the materialized item is hidden. Conflict review writes a normal later field operation.
11. Once every configured peer has acknowledged a prefix, compaction can remove that stable prefix while retaining the vector baseline and current projection. A peer behind a compacted prefix can receive a materialized snapshot.
12. Repeated exchange of the same valid operation history is intended to converge under the tested cases. The finite simulations and tests do not prove convergence for every possible execution or deployment.

## 7. Feature-by-feature ownership

| Feature | Main code | Inputs and outputs |
|---|---|---|
| Inventory | `features/inventory/`, `application/services/inventory.py` | Item payloads and state transitions; produces a visible projection or typed missing-item error. |
| Operation log | `features/operation_log/factory.py`, SQLite `oplog.py` | Allocated origin sequence and mutation metadata; produces immutable operation identity and stored log rows. |
| Replication | `features/replication/protocol/` | Operations and vectors; validates messages, compares/merges vectors, computes digest ranges and page selection. |
| Conflict resolution | `features/conflict_resolution/rules.py`, SQLite `conflicts.py` | Concurrent operations; yields deterministic conflict identity, winner/loser evidence and persisted review status. |
| Peer network | `features/peer_network/sync.py` | Peer URLs, vectors, digests and operations; yields exchange totals and health/retry state. |
| Snapshots | `features/snapshots/merge.py` and repository snapshot methods | Current entity plus incoming snapshot entity; yields merged state, persisted with a vector baseline. |
| Graph analysis | `features/graph_analysis/` | Bounded operation history or peer graph; yields causal/topology summaries. |
| Simulation | `features/simulation/` | Seed, schedules, network topology and experiment settings; yields synthetic reproducibility reports. |
| Catalog assistance | `features/catalog_assistance/text/`, `image/` | Local product text, image bytes or codes; yields normalized values, similarity and helper outputs only. |

## 8. Folder structure

```text
src/syncmesh/
  application/services/       inventory use cases
  features/
    catalog_assistance/       optional local text and image helpers
    conflict_resolution/      deterministic conflict record rules
    graph_analysis/           causal and peer graph analysis
    inventory/                pure inventory state transitions
    operation_log/            immutable operation factory
    peer_network/             HTTP peer synchronizer
    replication/protocol/     operations, vectors, HLC, digests, selection
    simulation/               seeded simulator and report command
    snapshots/                pure snapshot entity merge
  infrastructure/
    observability/            Prometheus adapter
    sqlite/                   schema, migrations, repositories and storage helpers
  interfaces/rest_api/        FastAPI app, dependencies, schemas and routers
  node/main.py                stable ASGI factory
  shared/                     settings, security, rate limiting
site/                         the one React application
  src/data/                   explanatory content and generated report
  src/features/simulator/     browser-only simulator, engine and parity fixture
  src/features/tour/          walkthrough state and hook
  src/sections/               page sections and site shell pieces
tests/                        unit, property, sync integration and simulation cases
docs/                         focused supporting engineering notes
reports/                      checked-in generated experiment report
```

Small package initializers exist where Python packages need them; the repository does not add unused CLI, event, workflow, lifecycle, or second frontend packages.

## 9. Data model and protocol

The validated `Operation` fields are `operation_id`, `origin_node_id`, `origin_seq`, `entity_id`, `op_type`, `payload`, `base_vector`, `hlc`, and `wall_clock`. Its ID must equal `<origin_node_id>:<origin_seq>`. Supported kinds are `create`, `set_field`, `delete`, and `adjust_quantity`; payload models reject extra fields and require a kind-compatible shape. For example:

```json
{
  "operation_id": "shop-a:12",
  "origin_node_id": "shop-a",
  "origin_seq": 12,
  "entity_id": "item-42",
  "op_type": "adjust_quantity",
  "payload": {"delta": -2},
  "base_vector": {"shop-a": 11, "shop-b": 4},
  "hlc": {"physical_ms": 1790000000000, "logical": 0},
  "wall_clock": "2026-09-21T12:00:00Z"
}
```

A version vector maps node IDs to contiguous sequence numbers. Pointwise maximum merges vectors. Causal comparison returns before, after, equal, or concurrent; wall-clock order does not replace this relation. `HLC` pairs a physical millisecond time with a logical counter and advances on local ticks and observed remote timestamps. It provides a stable ordering aid, not a causal proof by itself.

Field registers retain the value, event vector, HLC, origin and operation ID. A PN-counter stores positive and negative totals per origin, allowing a received replica to take componentwise maxima and recompute quantity. A tombstone retains deletion metadata so a delete is not lost when peers merge. `NodeSnapshot` carries node ID, vector, materialized entities (registers, counters, tombstone included), and conflict records. Exchange requests/responses carry sender/receiver vectors, bounded operation lists and counters.

## 10. Storage design

Every node uses its configured SQLite file. `schema.sql` defines `node_state`, `entities`, `change_log`, `pending_ops`, `conflicts`, `sync_log`, and `peer_vectors`; `migrations.py` upgrades existing databases. The operation log is immutable by application convention and uniqueness constraints protect both operation ID and `(origin_node_id, origin_seq)`. The materialized `entities` table is a queryable projection, not a replacement for the operation history.

The repository owns transaction boundaries. This preserves atomicity between operation append, applied state, conflict record and sequence/vector progress. `pending_ops` holds operations awaiting a gap or causal dependency. The repository only compacts a prefix after every peer ID supplied to the compaction call has a recorded vector; for each origin it uses the minimum acknowledgement. The materialized snapshot and node vector remain available for bootstrap after log removal. Compaction is rejected if no peer set is supplied.

## 11. API documentation

The API is created by `syncmesh.node.main:create_app --factory`; interactive OpenAPI is available at `/docs`. Request models are in `interfaces/rest_api/schemas.py`; operation and snapshot models live under `features/replication/protocol/messages.py`.

| Method and route | Request / response | Purpose and errors |
|---|---|---|
| `GET /health` | No body; `{status,node_id}` | Liveness identity. No auth. |
| `GET /stats` | No body; node ID, counts, vector, peer lag/status | Local operational summary. No auth. |
| `GET /metrics` | Prometheus text | Metrics. No auth; omitted from OpenAPI schema. |
| `GET /items` | No body; `{items:[...]}` | List visible items. |
| `POST /items` | `name`, optional `category`, `price`, `quantity`; item JSON | Create item, HTTP 201. Schema validation errors return 422. |
| `PATCH /items/{item_id}` | `{fields:{name?,category?,price?}}`; item JSON | Update supported fields. Missing/deleted item returns 404; invalid fields 422. |
| `POST /items/{item_id}/quantity` | `{delta:int}`; item JSON | Apply additive stock adjustment. Missing item 404. |
| `DELETE /items/{item_id}` | No body; empty HTTP 204 | Write delete/tombstone operation. Missing item 404. |
| `GET /conflicts` | No body; `{conflicts:[...]}` | List conflict rows. Admin auth and rate limit; credentials failures 401 or unconfigured 503. |
| `POST /conflicts/{conflict_id}/resolve` | `{fields:{...}}`; conflict ID and resolution operation ID | Write a later field operation. Missing conflict 404; closed/invalid selection 409; admin auth and rate limit. |
| `POST /admin/compact` | No body; removed count, stable vector, waiting peers | Compact peer-acknowledged prefixes. Missing peer acknowledgements wait; empty peer set 409. Admin auth and rate limit. |
| `POST /admin/connectivity` | `{online:boolean}`; `{online:boolean}` | Pause/resume outbound lab sync. Admin auth and rate limit. |
| `POST /admin/sync` | No body; exchange totals | Request immediate async exchange cycle. Admin auth and rate limit. |
| `GET /debug/causal-graph` | No body; bounded graph JSON | Summarize recent causal operations. Admin auth and rate limit. |
| `GET /debug/topology` | No body; peer topology JSON | Show configured peer edges/status. Admin auth and rate limit. |
| `GET /sync/digest` | No body; node ID and hash ranges | Peer anti-entropy check. Peer auth and rate limit. |
| `GET /sync/vector` | No body; node ID, vector, compacted vector | Peer sync state. Peer auth and rate limit. |
| `GET /sync/snapshot` | No body; `NodeSnapshot` | Export bootstrap state. Peer auth and rate limit. |
| `POST /sync/snapshot` | Validated `NodeSnapshot`; entity and operation counts | Merge peer bootstrap state. Invalid/self snapshot returns 422; peer auth and rate limit. |
| `POST /sync/exchange` | `ExchangeRequest`; `ExchangeResponse` | Receive operations and return up to 500 missing operations. Invalid operation/batch returns 422; peer auth and rate limit. |
| `WS /events` | No body; JSON node status every 2 seconds | Status stream; currently no explicit authentication dependency. |

The status, metrics, health, inventory, and WebSocket routes do not all require authentication. Do not expose the lab directly to an untrusted network.

## 12. React site

`site/` is the only React application. `App.tsx` composes the page, `sections/` contains the site header/footer and explanatory sections, `features/tour/` manages the guided walkthrough, and `features/simulator/` contains the browser simulator and merge engine. `data/` contains site copy and generated results. Vitest tests the app, tour, and simulator. `site/scripts/export_fixtures.py` runs the Python implementation to create a parity fixture.

The simulator runs in the browser and does not use a backend API client. Its results are a teaching model checked against selected Python fixtures; they are not a remote multi-node deployment.

## 13. Security

Settings use the `SYNCMESH_` prefix and `.env` in local development. Admin routes compare a configured bearer token using constant-time comparison. Peer routes validate a timestamp within `SYNCMESH_PEER_AUTH_WINDOW_SECONDS` and an HMAC-SHA256 over `timestamp + "." + exact_request_body`, using `SYNCMESH_PEER_SECRET`. Development mode permits missing secrets; non-development environments fail closed with 503 if a required secret is absent. Protected routes also use a fixed-window rate limiter.

HMAC authenticates integrity and shared-secret possession; it does not encrypt HTTP. The implementation has no TLS termination, nonce replay cache, automated peer identity provisioning, or production-grade authorization roles. Use a protected network and deploy TLS independently before transmitting sensitive data. Do not commit real secrets.

## 14. Installation and setup

The Python package requires Python `>=3.12,<3.14` and `uv`. The frontend uses Node.js 22 in CI with npm. Docker Compose requires Docker Engine/Desktop. SQLite is part of Python's standard library; each node's parent data directory is created by the database layer.

```powershell
uv sync --extra dev
cd site
npm ci
```

Optional local catalog extras are installed with `uv sync --extra dev --extra nlp --extra vision`. They add scikit-learn and OpenCV/Pillow/QR helpers; they are not needed for the API or simulator. Configuration defaults and examples are in `.env.example`; the names are `SYNCMESH_NODE_ID`, `SYNCMESH_DB_PATH`, `SYNCMESH_PEERS`, `SYNCMESH_SYNC_INTERVAL_SECONDS`, `SYNCMESH_CORS_ORIGINS`, `SYNCMESH_ENVIRONMENT`, `SYNCMESH_ADMIN_TOKEN`, `SYNCMESH_PEER_SECRET`, `SYNCMESH_PEER_AUTH_WINDOW_SECONDS`, `SYNCMESH_RATE_LIMIT_REQUESTS`, `SYNCMESH_RATE_LIMIT_WINDOW_SECONDS`, and `SYNCMESH_SYNC_BYTE_BUDGET`.

## 15. How to run

Run one node locally from the repository root:

```powershell
uv run uvicorn syncmesh.node.main:create_app --factory --app-dir src --reload
```

Run three nodes with separate SQLite volumes:

```powershell
docker compose up --build
```

The APIs are exposed on host ports 8001, 8002 and 8003. Stop with `docker compose down`; `docker compose down -v` also deletes the demo volumes.

Run the independent React site:

```powershell
cd site
npm run dev
```

Checks and reproducibility commands from the repository root:

```powershell
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run python -m syncmesh.features.simulation.run --reproduce
uv run python site/scripts/export_fixtures.py
docker compose config -q
```

In `site/`, use `npm run test:coverage`, `npm run lint`, `npm run format:check`, `npm run typecheck`, and `npm run build`. The report command runs seeded synthetic experiments and rewrites `reports/reproduce.json` plus the site report. The fixture exporter updates the browser merge fixture and report output from the Python implementation; CI checks these generated files for an unexpected diff.

## 16. Testing and correctness

`tests/unit/` covers schemas, HLC/vector logic, API, storage migrations, sync, snapshots, conflicts, regressions, optional helpers and graph analysis. `tests/property/test_convergence.py` uses Hypothesis to test randomized delivery orders/duplicates for modeled operations. `tests/simulation/test_cluster.py` tests seeded cluster schedules. `tests/unit/test_sync.py` exercises peer HTTP exchanges in-process, including page behavior. The `site/` Vitest suite checks UI, tour, and browser merge engine; coverage is collected from its code.

These tests provide evidence for the modeled scenarios and regressions they exercise. They do not prove crash recovery across every filesystem, arbitrary peer populations, Byzantine behavior, security against all network attackers, real-world workload performance, or mathematical convergence for all histories. The checked-in report's 1,000/1,000 schedule result is deterministic synthetic evidence, not a correctness proof.

## 17. Limitations

Implemented: per-node SQLite, local operation writes, bounded peer HTTP exchange, version vectors, duplicate handling, causal gap buffering, deterministic field registers, additive quantity components, tombstones, conflict review, peer-acknowledged compaction, snapshot bootstrap, optional HMAC/bearer checks, graph utilities, and seeded simulation.

Demonstrated by tests/synthetic runs: in-process peer synchronization, tested ordering and duplicate cases, snapshot restoration, tested conflict rules, and convergence of the configured randomized/seeded schedules.

Simulated only: site-side partition/reconnect interaction, seeded network gossip, approximate byte comparisons, and generated catalog duplicate examples. These are not production traffic or catalog benchmarks. The site does not connect to node APIs.

Not provided: peer discovery, encrypted transport, a durable external broker, distributed SQL, multi-user tenancy, a production identity/authorization system, operational backup/restore automation, or a production readiness guarantee. All node endpoints must be treated according to their actual auth behavior; several read and inventory routes are unauthenticated.

## 18. Future improvements

Reasonable next steps include authenticated access for all sensitive read routes and WebSockets, TLS deployment guidance, nonce-based replay prevention, backup/restore drills, database fault injection, larger and more diverse convergence properties, metrics integration tests, and measured sync performance under constrained networks. A true UI-to-API integration would require an explicit API client, deployment/CORS/auth design, and dedicated integration tests; the current static simulator should remain clearly described until such work exists. Consider storage or service extraction only if benchmarks or operational needs demonstrate a benefit.

## Migration summary

- Preserved the existing `/site` React application and the replication protocol, API routes, SQLite schema, and transaction boundary.
- Moved backend ownership into `application/`, `features/`, `interfaces/rest_api/`, `infrastructure/`, and `shared/`; updated tests, scripts, CI, package data and generated fixture/report source paths.
- Added inventory application use cases, an operation factory, pure conflict record rules, pure snapshot entity merge, and focused regression tests.
- Removed only verified unused items: `src/syncmesh/core/errors.py`, `site/src/data/results.labels.ts`, and the unused `@testing-library/user-event` dependency. Corrected stale site/docs statements and formatted existing files.
- The detailed phase plan and checks are in [docs/architecture-migration.md](docs/architecture-migration.md). Additional focused notes remain in `docs/consistency-model.md`, `docs/evaluation.md`, and [docs/threat-model.md](docs/threat-model.md).
