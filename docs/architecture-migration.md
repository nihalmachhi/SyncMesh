# SyncMesh architecture migration plan

## Inspection findings

The checkout is clean on `main` at `f3d9268`. The current runtime is one FastAPI node per process, with one private SQLite file per node. The user interface in `site/` is a static React simulator; it does not call the node APIs. Compose starts three nodes only.

Current ownership and important callers:

- `node/api.py` constructs the app, database, repository, synchronizer, metrics, security/rate dependencies, graph endpoints, and lifespan task. `node/routers/*` are included here; the item routes call `Repository` directly.
- `node/storage/repository.py` is the transaction coordinator. It currently spans local operation creation, idempotent receive and causal buffering, inventory projection, conflicts, sync summaries, peer vectors, compaction, and snapshot import/export. `storage/{entities,oplog,conflicts}.py` are its SQLite helpers. Keeping each local write and each received batch atomic is a correctness invariant.
- `domain/apply.py` is the pure field-register, PN-counter, and tombstone transition function. `protocol/` contains immutable operation/wire schemas, HLC and vector rules, digests, and causal byte-budget selection.
- `node/services/sync.py` coordinates peer HTTP, digest checks, snapshot bootstrap, paginated exchanges, and retry backoff.
- `graphs/` contains causal history, topology, and synthetic gossip analysis. `simulation/` runs deterministic merge schedules and generates checked-in reports. Both have tests and real generator callers.
- `nlp/` and `vision/` are optional, local suggestion/helper libraries. The generated catalog report imports the NLP evaluator; none of these helpers writes inventory state.
- The unit, property, and simulation tests exercise operation identity, HLC ordering, causal gaps, duplicate delivery, atomic peer batches, pagination, compaction/snapshot bootstrap, auth, convergence, graph analysis, optional helpers, and seeded reports. `site/scripts/export_fixtures.py` imports the Python merge and PRNG implementations.
- `site/` has one app, one simulator, one tour hook, and page sections. `site/src/data/results.labels.ts` has no imports. `@testing-library/user-event` has no imports. `core/errors.py` has no callers. `site/src/data/content.ts` still says Compose starts a dashboard although the dashboard was removed.

## Target layout

Keep the package name, SQLite schema, wire payloads, route names, and node entry point stable. Organize existing implementation by ownership without adding services or infrastructure:

```text
src/syncmesh/
  application/services/       inventory use cases used by thin HTTP routes
  features/
    inventory/                pure state transitions and item behavior
    operation_log/             operation identity/factory and operation schemas
    replication/               vector/HLC/wire exchange and anti-entropy rules
    conflict_resolution/       pure conflict ordering and stable pair identity
    peer_network/               peer HTTP synchronization coordinator
    snapshots/                  validated snapshot models and pure state merge
    graph_analysis/             causal graph, topology, and gossip analysis
    simulation/                 seeded execution and report generation
    catalog_assistance/         optional text and image helpers
  interfaces/rest_api/         FastAPI app wiring, schemas, dependencies, routers
  infrastructure/
    sqlite/                     connection lifecycle, schema/migrations, repository adapters
    observability/              Prometheus collectors
  shared/                       settings, auth, rate limiter, and shared runtime types
  node/main.py                  stable Uvicorn factory
```

Small focused folders will only be created when they contain moved or new code. SQLite-specific CRUD and transaction work remains under infrastructure; the application service layer will own item route use-case checks. The SQLite repository remains the unit-of-work boundary so the operation log, causality buffer, conflict row, and materialized view are committed together. Snapshot state merge and conflict ordering will be extracted as pure feature logic while SQLite persistence remains infrastructure.

## Controlled phases

