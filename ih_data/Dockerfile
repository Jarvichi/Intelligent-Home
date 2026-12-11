ARG BUILD_FROM=python:3.12-slim
FROM ${BUILD_FROM}
# standard library, plus psnawp for the games topic (lazy import: only used when /data/games/psn is asked); NOT build-tested here.
RUN pip install --no-cache-dir psnawp==2.2.0
COPY app /app
COPY run.sh /run.sh
RUN chmod +x /run.sh
CMD ["/run.sh"]
