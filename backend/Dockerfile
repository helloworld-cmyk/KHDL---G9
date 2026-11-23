# Backend FastAPI. Build from the repository root:
#   docker build -f backend/Dockerfile -t khdl-backend .
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TEAM7_CACHE_DIR=/app/cache

WORKDIR /app

# Root requirements first, then the backend's own file (it does not repeat pandas, geopandas,
# scikit-learn, joblib). scikit-learn stays 1.7.0: the backend refuses a model saved with another
# version, and outputs/ml/model_pipeline.joblib is saved with 1.7.0.
COPY requirements.txt ./requirements.txt
COPY backend/requirements.txt ./backend/requirements.txt
RUN python -m pip install -r requirements.txt "scikit-learn==1.7.0" \
 && python -m pip install -r backend/requirements.txt

# backend/config.py reads YEAR_START, YEAR_END from assets/config.py; nothing else of assets/ is used.
COPY assets/__init__.py assets/config.py ./assets/
COPY backend ./backend

EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
