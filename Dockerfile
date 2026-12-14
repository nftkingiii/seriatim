# One container: HydraDB's graph-node on loopback, the Seriatim app on $PORT.
FROM ghcr.io/hydra-db/hydradb:0.5.0
USER root
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates git && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python UV_LINK_MODE=copy PATH=/app/.venv/bin:$PATH
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY seriatim seriatim
RUN uv sync --no-dev --python 3.12
COPY web web
COPY benchmark benchmark
COPY deploy/serve.sh deploy/serve.sh
# Graph store snapshot, corpus, window vectors, article index, split and results: built by `make eval`,
# packed by deploy/pack.sh and published as a release asset, so the image never needs an API key to build.
ARG SNAPSHOT_URL
RUN curl -fsSL "$SNAPSHOT_URL" | tar xz -C /app
# results/ from the repo wins over any copy inside the snapshot
COPY results results
RUN chown -R 10001:10001 /app
RUN python -c "from seriatim.embed import model; model()"
USER 10001
ENTRYPOINT ["bash", "deploy/serve.sh"]
CMD []
