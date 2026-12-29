FROM python:3.13-alpine
RUN pip install --no-cache-dir PyYAML==6.0.2 Jinja2==3.1.6 websocket-client==1.9.0
WORKDIR /app
COPY app.py renderer.py support.py storage.py wizard.py template.yaml config.yaml ./
EXPOSE 8099
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
CMD ["python3", "/app/app.py"]
