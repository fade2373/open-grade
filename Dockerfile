FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .
RUN useradd -m grader && mkdir /data && chown grader /data
USER grader
VOLUME /data
EXPOSE 8765
CMD ["open-grade", "--host", "0.0.0.0", "--no-open", "--data", "/data"]
