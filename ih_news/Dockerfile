ARG BUILD_FROM=python:3.12-slim
FROM ${BUILD_FROM}
# Pillow 11.0.0 (decode and resize the news pictures; binary wheels for aarch64 and amd64, no compiler needed). NOT build-tested here.
# The dithering and the PNG writer are plain Python, so only decoding needs Pillow. Without it stories are kept without pictures.
RUN pip install --no-cache-dir Pillow==11.0.0
COPY app /app
COPY run.sh /run.sh
RUN chmod +x /run.sh
CMD ["/run.sh"]
