from functools import lru_cache
from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,ConfigDict,Field

app=FastAPI(title='SchemaPilot — local read-only analytics')


class Question(BaseModel):
    model_config=ConfigDict(extra='forbid')
    question:str=Field(min_length=1,max_length=500)


class ReviewedSQL(BaseModel):
    model_config=ConfigDict(extra='forbid')
    sql:str=Field(min_length=1,max_length=6000)
    row_limit:int=Field(default=50,ge=1,le=100)


@lru_cache(maxsize=1)
def planner():
    from planner import Planner
    return Planner()


@app.post('/propose')
def propose(request:Question):
    try:
        return planner().propose(request.question)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None


@app.post('/execute')
def execute(request:ReviewedSQL):
    try:
        from database import execute as run
        return run(request.sql,request.row_limit)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    except Exception:
        raise HTTPException(400,'Database rejected or timed out the query') from None


@app.get('/health')
def health():
    from database import connect
    try:
        with connect() as conn:
            user,readonly=conn.execute('SELECT current_user,current_setting(%s)',('transaction_read_only',)).fetchone()
        return {'ready':readonly=='on','database_user':user,'transaction_read_only':readonly}
    except Exception:
        raise HTTPException(503,'Dedicated database is not ready') from None
