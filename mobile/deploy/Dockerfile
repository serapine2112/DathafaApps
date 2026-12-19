FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATHAFA_DATA_DIR=/data DATHAFA_BIND=0.0.0.0 PORT=8080
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir -p /data && chown 10001:10001 /data
COPY flock.py proofs.py excelreport.py evidence.py ./
COPY mobile/ mobile/
USER 10001:10001
EXPOSE 8080
CMD ["python","mobile/teamserver.py","serve"]
