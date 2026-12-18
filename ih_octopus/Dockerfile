FROM python:3.12-slim
# Standard library only: no packages to install.
COPY app /app
COPY run.sh /run.sh
RUN chmod +x /run.sh
CMD ["/run.sh"]
