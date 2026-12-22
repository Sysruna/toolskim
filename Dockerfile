FROM python:3.12-slim
RUN useradd -r -u 10001 -m appuser
WORKDIR /app
COPY toolskim ./toolskim
COPY manifest ./manifest
COPY schemas ./schemas
USER appuser
EXPOSE 8795
CMD ["python3", "-m", "toolskim.cli", "serve", "--host", "0.0.0.0", "--port", "8795"]
