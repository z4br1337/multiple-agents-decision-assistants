# 国内服务器构建时直连 Docker Hub 经常超时，使用 DaoCloud 同步的官方镜像源。
# 若构建器能直接访问 Docker Hub，可改回 python:3.12-slim。
FROM docker.m.daocloud.io/library/python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    || pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

COPY app ./app
COPY frontend ./frontend
COPY knowledge ./knowledge

# 以非 root 用户运行，满足集群「严格」安全性策略
RUN useradd -m -u 1000 appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /app /data

USER 1000

ENV PORT=8000 \
    DB_PATH=/data/cabinet.db \
    KNOWLEDGE_DIR=/app/knowledge

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
