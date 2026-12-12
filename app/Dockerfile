FROM python:3.12-alpine
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY server.py index.html ./
USER 65534:65534
CMD ["python", "server.py"]
