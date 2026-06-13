FROM python:3.11-slim

WORKDIR /app

# Install git and system deps needed for building tree-sitter or similar native modules
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

# We use the pip option directly in requirements.txt or passing it here to get the CUDA build
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Reports dir
RUN mkdir -p /app/reports

CMD ["python", "main.py"]
