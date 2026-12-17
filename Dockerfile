FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
ARG INSTALL_EXTRAS=none
RUN if [ "$INSTALL_EXTRAS" = "all" ]; then pip install --no-cache-dir ".[all]"; else pip install --no-cache-dir .; fi \
    && useradd --system --uid 10001 app && mkdir -p /app/data && chown app:app /app/data
COPY --chmod=0444 persona.txt ./persona.txt
USER app
CMD ["botmenagerie", "run"]
