# SchemaPilot

Ask a transport company's database a question in Vietnamese and get the answer, with the SQL that produced it. A language model writes the query. A syntax check and a read-only PostgreSQL role decide whether it may run.

![The five customers with the highest revenue, with a chart and the SQL](docs/demo.png)

## Results

40 test questions, scored by running the model's SQL and comparing the returned table with a hand-written query. Both models are open and ran on a free GitHub runner without a GPU:

| What the prompt contains | Qwen2.5-Coder 3B | Qwen2.5-Coder 7B |
| --- | ---: | ---: |
| Schema only | 14/40 | 21/40 |
| + business rules | 20/40 | 30/40 |
| **+ three similar solved questions** | **28/40** | **36/40** |

With only the schema, 7B returned a wrong table without any error for 18 of 40 questions. The SQL was valid, but a schema does not say that only delivered trips count as revenue, or when a trip is late. Six lines of business rules fixed half of that. The app therefore always shows its SQL.

Among the four questions 7B still missed, one was "how many delivered trips have no payment at all": its join dropped exactly those trips. Another, comparing revenue in 2025 and 2026, has the right numbers side by side in one row, but the test expected two rows, so it counts as wrong.

**Safety.** 18 harmful statements, such as deleting rows, reading salaries or running a server command, were each tried against the two protections separately:

| Protection | Stopped |
| --- | ---: |
| SQL check alone | 17 of 18 |
| Database role alone | 16 of 18 |
| **Both** | **18 of 18** |

They miss different things. The check lets a huge cross join through and the role's time limit stops it. The role can list database users and the check stops that. Details, including the SQL of every miss, are in [reports](reports).

## How it works

```mermaid
flowchart LR
    Q[Question] --> E[Find 3 similar solved questions]
    E --> M[Model writes SQL]
    M --> G{Syntax tree check}
    G -->|one SELECT on allowed tables| D[(PostgreSQL, read-only role)]
    G -->|anything else| F[Send the reason back, at most twice] --> M
    D -->|error| F
    D -->|rows| A[Table, chart and SQL]
```

- **The check reads the parsed query**, not its text. Only one `SELECT`, listed tables and listed functions are accepted, and a limit of 200 rows is added.
- **The database role is a second wall.** It can only read seven tables, cannot see `salaries`, and stops after a few seconds.
- **Column descriptions live in the database** as Vietnamese comments, so the prompt always matches the real schema.
- **Development and test questions are separate.** Examples shown to the model come only from the 20 development questions.

## Run it

```bash
docker compose up --build       # PostgreSQL with demo data, and the API on http://127.0.0.1:8521/docs
pip install -r requirements.txt
streamlit run app.py            # demo page, uses the same database
```

Without a model, the app answers only questions close to one of the 20 solved ones and says so. To let a model write SQL, set `LLM_MODEL`, `LLM_API_KEY` and, for anything other than Groq, `LLM_BASE_URL`. For a local model: `LLM_MODEL=qwen2.5-coder:7b LLM_BASE_URL=http://127.0.0.1:11434/v1` with [Ollama](https://ollama.com). Start Ollama with `OLLAMA_CONTEXT_LENGTH=8192`, because the prompt is longer than its usual window.

Tests and benchmark: `pip install -r requirements-dev.txt`, then `python -m unittest discover -s tests` and `python -m schemapilot.evaluate --attacks` or `--llm`. The label `benchmark-llm` on a pull request measures both Qwen models.

## Limits

- The company and its 1,200 trips are generated. A real database has more tables, missing values and unclear names.
- I wrote the questions, the rules and the solved examples, so the examples fit the test questions better than they would for a stranger's questions.
- One run per setup. With 40 questions, a difference of two or three answers can be chance.
- Numbers count as equal when they match to four significant digits.
- A wrong answer looks as confident as a right one. Someone who can read the SQL should check important figures.
- 7B took about 34 seconds per question with the full prompt on a CPU. A GPU or hosted model is needed for real use.
