FROM python:3.13-slim
RUN pip install --no-cache-dir google-adk==2.14.0 pypdf==6.16.2 reportlab==4.4.9
WORKDIR /opt/code
COPY research/__init__.py research/__init__.py
COPY research/harness2_adk2/__init__.py research/harness2_adk2/common.py /opt/code/research/harness2_adk2/
COPY research/harness2_adk2/live/__init__.py research/harness2_adk2/live/contracts.py research/harness2_adk2/live/budget.py research/harness2_adk2/live/model.py research/harness2_adk2/live/worker.py /opt/code/research/harness2_adk2/live/
ENV PYTHONDONTWRITEBYTECODE=1
USER 65534:65534
ENTRYPOINT ["python", "-m", "research.harness2_adk2.live.worker"]
