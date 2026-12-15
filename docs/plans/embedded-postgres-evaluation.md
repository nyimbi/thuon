# Embedded PostgreSQL for Thuon — evaluation & recommendation

Decision context (2026-12-15): move Thuon from per-store SQLite to an
embedded PostgreSQL so concurrent agents (scheduler, pipelines, chat,
MCP clients, terminal agents, tray/CLI processes) get simultaneous
read/write access with real transactions. Requirements, in the user's
order: **multi-OS** (Thuon ships worldwide), **small size**,
**minimal management** (the punter must never administer a database).

Candidates examined by cloning/inspecting sources and smoke-testing
the finalists on this machine (macOS arm64):

| Solution | Form | PG / pgvector | mac-arm64 size | Lifecycle | Verdict |
|---|---|---|---|---|---|
| **kainpl `embedded-postgres`** | PyPI wheel (py3-none per platform), Apache-2.0 | 18.6 / 0.8.6 + contrib | 12 MB wheel, 41 MB installed | `get_server(pgdata)`; inter-process refcount (DiskList+file lock): start once, stop when last process exits; Unix-socket URI on mac/linux | **RECOMMENDED** |
| pg0 (hindsightai) | Rust binary + Python SDK, MIT | 18.7 / 0.8.5 | 33 MB wheel; extracts 124 MB to `~/.pg0/installation` | Explicit named-instance start/stop; TCP 127.0.0.1:5432 (auto-fallback port) | Viable, rejected (below) |
| orm011 `pgserver` | PyPI wheel (per-Python-version), Apache-2.0 | 16.2 / pgvector | 10 MB | Same API as kainpl (its fork source) | Stale since mid-2024; exit-strategy value only |
| leontrolski `postgresql-binaries` | Binaries-only wheel (theseus-rs builds) | 18.x / none | 13 MB | None — caller shells initdb/pg_ctl | Rejected: requires Python ≥3.12 (Thuon is 3.11), no lifecycle layer |
| zonkyio binaries | Maven/Java ecosystem | 17/18 / no pgvector in vanilla builds | — | Java-first; Python wrappers download at runtime | Ecosystem mismatch |
| PGlite (ElectricSQL) | WASM Postgres (JS/Node/browser), Apache-2.0 | PG 17-ish / pgvector | — | In-process JS | Rejected: no Python embedding; needs a Node sidecar — more management, not less |
| testing.postgresql / pytest-postgresql / testcontainers | Test fixtures | system/Docker | — | Ephemeral test DBs | Test-only; possible CI use later, not a runtime |
| System PostgreSQL (brew/apt) | User-installed | varies | — | User administers | Rejected by definition (this machine already has a 5432 listener with an incompatible role setup — exactly the friction embedded exists to remove) |

## Evidence from smoke tests (this machine, macOS arm64)

- `embedded-postgres`: `get_server()` → PostgreSQL 18.6 live in ~2 s,
  `CREATE EXTENSION vector` + distance operator work, URI is a Unix
  socket (`host=<pgdata>`). **Two processes** against one pgdata wrote
  20 rows each concurrently with zero loss; the server stopped itself
  when the last process exited — the exact multi-agent lifecycle
  Thuon needs, with nobody managing start/stop.
- `pg0`: also works (18.7 + vector), but: TCP listener (port
  collisions + macOS firewall prompt risk for an unsigned binary
  across worldwide installs), explicit instance lifecycle, and this
  machine's `~/.pg0` already carries **910 MB of orphaned instances**
  from prior use — instance sprawl is the management tax Thuon must
  not ship. 33 MB wheel vs 12 MB.

## Why kainpl `embedded-postgres` wins under the stated criteria

1. **Multi-OS, one wheel each:** manylinux x86_64/aarch64/armv7l,
   macOS arm64/x86_64, win_amd64; single `py3-none` wheel per platform
   (not per Python version). Python ≥3.9 — Thuon 3.11 covered.
2. **Small:** 12 MB download; binaries are a vanilla source build
   (`world-bin`, `--without-icu/openssl`, localhost/socket-oriented),
   no bundled extras to bloat or patch around.
