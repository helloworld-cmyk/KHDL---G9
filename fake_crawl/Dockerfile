FROM python:3.11-slim
WORKDIR /app
COPY fake_crawl /app/fake_crawl
COPY traffic_crawl /app/traffic_crawl
ENV PYTHONUNBUFFERED=1
EXPOSE 8765
CMD ["python", "-m", "fake_crawl", "serve", "--host", "0.0.0.0", "--datasets", "/datasets"]
