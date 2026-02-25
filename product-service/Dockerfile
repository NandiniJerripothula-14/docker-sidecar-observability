FROM python:3.11-slim

WORKDIR /app
COPY app.py /app/app.py

ENV PYTHONUNBUFFERED=1
EXPOSE 3002

CMD ["python", "/app/app.py"]
