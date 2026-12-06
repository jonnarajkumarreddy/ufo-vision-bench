FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Default: full offline demo (synthetic set + baseline models, no API keys needed)
CMD ["bash", "run_all.sh"]
