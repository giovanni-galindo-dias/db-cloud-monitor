FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Inicializa o banco na primeira execução
RUN python scripts/setup_db.py && python scripts/seed_data.py

EXPOSE 8080
ENV PORT=8080

CMD ["python", "src/api/main.py"]