1. **Plan and baseline:** this file records the migration before file moves/deletions. Baseline Python: `uv run pytest -q` passed 46 tests at 86.35% coverage; `ruff check`, mypy, report regeneration/diff, and Compose config passed. Baseline style checks found `site/scripts/export_fixtures.py` needs Ruff formatting and Prettier reports 27 unformatted site files. Site coverage passed 10 tests at 98.57%; lint, typecheck, and build passed when run independently. `npm ci` reported 9 audit findings (7 moderate, 1 high, 1 critical); dependencies will not be upgraded as part of a layout refactor.
2. **Safe cleanup:** remove only `core/errors.py`, `site/src/data/results.labels.ts`, and the unused `@testing-library/user-event` package after reference checks. Correct the stale site instructions and historical forward-looking dashboard note. Format the fixture exporter and existing site files so their declared CI formatting gates pass. Preserve generated reports, fixtures, and all optional catalog helpers.
3. **Backend organization:** create the target packages and move existing code in cohesive groups; add small application use-case/pure merge modules where they separate real ownership. Update imports in source, tests, fixtures, scripts, Makefile, CI, Docker package-data references, and docs. Keep compatibility behavior at the public HTTP/wire/database boundaries. No schema, route, HLC, operation ID, causal vector, conflict, stock, tombstone, retry, snapshot, or compaction semantics change.
4. **Frontend and documentation:** keep `/site` as the only React app, update its quick start and describe its simulator as browser-local. Replace stale guide content with root `howitsworks.md` and a concise README; retain useful detailed protocol, threat-model, consistency, evaluation, and architecture docs, updating references rather than deleting them.
5. **Validation and delivery:** run Python coverage/property/convergence/integration tests, Ruff lint/format, mypy, deterministic report and fixture generation with clean-diff checks, frontend coverage/lint/format/typecheck/build, Compose config, and API factory startup tests. Attempt a Docker image build only if an engine is available. Commit and push each completed phase to `main`; do not create a branch.

## Safety checks before any deletion or move

- Delete candidates were checked with repository-wide `rg` references; the tests, scripts, Docker files, and docs do not call them.
- Every moved module has its source and callers listed above. Import and build gates will run after each migration phase.
- `schema.sql`, migrations, and data files are not cleanup targets. Existing protocol and generated fixture formats are preserved.
- If a move reveals an undocumented consumer or behavior difference, stop that specific move and retain the current path.

## Backend phase result

The backend now uses the feature-oriented paths shown above. REST item routes delegate to `application.services.inventory`; operation construction lives in `features.operation_log.factory`; deterministic conflict record construction lives in `features.conflict_resolution.rules`; and snapshot entity merging lives in `features.snapshots.merge`. SQLite still allocates the next local sequence and commits the operation, projection, conflict rows, and local sequence in the existing unit-of-work transaction. Snapshot persistence and compaction remain in the same repository boundary. The HTTP paths, SQLite schema, operation schema, and replication rules were preserved.

Validation after the move and extraction: `uv run pytest -q` passed 50 tests at 87.33% coverage (one Starlette/httpx deprecation warning); `uv run ruff check --fix src tests` fixed import order/formatting, and subsequent Ruff checks passed; `uv run mypy src` passed for 64 files; the seeded report and site fixtures regenerated from the moved modules; `docker compose config -q` passed; `syncmesh.node.main.create_app()` constructed a 15-route FastAPI app; `git diff --check` passed. The report path calculation was updated and verified at the repository root after the module move.

## Documentation and final validation result

The canonical developer reference is now the root `howitsworks.md`; `README.md` is a short introduction linking to it, and `docs/guide.md` redirects readers there. The reference covers all 18 requested topics, actual routes and auth boundaries, source ownership, replication/storage flow, setup/run commands, tests, limits, and a migration summary.

Final checks on the completed source and docs: `uv run pytest -q` passed 50 tests at 87.33% coverage; `uv run ruff check .` passed; `uv run ruff format --check .` found 89 formatted files; `uv run mypy src` passed for 64 files; site coverage tests passed 10 tests at 98.57%, and site lint, Prettier check, TypeScript check, and production build passed. Simulation/report and site-fixture generation were rerun and `git diff --exit-code` confirmed all generated artifacts are current. `docker compose config -q` passed. The app factory constructed the FastAPI app with 15 routes, and API TestClient integration tests passed.

The Docker engine is not running/available in this environment (`docker info` could not open the Docker Desktop Linux engine pipe), so image build and three-node runtime Compose checks could not be performed. Earlier `npm ci` reported 9 dependency audit findings (7 moderate, 1 high, 1 critical); no dependency versions were broadly upgraded for this refactor. The test run reports one Starlette/httpx TestClient deprecation warning.

Phase delivery on the existing `main` branch: plan `9dad81e`, cleanup `429af6d`, backend `553f9b1`; each was pushed to `origin/main`. Documentation phase is committed separately after the final review.
