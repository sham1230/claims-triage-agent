FROM python:3.14-slim

WORKDIR /srv
RUN useradd --create-home triage && mkdir saved && chown triage /srv saved
USER triage

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

COPY app app
COPY data data
# Needs the two policy PDFs in data/policies. Also downloads the search model.
RUN python -m app.rag

COPY ui ui
COPY .streamlit .streamlit

# Mount a volume on /srv/saved to keep claims when the container is replaced.
ENV TRIAGE_DB=/srv/saved/claims.sqlite
EXPOSE 8000 8501
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0"]
