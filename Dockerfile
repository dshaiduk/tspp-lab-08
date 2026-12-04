FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV BIND_ALL=1 PORT=8088
EXPOSE 8088
CMD ["python", "server.py"]
