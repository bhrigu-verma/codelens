FROM python:3.11-slim

WORKDIR /app

# System deps for tree-sitter, git
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps first (layer cache)
COPY pyproject.toml .
RUN pip install --no-cache-dir ".[all]" 2>/dev/null || true
# Fallback: install from pyproject.toml via pip
COPY . .
RUN pip install --no-cache-dir -e "." || pip install --no-cache-dir -r requirements.txt 2>/dev/null || true

# Pre-download HuggingFace embedding model
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('nomic-ai/nomic-embed-text-v1.5')" 2>/dev/null || true

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
