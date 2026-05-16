# Drug Intelligence Agent — Streamlit + LangGraph 服务镜像
# 基础镜像选用 slim 版本以减小体积；sentence-transformers 在首次运行时会下载模型
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

# 系统依赖：lxml / chromadb 编译需要 build-essential，curl 用于健康检查
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
        git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先复制 requirements 单独装，利用 Docker 层缓存
COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

# 复制项目代码
COPY . .

# 数据目录：缓存 / 向量库 / 检查点 / 预训练产物
RUN mkdir -p data/cache data/chroma_db data/checkpoints data/pretrain data/traces

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -fsS http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "app.py"]
