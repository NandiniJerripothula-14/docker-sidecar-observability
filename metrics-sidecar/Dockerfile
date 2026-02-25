FROM python:3.11-slim

WORKDIR /app
COPY sidecar.py /app/sidecar.py

ENV PYTHONUNBUFFERED=1
EXPOSE 9100

CMD ["python", "/app/sidecar.py"]
