FROM python:3.12-slim
# stdlib only: talks to the tree over its local API.
COPY app /app
COPY run.sh /run.sh
RUN chmod +x /run.sh
CMD ["/run.sh"]
