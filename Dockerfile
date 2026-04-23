FROM python:3.11-slim

WORKDIR /app

# System deps required by PyMuPDF
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Ensure local upload dirs exist (used when GCS_BUCKET is not set)
RUN mkdir -p uploads/images uploads/pdfs static data

EXPOSE 8080

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
