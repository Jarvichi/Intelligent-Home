ARG BUILD_FROM=python:3.12-slim
FROM ${BUILD_FROM}
ENV IH_VEHICLE_KIND=volkswagen
COPY app /app
CMD ["python3", "-u", "/app/main.py"]
