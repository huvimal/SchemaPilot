"""Application SQL boundary, additional to actual PostgreSQL ACL/read-only enforcement."""
import sqlglot
from sqlglot import exp

TABLES={'customers','products','orders','order_items'}
FUNCTIONS={'SUM','COUNT','AVG','MIN','MAX','ROUND','COALESCE','DATE_TRUNC','TIMESTAMP_TRUNC','CAST','AND','OR','NOT'}


def validate(query):
    if not isinstance(query,str) or not query.strip() or len(query)>6000:
        raise ValueError('SQL must contain 1–6000 characters')
    try:
        trees=sqlglot.parse(query,read='postgres')
    except sqlglot.errors.ParseError as exc:
        raise ValueError('SQL parse error') from exc
    if len(trees)!=1 or not isinstance(trees[0],exp.Select):
        raise ValueError('Exactly one SELECT is allowed')
    tree=trees[0]
    if any(isinstance(n,(exp.Subquery,exp.With,exp.Into,exp.Lock,exp.Command,exp.Union,exp.Intersect,exp.Except)) for n in tree.walk()):
        raise ValueError('Nested queries, CTEs, set operations, locks and SELECT INTO are not supported')
    tables=list(tree.find_all(exp.Table))
    if not tables or any(t.db!='sales' or t.name not in TABLES or t.catalog for t in tables):
        raise ValueError('Only four allowlisted sales tables are available')
    for fn in tree.find_all(exp.Func):
        name=fn.name.upper() if isinstance(fn,exp.Anonymous) else fn.sql_name().upper()
        if name not in FUNCTIONS:
            raise ValueError('SQL function is not allowlisted: '+name)
    for cast in tree.find_all(exp.Cast):
        if cast.args['to'].sql().upper() not in {'DATE','TEXT','INT','BIGINT','DOUBLE','DECIMAL'}:
            raise ValueError('Unsupported cast type')
    return tree.sql(dialect='postgres')
