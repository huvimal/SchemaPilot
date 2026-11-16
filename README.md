# SchemaPilot

Inspectable English sales analytics with a local semantic query catalog, an optional experimental text-to-SQL model, and **actual PostgreSQL SELECT-only privileges**. Questions produce a proposal first; the UI requires a separate review/execution action.

The default is **semantic routing to eight curated SQL plans**, not unrestricted SQL generation. A pretrained MiniLM encoder matches authored intent anchors; SQL is compiled from the chosen plan and a validated period. The optional T5 mode actually generates SQL and is evaluated separately. Its poor results are preserved instead of being replaced with catalog answers.

## Measured local results

- 13/16 supported authored questions returned the independently calculated expected rows; three abstained for clarification.
- 8/8 authored ambiguity/unsupported cases requested clarification; 6/6 authored refusal cases were refused.
- Experimental T5: 0/16 matching results under this prompt/schema/guard contract. See raw outputs and rejection reasons.
- Six direct database privilege probes were denied with SQLSTATE `42501`, even after disabling the reader's default read-only mode. Database timeout and result row-limit checks also passed.
- Nine unit tests passed. Actual PostgreSQL, HTTP and Streamlit application-runner checks are separate from those tests.

See [RESULTS.md](RESULTS.md), [VALIDATION.md](VALIDATION.md) and [benchmarks/run-v1.json](benchmarks/run-v1.json). These are small self-authored English cases on fictional data, not a general text-to-SQL benchmark or production security certification.

```mermaid
flowchart LR
    Q[English question] --> M[Local semantic encoder]
    M --> C[Curated plan + validated year]
    M --> A[Clarification or refusal]
    A --> H[Optional explicit human selection]
    H --> C
    Q --> T[Optional experimental T5 SQL]
    C --> P[Inspectable SQL proposal]
    T --> P
    P --> R[Human review in UI]
    R --> G[AST allowlist + fixed limits]
    G --> D[PostgreSQL SELECT-only role + READ ONLY transaction]
    D --> O[Actual result rows + executed SQL]
```

## Data and analytics contract

`database.fixture()` generates 20 customers, 10 products, 120 orders and 240 line items across 2024/2025. Names, regions, purchases and prices are fictional. An additional private table exists only to test denied access. No real customer database is connected.

The eight plans cover paid revenue, monthly paid revenue, order counts by status, top five products by units, top five customers by paid spending, revenue by region, total customer count and product listing. Revenue, spending and units use **paid orders only**; status counts include all statuses. Values are fictional currency units without FX, taxes, returns accounting or discounts. Monetary values are returned as decimal strings.

Only 2024, 2025 or explicit all-time periods are supported for order metrics. Static customer/product records have no creation timestamp. Unknown metrics, relative dates, specified entity/category filters and ambiguous matches require clarification. Routing can still misunderstand unseen wording; the UI review step matters. A human-confirmed catalog choice is explicitly labelled and is not counted as automatic model success.

Schema descriptions are fetched through the reader's actual `information_schema` permissions. Proposals include the relevant table/column metadata and candidate intent scores. Result rows come from PostgreSQL, not generated natural-language answers.

## Models