3. **Minimal management:** one call owns everything — initdb if
   needed, port/socket selection, multi-process refcount, shutdown at
   last exit, root-in-container handling. The punter's data dir simply
   gains a `pgdata/`; there is no server to install, configure,
   secure, or remember to stop. Unix sockets also dodge corporate
   firewalls and antivirus port scanners worldwide.
4. **Exit strategy is built in:** it is a fork of `pgserver` with an
   identical `get_server(pgdata, cleanup_mode=...)` API — if the
   (young, single-maintainer, Sep-2026) project stalls, swapping to
   pgserver or pg0 behind Thuon's own wrapper is a small change. The
   Python layer is 641 lines over upstream binaries; worst case we
   vendor it (Apache-2.0).

Known caveats to design around: Windows admin-token issue with
`mkdtemp()`-created dirs (Thuon will own its data dir explicitly —
mitigated); PostgreSQL major upgrades need a `pg_upgrade`/dump-restore
path (true of every embedded option; pin the package version and move
deliberately); per-test `initdb` is slow, so the test fixture will
use one session server + `CREATE DATABASE … TEMPLATE` cloning.

## Migration shape (when scheduled)

1. `core/pg_runtime.py`: owns `get_server(writable_data_dir()/pgdata)`,
   exposes the URI; all stores connect via psycopg here. One server,
   many schemas/databases — not one server per store.
2. Hot stores first by concurrency pain: KB chunks + vectors
   (pgvector behind the existing `VectorSearchTool` interface),
   job_scheduler, chat_store, approvals. Then the long tail.
3. Per-store SQLite→PG migration scripts (schema translation is
   mechanical: same names/types, `INSERT OR IGNORE` → `ON CONFLICT`,
   rowid ordering → explicit sequence/identity where relied upon).
4. Single-transaction wins as we land each store: accounting↔ledger
   bridge and invoice↔ledger matching become real joins/transactions.
5. Test fixture: session-scoped server, per-test database via template
   clone; keep the 1,850-test suite at comparable speed.

Non-goal: running Thuon against an external/system PostgreSQL.
Embedded-only keeps the worldwide install story identical everywhere.

## Apache AGE for the KB graph? No (2026-12-15)

AGE (openCypher graph extension) is **not** in the embedded build —
the wheel ships PG contrib + pgvector only (verified against the
installed extension list; no `age.control`). Adding AGE would mean
maintaining our own per-OS PostgreSQL builds — the opposite of the
small/minimal-management criteria that chose embedded-postgres.

It is also unnecessary for Thuon's graph shape. The ontology/entities
stores already are a relational property graph: `relations
(subject, predicate, object)` triples + `mentions` co-occurrence.
Every current query is an equality lookup, a GROUP BY aggregate
(conflicts, predicates), or a 1-hop self-join (`related()`), and the
roadmap needs (entity-neighbourhood context assembly, alias
resolution, invoice↔ledger matching) are 1–2-hop joins. Arbitrary-depth
traversal, if ever needed, is a recursive CTE in vanilla PG — the
bundled `ltree` extension covers hierarchy paths. At OPC scale
(~7k entities) AGE's Cypher ergonomics buy nothing while its agtype
planner costs and dual data model (labels/edges beside triples
tables) add drift risk. Revisit only if variable-length path queries
become the dominant KB workload *and* profiling shows CTE pain.

### Fork feasibility: AGE + PostGIS as first-class citizens (measured 2026-12-15)

The Datacraft-CloudOps fork of kainpl is the natural vehicle
(Apache-2.0; already carries Windows/armv7l/trusted-publishing
fixes). Its `pgbuild/Makefile` builds extensions PGXS-style against
the install tree (pgvector pattern) — both extensions slot in there.

**AGE — easy, tiny.** Built `PG18/v1.8.0-rc0` against the embedded
PG 18.6 tree on macOS arm64 (needed: Homebrew bison, `PERL=/usr/bin/perl`,
full-path `SDKROOT` to the installed MacOSX SDK — all CI-runner
standard). Installed footprint: **860 KB uncompressed, 276 KB
gzipped** (659 KB `age.dylib` + 190 KB SQL/control). Loaded and
queried successfully in the embedded server (`CREATE EXTENSION age`,
Cypher MATCH returned the seeded node). Wheel delta ≈ **+0.3 MB →
~12.3 MB**. Caveats: AGE 1.8 for PG18 is still rc; bison version
flags need care per-OS in CI.

