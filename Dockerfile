FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY growthops growthops
COPY config/faq.example.json config/
RUN useradd -m app && mkdir data && chown app data
USER app
CMD ["uvicorn", "growthops.main:app", "--host", "0.0.0.0", "--port", "8000"]
