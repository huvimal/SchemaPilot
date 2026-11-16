# Verification scope

Verified locally on 2026-11-16 using Python 3.11.9, PostgreSQL 17.12, CPU ONNX Runtime and CPU PyTorch. Exact Python packages are recorded in `requirements-lock-windows.txt`.

Completed:

- Nine unit tests: all curated query forms, write/multi-statement rejection, table/function boundaries, nested-query rejection, year interpolation bounds and independent fixture/reference checks.
- Actual PostgreSQL startup, schema/role provisioning and seed verification under the dedicated workspace cluster.
- Actual semantic model inference and SQL execution on 16 fixed supported cases, plus 8 ambiguity and 6 refusal cases.
- Actual pretrained T5 generation on the same 16 supported questions, preserving all rejected outputs.
- Direct database privilege/timeout probes and enforced output row-cap verification.
- Real Uvicorn loopback HTTP calls against the actual model/database.
- Actual Streamlit app-runner execution, human clarification and stale-proposal binding checks.
- Dependency consistency and model/artifact/workload evidence checks recorded at handoff.

Evidence paths:

- `benchmarks/run-v1.json`: frozen public evaluation, with raw proposals/failures and no credentials.
- `reports/integration.json`: actual HTTP/Streamlit integration evidence.
- `reports/clarification-ui.json`: explicit human choice and stale-question checks.
- `private/encoder/manifest.json`, `private/t5/manifest.json`: source revisions/checksums.
- `private/postgres-artifact.json`: official binary URL and downloaded archive hash, without independent signature verification.

The portable PostgreSQL runtime is supervised together with its clients because managed Windows sessions can isolate process/network lifetimes across separate tool calls. Normal verification shuts down the dedicated database and API processes. The UI launcher also targets its own process tree on Ctrl+C.

The semantic evaluation's earlier copy is retained locally as `reports/semantic-v1.json`; the frozen report additionally includes actual T5 runs. Model thresholds, labels and question set were not tuned between them.

Not verified: Linux portable-runtime management, Docker execution, hosted GitHub Actions, live-browser visual layout, public deployment, multi-user authentication, high-load behavior, independent relevance adjudication or general text-to-SQL quality. CI configuration runs only unit checks and must not be represented as a database/model benchmark.
