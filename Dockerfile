FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY routemind ./routemind
COPY web ./web
COPY results/*.json ./results/
RUN pip install --no-cache-dir fastapi uvicorn && useradd -m appuser
USER appuser
ENV PORT=8080
EXPOSE 8080
CMD ["sh","-c","exec uvicorn routemind.demo:app --host 0.0.0.0 --port ${PORT}"]
