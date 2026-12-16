"""HTTP API: uvicorn api:app --host 127.0.0.1 --port 8521"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from schemapilot import __version__
from schemapilot.database import QueryError
from schemapilot.generate import ModelError
from schemapilot.service import Service


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500, pattern=r"\S")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.service = Service()
    yield


app = FastAPI(title="SchemaPilot", version=__version__, lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "model": bool(app.state.service.llm)}


@app.get("/schema")
def schema():
    return {"schema": app.state.service.schema}


@app.post("/ask")
def ask(body: Question):
    """Always returns the SQL that ran, so the caller can check how the number was made."""
    try:
        return app.state.service.answer(body.question)
    except ModelError as error:
        raise HTTPException(502, str(error)) from None
    except QueryError as error:
        raise HTTPException(503, str(error)) from None
