FROM python:3.12-slim

# Компиляторы/интерпретаторы для песочницы
RUN apt-get update && apt-get install -y --no-install-recommends \
        nodejs npm default-jdk-headless g++ golang php-cli \
    && rm -rf /var/lib/apt/lists/* \
    && npm install -g typescript

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn
COPY . .

# Код пользователей выполняется не от root
RUN useradd -m codigo && mkdir -p /app/instance && chown -R codigo /app/instance
USER codigo

ENV HOST=0.0.0.0 PORT=5000 COOKIE_SECURE=0
EXPOSE 5000
CMD ["python", "app.py"]
