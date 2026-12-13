FROM python:3.12-slim
RUN pip install --no-cache-dir paho-mqtt==2.1.0 tzdata==2025.2
COPY elinter_local.py logger_wire.py measurements.py /app/
USER 65534:65534
CMD ["python3", "-u", "/app/elinter_local.py"]
