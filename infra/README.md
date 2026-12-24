# Infrastructure

Portable infrastructure definitions for local containers, Kubernetes and cloud deployments. Keep credentials and deployment-specific secrets outside Git.

## Local Neo4j

`local/compose.yaml` runs Neo4j 5.26 Community bound to `127.0.0.1` only. Compose reads the password from `local/.env`, which Git ignores; `local/.env.example` shows the one variable it needs. To create it with a random password:

```bash
cd infra/local
umask 077
printf 'NEO4J_PASSWORD=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')" > .env
```

Start it, then run the integration tests against it from the repository root:

```bash
docker compose -f infra/local/compose.yaml up -d --wait
set -a; . infra/local/.env; set +a
NEO4J_URI=bolt://localhost:7687 uv run --all-packages pytest tests/integration -m neo4j -v
```

The tests load a small synthetic fixture namespaced `Pytest*`/`pytest-*` and delete only those nodes afterwards. `docker compose -f infra/local/compose.yaml down` stops the container and keeps the `neo4j-data` volume; adding `-v` deletes the volume.

Docker Engine can run directly inside WSL2 Ubuntu (systemd enabled) without Docker Desktop; follow Docker's apt instructions for Ubuntu and add your user to the `docker` group. Neo4j itself needs nothing else: the same tests also pass against a Neo4j 5.26 Community tarball started on the default ports.
