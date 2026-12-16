"""What the app and the API share: ask the model if there is one, otherwise use solved questions."""
from __future__ import annotations

from .database import describe, execute
from .generate import Examples, Result, ask, from_environment
from .guard import check

# Without a model, a question must be this close to a solved one before its SQL is reused.
CLOSE_ENOUGH = 0.6


class Service:
    def __init__(self, llm=None):
        self.llm = llm or from_environment()
        self.schema, self.examples = describe(), Examples()

    def answer(self, question: str) -> dict:
        question = " ".join(question.split())
        if self.llm:
            return self._view(question, "model", ask(question, self.llm, self.schema, examples=self.examples))
        nearest = self.examples.nearest(question)
        score, best = nearest[0]
        if score < CLOSE_ENOUGH:
            return {"question": question, "mode": "no_match", "sql": None, "columns": [], "rows": [], "error": None,
                    "suggestions": [e["question"] for _, e in nearest]}
        sql = check(best["sql"])
        columns, rows = execute(sql)
        return self._view(question, "solved_question", Result(sql, columns, rows)) | {"matched_question": best["question"]}

    @staticmethod
    def _view(question: str, mode: str, result: Result) -> dict:
        return {"question": question, "mode": mode, "sql": result.sql, "columns": result.columns, "rows": [list(r) for r in result.rows],
                "error": result.error, "repairs": max(0, len(result.attempts) - 1)}
