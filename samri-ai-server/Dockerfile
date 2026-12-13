# The AI Samri server. Builds anywhere Docker runs (Google Cloud Run, Hugging Face Spaces, Render, a VPS, your own computer).
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py poems.json ./
ENV PORT=7860
EXPOSE 7860
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT}"]
