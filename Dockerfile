ARG PYTHON_IMAGE=python:3.10-slim
FROM ${PYTHON_IMAGE}
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
WORKDIR /app
COPY service/official/evoontology/ ./official/evoontology/
COPY service/official/LICENSE ./official/LICENSE
COPY service/vendor/ ./vendor/
COPY service/ui/ ./ui/
COPY service/gateway.py service/check.py service/replay.py service/container_start.py ./
RUN mkdir -p /data && chown 10001:10001 /data && chmod 0700 /data
USER 10001:10001
RUN python -B check.py
EXPOSE 8765
VOLUME ["/data"]
HEALTHCHECK --interval=20s --timeout=5s --start-period=5s --retries=3 CMD ["python","-B","-c","import http.client; c=http.client.HTTPConnection('127.0.0.1',8765,timeout=3); c.request('GET','/healthz'); raise SystemExit(c.getresponse().status != 200)"]
CMD ["python", "-B", "container_start.py"]
