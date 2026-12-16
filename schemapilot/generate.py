"""Turn a Vietnamese question into SQL: schema, business rules, similar solved examples, and repair."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from sklearn.feature_extraction.text import TfidfVectorizer

from .database import QueryError, execute
from .guard import Rejected, check

DATA = Path(__file__).resolve().parent.parent / "data" / "questions.json"
RULES = """- Doanh thu = tổng price của các chuyến có status = 'delivered'.
- Chi phí của chuyến = tổng expenses.amount. Lợi nhuận = doanh thu trừ chi phí, chỉ tính chuyến 'delivered'.
- Công nợ = price của chuyến 'delivered' trừ tổng payments.amount của chuyến đó.
- Giao trễ = arrived_at > promised_at. Giao đúng hạn = arrived_at <= promised_at.
- Lọc tháng và năm theo departed_at.
- expenses và payments có nhiều dòng cho một chuyến. Phải cộng gộp theo trip_id trước khi nối với trips, nếu không price bị nhân lên."""
SYSTEM = """Bạn viết PostgreSQL cho công ty vận tải. Trả về đúng một câu SELECT trong khối ```sql, không giải thích.
Chỉ dùng các bảng sau, luôn ghi kèm schema fleet.

{schema}"""


class ModelError(RuntimeError):
    """Safe to show: no key and no raw response."""


class LLM:
    """Any OpenAI-compatible endpoint: Groq, OpenAI, or a local Ollama server."""

    def __init__(self, model: str, base_url: str, key: str = "none", timeout: float = 60, opener=urlopen):
        self.model, self.url = model, base_url.rstrip("/") + "/chat/completions"
        self.key, self.timeout, self.opener = key, timeout, opener

    def __call__(self, messages: list[dict]) -> str:
        request = Request(self.url, data=json.dumps({"model": self.model, "temperature": 0, "messages": messages}).encode(), headers={
            "Authorization": f"Bearer {self.key}", "Content-Type": "application/json", "User-Agent": "SchemaPilot/1.0"})
        try:
            with self.opener(request, timeout=self.timeout) as response:
                return str(json.load(response)["choices"][0]["message"]["content"] or "")
        except HTTPError as error:
            status = error.code
            error.close()
            raise ModelError(f"Mô hình trả về HTTP {status}") from None
        except (URLError, TimeoutError):
            raise ModelError("Không kết nối được mô hình") from None
        except (ValueError, KeyError, IndexError, TypeError):
            raise ModelError("Phản hồi của mô hình sai định dạng") from None


def from_environment() -> LLM | None:
    model = os.environ.get("LLM_MODEL", "").strip()
    return LLM(model, os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1"), os.environ.get("LLM_API_KEY", "none")) if model else None


def questions(split: str | None = None) -> list[dict]:
    return [q for q in json.loads(DATA.read_text(encoding="utf-8")) if split in (None, q["split"])]


class Examples:
    """Solved questions, found by character overlap. Only the dev split is ever shown to a model."""

    def __init__(self, pool: list[dict] | None = None):
        self.pool = questions("dev") if pool is None else pool
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform(q["question"] for q in self.pool)

    def nearest(self, question: str, k: int = 3) -> list[tuple[float, dict]]:
        scores = (self.matrix @ self.vectorizer.transform([question]).T).toarray().ravel()
        return [(float(scores[i]), self.pool[i]) for i in scores.argsort()[::-1][:k]]


def extract_sql(text: str) -> str:
    blocks = re.findall(r"```(?:sql|postgresql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if blocks:
        return blocks[0].strip()
    start = re.search(r"\b(?:WITH|SELECT)\b", text, re.IGNORECASE)
    return text[start.start():].strip() if start else text.strip()


@dataclass
class Result:
    sql: str = ""
    columns: list[str] = field(default_factory=list)
    rows: list[tuple] = field(default_factory=list)
    error: str | None = None
    attempts: list[dict] = field(default_factory=list)


def ask(question: str, llm, schema: str, *, rules: bool = True, examples: Examples | None = None, repairs: int = 2) -> Result:
    """Generate, check and run. Errors go back to the model at most `repairs` times."""
    system = SYSTEM.format(schema=schema) + (f"\n\nQuy tắc nghiệp vụ:\n{RULES}" if rules else "")
    messages = [{"role": "system", "content": system}]
    for _, example in reversed(examples.nearest(question) if examples else []):
        messages += [{"role": "user", "content": example["question"]}, {"role": "assistant", "content": f"```sql\n{example['sql']}\n```"}]
    messages.append({"role": "user", "content": question})
    result = Result()
    for _ in range(repairs + 1):
        reply = llm(messages)
        sql = extract_sql(reply)
        try:
            result.sql = check(sql)
            result.columns, result.rows = execute(result.sql)
            result.error = None
            result.attempts.append({"sql": result.sql, "error": None})
            return result
        except (Rejected, QueryError) as error:
            result.sql, result.error = sql, str(error)
            result.attempts.append({"sql": sql, "error": str(error)})
            messages += [{"role": "assistant", "content": reply}, {"role": "user", "content": f"Câu SQL bị lỗi: {error}. Hãy sửa và trả lại một câu SELECT đầy đủ."}]
    return result