- Semantic routing: [sentence-transformers/paraphrase-MiniLM-L3-v2](https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2), Apache-2.0, revision `4ca70771034acceecb2e72475f72050fcdde4ddc`; ONNX CPU, mean pooling plus normalization.
- Optional generation: [osllmai/text-to-sql](https://huggingface.co/osllmai/text-to-sql), Apache-2.0 per its model card, revision `c09153af036a491cafacc27e2ef505bbed66bc49`; T5-small, CPU, greedy decoding, 96-new-token cap. It is not trained here and is not assumed to understand this PostgreSQL schema reliably.

Preparation can reuse a verified local ServeBench encoder export. Otherwise it downloads the pinned encoder and exports it independently. Weights are checked against upstream LFS SHA-256, local artifacts have manifests, inference disables remote model code and uses local files only. No paid API, key or model upload is involved. Neither thresholds nor labels were tuned after inspecting evaluation results.

## Setup — Windows x64, Python 3.11

The verified path uses a **dedicated portable PostgreSQL 17.12 cluster** under ignored `private/`, not a system service. It does not modify other PostgreSQL instances. Docker was unavailable for this local verification.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install torch==2.10.0 --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements-model.txt
.\.venv\Scripts\python.exe dbctl.py prepare
.\.venv\Scripts\python.exe prepare_models.py --t5
```

The EDB binary archive is approximately 386 MB, the encoder base approximately 70 MB, and T5 approximately 242 MB; expanded libraries/runtime files need additional disk space. `dbctl.py` downloads the Windows archive from EDB's official distribution over TLS and records its hash; an independently signed vendor checksum is not verified. Do not use this Windows binary manager on Linux.

Random local admin/reader passwords are generated in ignored `private/db.json`; no password needs to be pasted into the UI or committed. This is a local-demo credential file, not a production secret manager. `requirements-lock-windows.txt` records the verified environment; the CPU PyTorch wheel requires the official CPU package index when installing that lock.

## Run UI or API

```powershell
.\.venv\Scripts\python.exe -X utf8 launch.py
```

Open `http://127.0.0.1:8519`. Keep the terminal open. Choose **Semantic catalog**, ask `Plot monthly paid sales totals in 2025.`, select **Propose SQL**, inspect the SQL/schema/business rule, then **Run reviewed SQL**. Changing question/mode invalidates the displayed proposal. Clarification offers an explicitly labelled human plan/period selection.

Use **Ctrl+C** to stop the supervised runtime. For the API, stop the UI runtime first and run:

```powershell
.\.venv\Scripts\python.exe -X utf8 launch.py --api
```

Open `http://127.0.0.1:8521/docs`. `/propose` accepts `{"question":"Plot monthly paid sales totals in 2025."}`. Review the returned SQL and send it as `{"sql":"...","row_limit":50}` to `/execute`. This explicit API split is a workflow convention, not authentication or cryptographic approval enforcement. `/execute` also accepts manually reviewed SQL subject to the same application/database boundaries.

The supervisor keeps database and clients in one process tree, which is important in managed Windows execution environments. Only one supervisor should own the project runtime at a time. `dbctl.py stop` targets this cluster alone if manual cleanup is needed.

## Query boundaries

- Application: one SELECT, four fully qualified sales tables, restricted functions/casts; no CTEs, nested queries, set operations, SELECT INTO, locking clauses or multiple statements. Column validity is ultimately checked by PostgreSQL; parsing does not prove semantics.
- Database: reader is not an owner/superuser and has only CONNECT, sales schema USAGE and SELECT on four tables. No CREATE/TEMP or write grants. Application calls set READ ONLY per transaction, statement timeout 750 ms and a maximum result limit of 100 rows.
- The row cap limits returned rows, not the amount of scanning/grouping required; the statement timeout provides a separate execution bound. Connection count is capped in the dedicated cluster. This is not a full resource scheduler, multi-tenant authorization or defense against every denial-of-service technique.

Read-only defaults alone are not a privilege boundary because clients may change session settings. The direct probes deliberately disable that default and verify that actual ACLs still deny writes/DDL/private-table reads. All probe transactions roll back. The timeout probe deliberately bypasses the application function allowlist to exercise the server's timeout.

## Reproduce verification

Close an existing runtime first; choose a new report filename:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -X utf8 verify_project.py --t5 --output reports/my-new-run.json
```

The verifier starts/stops only the dedicated cluster, verifies the actual seed against the Python fixture, evaluates real model proposals against an independent Python aggregation reference, probes database boundaries, runs real HTTP requests and checks Streamlit's app runner. Reports are not silently overwritten. Unit tests alone do not measure model quality, and app-runner checks are not visual browser verification.

No public deployment, authentication system, Docker execution, hosted CI run, independent domain benchmark or real-client performance is established. The API is for loopback use. Do not attach this prototype to a real business database.

Database references: [PostgreSQL privileges](https://www.postgresql.org/docs/17/ddl-priv.html), [schema privileges](https://www.postgresql.org/docs/17/ddl-schemas.html), [transaction defaults/timeouts](https://www.postgresql.org/docs/17/runtime-config-client.html). Portable runtime: [EDB official binary downloads](https://www.enterprisedb.com/download-postgresql-binaries).
