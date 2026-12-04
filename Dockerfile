FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-writer libreoffice-impress libreoffice-calc fonts-noto-cjk ffmpeg && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py crm_service_mcp.py manage.py version.json ./
COPY aoi ./aoi
COPY requirements ./requirements
COPY examples ./examples
COPY schemas ./schemas
COPY static ./static
ENV HOST=0.0.0.0 PORT=8765 AOI_DATA=/app/data DB_ENGINE=mysql
EXPOSE 8765
CMD ["python","app.py","--no-browser"]