**PostGIS — feasible, but the cost is build complexity, not just
size.** Measured from this machine's Homebrew PostGIS 3.7:
`postgis-3.dylib` 1.2 MB, topology 0.5 MB, raster 0.7 MB, sfcgal
0.4 MB; **libgeos 3.5 MB, libproj 3.8 MB, proj.db 10 MB** (minimal
data; the full PROJ grid share is 775 MB and must stay out), GDAL
27 MB (raster only), SFCGAL 19 MB (optional 3D). GEOS+PROJ have no
PGXS shortcut — they must be built per-OS (6 targets incl. armv7l)
and linked (static .a builds measured locally make this viable),
with rpath/`@loader_path` fixes on macOS and DLL shipping on Windows.

| Configuration | Wheel delta (compressed est.) | New wheel size |
|---|---|---|
| AGE only | +0.3 MB (measured) | **~12.3 MB** |
| AGE + PostGIS vector-core (no raster/SFCGAL, minimal proj.db) | +10–12 MB | **~23 MB** |
| AGE + full PostGIS (raster/GDAL/topology/SFCGAL) | +35 MB | **~47 MB** |

Recommendation: add AGE to the Datacraft fork now (same Makefile
pattern as pgvector, `make install` into the tree, `CREATE EXTENSION
age` smoke test in CI). Treat PostGIS as a follow-up decision: build
time per release roughly doubles-to-triples, and Thuon's geospatial
need (places/trips) is unproven — ship vector-core only if adopted.

**Done (Datacraft fork `3bbd57a`, pushed):** AGE as a first-class
PGXS build (serial, GNU-bison handling, per-OS smoke Cypher test);
tier-A Lindela extensions built and live-verified on macOS arm64 —
`pg_cron` (v1.6.8), `hypopg` (1.4.6), `pg_qualstats` (2.1.4),
`pg_stat_kcache` (REL2_3_2), `rum` (1.3.15, needs `USE_PGXS=1`),
`ip4r` (2.0.2 + downstream PG18 TRUE/FALSE sed patch), `semver`
(v0.43.0), `pgtap` (v1.3.4), `pg_partman` (v5.5.1) — plus a macOS
install-name fixup for libpq-linked dylibs (absolute CI-runner paths
would otherwise break relocated wheels; found via pg_cron). Also
landed in the same commit: hardened `prepare_pgdata` in the package
(auto-creates missing parents, tighten leaf to 0700, clear errors
for file/non-empty/version-mismatched pgdata, never deletes user
data) with unit tests.

**Still outstanding from Lindela's 38:** PostGIS family +
`pgrouting`/`ogr_fdw`/`pointcloud` (GEOS/PROJ/GDAL builds — see size
table above), `timescaledb`/`vectorscale` (own build system,
`shared_preload_libraries` requirement, split Apache/TSL licensing),
`h3` (needs the H3 C library built first), `pgcrypto`/`http`
(absent from the `world-bin` install set; http needs libcurl),
and unverified-upstream set (`pg_wait_sampling`, `pg_show_plans`,
`pg_sphere`, `tdigest`, `prefix`, `icu_ext`, `unit`) — add only once
a canonical source is verified, never guessed.

**Measured wheel size with all of the above (2026-12-15):** published
macOS arm64 wheel 11.83 MB; grafting AGE + the 9 tier-A extensions
into an extracted copy of that wheel and re-zipping (deflate-6)
gives **13.99 MB (+2.16 MB, +18%)**; uncompressed pginstall
40 MB → 53 MB. Compressed attribution: pg_partman 1.37 MB (mostly
SQL migration history — trimmable later), AGE 0.28 MB, pgtap 0.24 MB,
all other tier-A extensions ≤0.08 MB each. Other platforms scale
from their own baselines (11–17 MB published range).
