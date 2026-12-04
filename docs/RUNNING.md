# Running WEM-2027

## Current execution model

WEM-2027 is currently a Python modelling package with tests and command-line data-ingestion tools. It is **not yet a web application or a continuously running server**. Docker is therefore configured as a one-shot command container: run a command, collect its exit code and output, then let the container stop. Do not use `docker compose up -d` for the current version.

The project requires Python 3.11 or newer. Dependencies are declared in `pyproject.toml`, which is the single source of truth. A separate `requirements.txt` is intentionally not maintained because it would duplicate dependency declarations and could drift out of sync.

## 1. Prepare a server

Install Git, Docker Engine and the Docker Compose plugin using the official instructions for the server's Linux distribution. Confirm they are available:

```bash
git --version
docker --version
docker compose version
```

The account running the project must be allowed to use Docker. On a typical Linux installation this means membership in the `docker` group, or running Docker commands through `sudo`. Membership in that group effectively grants root-level privileges; grant it only to trusted administrators.

## 2. Clone the repository

```bash
mkdir -p ~/projects
cd ~/projects
git clone https://github.com/nboravlev/World-Economic-Plan-2027.git
cd World-Economic-Plan-2027
```

For normal server use, work from `main`. Do not edit production code directly on the server; changes should arrive through reviewed pull requests.

## 3. Build the Docker image

```bash
docker compose build
```

The image uses Python 3.11 and installs the project plus development tools (`pytest` and `ruff`) from `pyproject.toml`. The source tree is mounted into the container, so the checkout on the server is the code being executed.

## 4. Verify the installation

Run tests:

```bash
docker compose run --rm wem2027 -m pytest
```

Run Ruff:

```bash
docker compose run --rm wem2027 -m ruff check .
```

A successful command exits with code 0. The `--rm` option removes the temporary container after execution; the built image remains available.

## 5. Prepare data directories

Raw source datasets and generated results must not be committed to Git:

```bash
mkdir -p data/raw data/derived
```

Keep downloaded source files under `data/raw/` and generated outputs under `data/derived/`. These directories are excluded by `.gitignore` and `.dockerignore`. Back them up separately if they contain important data.

## 6. Run the UN WPP population importer

Download the selected official UN WPP CSV or CSV.GZ file and place it in `data/raw/`. Check the release and the Togo interim-update note in [POPULATION_INGESTION.md](POPULATION_INGESTION.md) before treating the country/area reconciliation as validated.

Example (replace the input filename with the exact downloaded filename):

```bash
docker compose run --rm wem2027 \
  -m wem2027.population \
  /app/data/raw/WPP2024_Demographic_Indicators_Medium.csv.gz \
  --geography-output /app/data/derived/geography.csv \
  --observations-output /app/data/derived/population_2027.csv \
  --year 2027
```

Generate the reconciliation manifest from the **same source file**:

```bash
docker compose run --rm wem2027 \
  -m wem2027.population_validation \
  /app/data/raw/WPP2024_Demographic_Indicators_Medium.csv.gz \
  --output /app/data/derived/population_2027_validation.json \
  --year 2027
```

Inspect the manifest and investigate any non-zero difference. The existence of output files alone does not mean that the empirical baseline has passed validation.

## 7. Update the project

After a pull request has been merged into `main`:

```bash
cd ~/projects/World-Economic-Plan-2027
git switch main
git pull --ff-only origin main
docker compose build
docker compose run --rm wem2027 -m pytest
```

Rebuild the image after code or dependency changes. A data-only change does not normally require rebuilding the image.

## 8. Local development without Docker (optional)

For local development, a virtual environment is supported:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pytest
python -m ruff check .
```

On Windows PowerShell, activate with `.venv\\Scripts\\Activate.ps1`.

## What Docker does not provide yet

- No HTTP API, web server, background worker or scheduled jobs.
- No Streamlit application entry point yet (optional UI dependencies are not installed in the current image).
- No automatic download of third-party datasets.
- No automatic backup or synchronization of `data/raw/` and `data/derived/`.

Add these when the corresponding application components and operational requirements are implemented.
