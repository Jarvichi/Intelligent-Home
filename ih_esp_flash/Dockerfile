ARG BUILD_FROM=python:3.12-slim
FROM ${BUILD_FROM}
# esptool is the only dependency; NOT build-tested here (needs network at build time).
RUN pip install --no-cache-dir "esptool==4.8.1"
COPY app /app
COPY run.sh /run.sh
RUN chmod +x /run.sh
CMD ["/run.sh"]
