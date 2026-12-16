FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY schemapilot ./schemapilot
COPY data ./data
COPY api.py app.py ./
RUN useradd --create-home app
USER app
EXPOSE 8521
CMD ["sh", "-c", "python -m schemapilot.database && exec uvicorn api:app --host 0.0.0.0 --port 8521"]
