# Imagem da aplicação (Gradio + notebook + scripts). O LLM roda no serviço "ollama" do docker-compose.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface GRADIO_SERVER_NAME=0.0.0.0 GRADIO_ANALYTICS_ENABLED=False

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libatomic1 curl tesseract-ocr tesseract-ocr-por \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# torch CPU primeiro (camada grande e estável), depois o resto
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Opcional: embutir o modelo de embeddings na imagem (funciona offline depois)
ARG PRELOAD_EMB=0
RUN if [ "$PRELOAD_EMB" = "1" ]; then python -c "from sentence_transformers import SentenceTransformer as S; S('intfloat/multilingual-e5-small')"; fi

# (tesseract-ocr-por: OCR em português dos PDFs escaneados; OCR_PDF=false desliga)
# Opcional: Firefox headless para fontes com navegador = true (Portal IN do INSS). ~300 MB a mais na imagem.
#   docker compose build --build-arg NAVEGADOR=1 app
ARG NAVEGADOR=0
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
RUN if [ "$NAVEGADOR" = "1" ]; then python -m playwright install --with-deps firefox; fi

EXPOSE 7860 8888
HEALTHCHECK CMD curl -fs http://localhost:7860/ || exit 1
CMD ["python", "app/gradio_app.py"]
