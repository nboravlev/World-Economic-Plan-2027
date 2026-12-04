# Running WEM-2027

## Current execution model

WEM-2027 provides a Streamlit web interface for exploring the first one-period
regional physical-balance prototype. The interface currently uses an explicitly
synthetic demonstration dataset; it is not an empirical estimate of the world
economy. The Python package also provides command-line tools for data ingestion.

Python dependencies are declared in `pyproject.toml`. The Docker image installs
the `app` and `dev` extras, including Streamlit, Plotly, pytest and Ruff.

## 1. Prepare a server

Install Git, Docker Engine and the Docker Compose plugin using the official
instructions for the server's Linux distribution. Confirm they are available:

```bash
git --version
docker --version
docker compose version
```

The account running the project must be allowed to use Docker. On a typical Linux
installation this means membership in the `docker` group, or running Docker
commands through `sudo`. Membership in that group effectively grants root-level
privileges; grant it only to trusted administrators.

## 2. Clone the repository

```bash
mkdir -p ~/projects
cd ~/projects
git clone https://github.com/nboravlev/World-Economic-Plan-2027.git
cd World-Economic-Plan-2027
```

Use `main` for normal server deployment. Production code changes should arrive
through reviewed pull requests, not direct edits on the server.

## 3. Configure the web endpoint

Create the local environment file:

```bash
cp .env.example .env
nano .env
```

Set the variables:

- `WEM_SERVER_IP`: an IP address assigned to a network interface on this server.
- `WEM_PORT`: the external TCP port to publish; valid range is 1–65535.

Example:

```dotenv
WEM_SERVER_IP=203.0.113.10
WEM_PORT=8501
```

Replace the example address with the server's actual interface address. Do not
commit `.env`; it is excluded by `.gitignore` and `.dockerignore`. Docker
Compose reads this file for variable interpolation automatically.

The container listens on port 8501. The host port is configurable through
`WEM_PORT`. Container ports and host ports must both be valid TCP ports
(1–65535).

If the server's public IP is provided by an external NAT and is not assigned
directly to a local interface, bind to the appropriate local interface or
`0.0.0.0` and restrict access with the firewall/reverse proxy instead.

## 4. Build and start the web application

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs -f wem2027
```

Open `http://SERVER_IP:WEM_PORT` in a browser. Substitute the actual values
from `.env`.

Stop the application:

```bash
docker compose down
```

After a code or dependency update, rebuild and recreate the service:

```bash
docker compose up -d --build
```

The `restart: unless-stopped` policy restarts the container after a Docker
daemon/server restart unless it was explicitly stopped.

## 5. Network security

The Streamlit interface does not currently implement user authentication.
Do not expose it to the public internet until you have decided who may access
it. At minimum, restrict the selected TCP port in the server firewall to trusted
source IP addresses. For broader access, put it behind a reverse proxy with
HTTPS and an authentication layer. Do not treat an obscure port as access
control.

## 6. Verify code quality

The same image can run the test suite and Ruff:

```bash
docker compose run --rm --no-deps --entrypoint python wem2027 -m pytest
docker compose run --rm --no-deps --entrypoint python wem2027 -m ruff check .
```

## 7. Prepare and import data

Raw source datasets and generated results must not be committed to Git:

```bash
mkdir -p data/raw data/derived
```

Keep downloaded source files under `data/raw/` and generated outputs under
`data/derived/`. These directories are excluded by `.gitignore` and
`.dockerignore`. Back them up separately if they contain important data.

Download the official WPP base CSV.GZ and interim-update ZIP. Extract the CSV
member `WPP2024_Demographic_Indicators_Medium_Update.csv` into `data/raw/`.
The update archive corrects Togo; the importer applies it as a replacement
overlay and does not add a duplicate geography. See
[POPULATION_INGESTION.md](POPULATION_INGESTION.md) for source and reconciliation
details.

Run the importer:

```bash
docker compose run --rm --no-deps --entrypoint python wem2027 \
  -m wem2027.population \
  /app/data/raw/WPP2024_Demographic_Indicators_Medium.csv.gz \
  --update-file /app/data/raw/WPP2024_Demographic_Indicators_Medium_Update.csv \
  --geography-output /app/data/derived/geography.csv \
  --observations-output /app/data/derived/population_2027.csv \
  --year 2027
```

Generate the reconciliation manifest from the same pair of source files:

```bash
docker compose run --rm --no-deps --entrypoint python wem2027 \
  -m wem2027.population_validation \
  /app/data/raw/WPP2024_Demographic_Indicators_Medium.csv.gz \
  --update-file /app/data/raw/WPP2024_Demographic_Indicators_Medium_Update.csv \
  --output /app/data/derived/population_2027_validation.json \
  --year 2027
```

Inspect the manifest and investigate the difference between the updated
country/area sum and the unrevised World aggregate. This residual is expected
to reflect the official Togo correction; it is not a reason to alter the
published aggregate or suppress the difference.

## 8. Update the project

After a pull request has been merged into `main`:

```bash
cd ~/projects/World-Economic-Plan-2027
git switch main
git pull --ff-only origin main
docker compose build
docker compose up -d
```

Keep the server's `.env`, `data/raw/` and `data/derived/` outside Git. Back
up empirical source files and generated validation manifests separately.

## 9. Local development without Docker (optional)

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[app,dev]"
python -m pytest
python -m ruff check .
streamlit run app.py
```

On Windows PowerShell, activate with `.venv\\Scripts\\Activate.ps1`.

## Current application limitations

- The web interface currently demonstrates the model with synthetic data only.
- It covers one product, three fictional regions and one time period.
- No validated global population, food, water or energy baseline is connected to
  the optimizer yet.
- No inventories, route capacities, losses, input-output production chains,
  labour/skills model, household distribution, authentication or HTTPS layer.
- No automatic third-party data download, backup or synchronization.
