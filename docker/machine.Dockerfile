FROM python:3.12-slim

RUN pip install --no-cache-dir 'python-docx>=1.1,<2' \
    && useradd --uid 1000 --create-home pitstop

USER 1000:1000
WORKDIR /machine
