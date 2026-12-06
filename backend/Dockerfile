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
# scikit-learn, joblib). The constraints pin the numeric stack to uv.lock, as CI tests it and the
# pipeline image trains the model with it; scikit-learn stays 1.7.0 because the backend refuses a
# model saved with another version.
COPY requirements.txt ./requirements.txt
COPY backend/requirements.txt ./backend/requirements.txt
COPY docker/requirements/backend-constraints.txt ./backend-constraints.txt
RUN python -m pip install -r requirements.txt -c backend-constraints.txt \
 && python -m pip install -r backend/requirements.txt -c backend-constraints.txt

# backend/config.py reads YEAR_START, YEAR_END from assets/config.py; nothing else of assets/ is used.
COPY assets/__init__.py assets/config.py ./assets/
COPY backend ./backend

EXPOSE 8000
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
