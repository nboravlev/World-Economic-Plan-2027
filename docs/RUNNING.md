# Running WEM-2027

## Current execution model

WEM-2027 provides a Streamlit interface with two separate modes: a synthetic one-period regional balance demonstration and an empirical population explorer based on UN WPP 2024 projections for 2027. The empirical view does not call the optimizer and is not a full empirical supply-demand balance. The Python package also provides command-line tools for data ingestion.

Python dependencies are declared in `pyproject.toml`. The Docker image installs the `app` and `dev` extras, including Streamlit, Plotly, pytest and Ruff.

## 1. Prepare a server

Install Git, Docker Engine and the Docker Compose plugin using the official instructions for the server Linux distribution. Confirm they are available:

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

Use `main` for normal server deployment. Production code changes should arrive through reviewed pull requests, not direct edits on the server.

## 3. Configure the web endpoint

Create `.env` from `.env.example`. Set `WEM_SERVER_IP` to an IP assigned to a network interface on this server and `WEM_PORT` to the external TCP port to publish (1–65535). Do not commit `.env`; it is excluded by `.gitignore` and `.dockerignore`.

## 4. Build and start the web application

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs -f wem2027
```

Open `http://SERVER_IP:WEM_PORT` in a browser. Stop the application with `docker compose down`. After code or dependency updates, run `docker compose up -d --build`.

## 5. Network security

The Streamlit interface does not currently implement user authentication. Do not expose it to the public internet until you have decided who may access it. At minimum, restrict the selected TCP port in the server firewall to trusted source IP addresses. For broader access, put it behind a reverse proxy with HTTPS and an authentication layer.

## 6. Verify code quality

```bash
docker compose run --rm --no-deps --entrypoint python wem2027 -m pytest
docker compose run --rm --no-deps --entrypoint python wem2027 -m ruff check .
```

## 7. Prepare and import data

Raw source datasets and generated results must not be committed to Git. Keep downloaded source files under `data/raw/` and generated outputs under `data/derived/`; these directories are excluded by `.gitignore` and `.dockerignore`.

Run the WPP importer and reconciliation manifest commands described in [POPULATION_INGESTION.md](POPULATION_INGESTION.md). The importer writes:
- `/app/data/derived/population_2027.csv` — required by the empirical population explorer.
- `/app/data/derived/geography.csv` — optional country/area names and ISO3 crosswalk.
- `/app/data/derived/population_2027_validation.json` — optional reconciliation manifest.

The Streamlit app reads `population_2027.csv` directly from `data/derived/`. In Docker Compose, the project directory is mounted at `/app`, so files created on the host are visible to the app. If the required population CSV is absent or invalid, the empirical mode displays an error and stops; it does not fall back to synthetic data.

Inspect the validation manifest and report the difference between the updated country/area sum and the unrevised World aggregate. Do not alter the published aggregate or suppress the residual.

## 8. Update the project

```bash
cd ~/projects/World-Economic-Plan-2027
git switch main
git pull --ff-only origin main
docker compose build
docker compose up -d
```

Keep `.env`, `data/raw/` and `data/derived/` outside Git. Back up empirical source files and generated validation manifests separately.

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

## 8. Profile imported FAOSTAT food balances

After importing the FAOSTAT Food Balances bulk CSV, generate the coverage and quality report:

```bash
docker compose run --rm wem2027 -m wem2027.food_balance_profile \
  data/derived/food_balances_2010_2024.csv \
  --manifest data/derived/food_balances_2010_2024_manifest.json \
  --output-dir data/derived/food_balance_profile
```

The profiler streams the normalized CSV and writes a JSON report plus CSV summaries for geographies, items, elements, units, flags, years and geography-by-year coverage. It also checks repeated observation IDs, including collisions caused by differing units. It does not modify the source CSV.

See [FOOD_BALANCE_PROFILING.md](FOOD_BALANCE_PROFILING.md) for interpretation rules and limitations.

## 9. Reconcile FAOSTAT geography codes

Download the current official UN M49 overview snapshot:

```bash
mkdir -p data/raw
curl -L 'https://unstats.un.org/unsd/methodology/m49/overview/' \
  -o data/raw/un_m49_overview.html
```

Then reconcile the normalized FAOSTAT geography codes:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_geography \
  data/derived/food_balances_2010_2024.csv \
  data/raw/un_m49_overview.html \
  --output-dir data/derived/food_balance_geography
```

The command creates a code-keyed UN M49 hierarchy, a per-geography FAOSTAT classification, an unmatched-code list and a JSON summary with the source snapshot checksum. It does not join by name or guess the class of unmatched codes. Review the unmatched file before using country/area-only totals. See [FOOD_BALANCE_GEOGRAPHY.md](FOOD_BALANCE_GEOGRAPHY.md).

## Current application limitations

- The synthetic optimizer demonstration covers one product, three fictional regions and one time period.
- The empirical view covers projected population only; it does not yet model production, resources, trade, inventories, labour, prices or shortages.
- No authentication or HTTPS layer is built into the application.
- No automatic third-party data download, backup or synchronization.

## 10. Audit FAOSTAT geography coverage and aggregates

After completing the UN M49 reconciliation in section 9, run the coverage and aggregate consistency audit:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_geography_audit \
  data/derived/food_balances_2010_2024.csv \
  data/derived/food_balance_geography \
  --output-dir data/derived/food_balance_geography_audit
```

The audit reports how many M49 country/areas appear in the FAOSTAT source, their year coverage, unmatched codes, and comparisons between published aggregates and the sum of their M49 member country/area records. It uses SQLite for bounded-memory processing of the multi-million-row source file.

Inspect `faostat_geography_audit.json` first, then the coverage, unmatched and aggregate summary CSVs. Use `faostat_aggregate_comparisons.csv` to investigate differences by item, element, year and source unit. Comparisons are diagnostic only: do not treat every difference as an error or use them to overwrite source values. Review element semantics and member coverage before constructing a physical balance.

See [FOOD_BALANCE_GEOGRAPHY.md](FOOD_BALANCE_GEOGRAPHY.md) for the comparison method and caveats.
