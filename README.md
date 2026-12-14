# Weather-Aware Truck Routing

Compare alternative truck routes by the weather forecast **at the time the truck
will actually be at each point**, and get a safety-first recommendation.

Maintainer: [ari2612sarkar](https://github.com/ari2612sarkar)

---

## 1. Project overview

A dispatcher enters an origin, a destination, a departure date and time, and the
truck's load weight. The application:

1. geocodes both places and asks a real routing engine for up to three
   alternative truck routes;
2. places weather checkpoints every 10, 25 or 50 road miles along each route;
3. estimates when the truck reaches every checkpoint;
4. fetches the hourly forecast for that place **at that arrival time**;
5. classifies wind, rain and snow, applies the load-weight wind rules, and
   adds up how many miles of each route fall in each risk level;
6. recommends the safest route and explains why;
7. shows the routes, risk-coloured checkpoints and a corridor weather heatmap
   on an interactive map, with a 0–48 hour forecast slider.

The application only shows what the providers return. It never invents
routes, weather or a recommendation. When data is missing, it says so and
shows the risk as **Unknown**, never as Low.

## 2. Main features

- Trip form with validation: origin/destination (place name, address or `lat, lon`),
  departure in a chosen IANA timezone, load weight (1–100,000 lb), and a
  checkpoint interval of 10, 25 or 50 mi.
- Up to three **genuine** route alternatives from Valhalla's `truck` profile.
  If the provider returns fewer, the UI says how many came back.
- Checkpoints placed on the actual road geometry, with an ETA at each one.
- Hourly forecast matched to each checkpoint's ETA (Open-Meteo).
- Exact assessment thresholds for wind, rain and snow, plus the load rules.
- Distance-weighted risk miles per route and a lexicographic, safety-first
  ranking, with plain-language reasons ("Route B has fewer High miles…").
- Interactive Leaflet map:
  - all routes, with the selected one highlighted;
  - risk-coloured checkpoints with a details panel showing distance, ETA, the
    forecast hour used, wind, rain, snow, weather-only risk, load-adjusted risk
    and data availability;
  - start and end markers.
- Corridor heatmap (risk, wind, rain or snow) with a 0–48 h slider. Hour *h* is
  departure + *h* hours, shown as an absolute time in the trip timezone. A truck
  marker shows where the selected route's truck would be at that hour.
- Loading, empty, validation, not-found, provider-outage (with **Retry**),
  partial-weather and forecast-horizon states.
- Responsive layout for desktop, tablet and phone. Keyboard-operable route cards,
  checkpoint rows and slider, plus ARIA labels.

## 3. Application architecture

```mermaid
flowchart LR
    subgraph Browser["React app (Vite, static hosting)"]
        Form[Trip form] --> Client[API client]
        Client --> Dashboard[Recommendation, route cards, ranking]
        Client --> Map[Leaflet map, checkpoints, heatmap, slider]
    end

    Client -- "POST /api/v1/routes/analyze/" --> API

    subgraph Server["Django + DRF (gunicorn)"]
        API[RouteAnalysisView<br/>validation, throttling, error envelope] --> Service[RouteAnalysisService]
        Service --> Geo[NominatimGeocoder]
        Service --> Router[ValhallaRouteProvider<br/>or OsrmRouteProvider]
        Service --> Sampler[Checkpoint sampler + ETA]
        Service --> Weather[OpenMeteoProvider]
        Service --> Risk[Risk engine]
        Service --> Rank[Route ranker]
        Service --> Heat[Heatmap builder]
        Service --> Presenter[Response presenter]
        Geo & Router & Weather --> Cache[(Cache: memory or Redis)]
    end

    Geo -- HTTPS --> Nominatim[(Nominatim)]
    Router -- HTTPS --> Valhalla[(Valhalla / OSRM)]
    Weather -- HTTPS --> OpenMeteo[(Open-Meteo)]
    Map -- tiles --> OSM[(OpenStreetMap tiles)]
```

- The **backend** does all the domain work: provider calls, sampling, ETAs,
  unit conversion, risk classification, aggregation, ranking and heatmap
  frames. It runs without a database (`DATABASES = {}`). Nothing is persisted
  except provider responses in the cache.
- The **frontend** only presents the results. It never classifies weather
  itself: risk colours come from the backend's levels and scores. Moving the
  slider makes **no** network request, because all 49 hourly frames arrive in
  the one analysis response.
- Provider credentials, if any, live only in backend environment variables.

```
backend/
  config/            settings (env driven), urls, wsgi, test settings
  routing/
    services/        geo, geocoding, route_provider, checkpoint_sampler, units,
                     weather_provider, risk_engine, route_ranker, heatmap,
                     presenters, analysis_service, http (pooled clients + retries)
    serializers.py   request validation, timezone/DST handling
    views.py         health, risk-rules, analyze endpoints
    exceptions.py    typed errors + uniform JSON error envelope
    tests/           pytest suite (providers mocked with respx)
  scripts/           generate_e2e_fixture.py (test fixture generator)
frontend/
  src/
    app/             App layout and selection state
    components/      forms, dashboard, routes, map, weather, layout, ui
    features/        trip form schema and timezone helpers
    hooks/           useRouteAnalysis, useApiHealth, useDebouncedValue
    services/        apiClient (timeouts, abort, typed errors)
    utils/           formatting, risk styles, colour scales, heatmap cells
    types/           API contract types
  e2e/               Playwright specs + fixture
render.yaml          Render blueprint for the API
frontend/vercel.json Vercel config for the static frontend
```

## 4. Technology stack

| Layer | Technology |
| --- | --- |
| Frontend | React 19, TypeScript, Vite 8, Tailwind CSS 4, React Leaflet 5 / Leaflet 1.9, React Hook Form + Zod, lucide-react |
| Backend | Python 3.13, Django 5.2, Django REST Framework 3.18, django-cors-headers, httpx, gunicorn |
| Cache | Django local-memory cache, or Redis when `REDIS_URL` is set |
| Tests | pytest + pytest-django + respx (backend); Vitest + Testing Library (frontend unit/component); Playwright (browser E2E) |
| Quality | ruff (lint + format), oxlint, `tsc -b` |

## 5. Routing and weather provider choices

| Need | Provider | Why |
| --- | --- | --- |
| Routing (default) | **Valhalla**, `truck` costing, public FOSSGIS instance (`valhalla1.openstreetmap.de`) | Keyless, has a truck profile, and returns real alternatives (`alternates: 2`, the server's `max_alternates`). That gives at most 3 routes. |
| Routing (option) | **OSRM** demo server (`ROUTING_PROVIDER=osrm`) | Keyless, with alternatives. Car profile only, so it is not the default. |
| Geocoding | **Nominatim** | Keyless. The client obeys the 1 request/second policy, sends an identifying User-Agent and caches results for 24 h. |
| Weather | **Open-Meteo** forecast API | Keyless, hourly `wind_speed_10m`, `rain`, `showers`, `snowfall`, multi-location requests, about 16 days of forecast. |
| Map tiles | OpenStreetMap standard tiles | Keyless with attribution. Can be replaced with `VITE_MAP_TILE_URL`. |

OpenRouteService was evaluated and not used. It needs an API key, and its
public alternative-routes feature is limited to trips of about 100 km
(`maximum_distance_alternative_routes: 100000`), which is too short for
freight lanes.

## 6. Data flow

1. **Validate** (`RouteAnalysisRequestSerializer`).
   - Origin and destination: 2–200 characters, and they must differ.
   - Timezone must be a valid IANA name.
   - Load: 1–100,000 lb; NaN and Infinity are rejected.
   - Interval must be 10, 25 or 50.
   - Departure may be at most 1 h in the past and at most 30 days ahead.
   - A naive departure is interpreted as wall-clock time in the chosen
     timezone. Times that don't exist because of a DST gap are rejected.
2. **Geocode** both places with Nominatim, or parse `lat, lon` input directly.
   Two points less than 800 m (about 0.5 mi) apart are rejected.
3. **Route**: Valhalla `truck` with `alternates: 2`. The response is cached
   for 15 min.
4. **Sample** checkpoints on each route and compute each checkpoint's ETA (§7, §8).
5. **Fetch weather** once per distinct location:
   - Checkpoints from all routes are de-duplicated, at about 100 m precision.
   - The window runs from the departure hour to the later of departure + 48 h
     and the latest arrival, clipped to the provider's forecast horizon.
   - Requests carry 50 locations each, with 4 in flight at a time. Each
     location's series is cached for 15 min.
6. **Look up** each checkpoint's forecast hour, convert units, and classify
   risk (§9–§11).
7. **Aggregate** risk miles per route and **rank** the routes (§12).
8. **Build** the 49-frame heatmap (hours 0–48) for every corridor point.
9. **Respond** with routes, checkpoints, summaries, ranking reasons, heatmap,
   the risk rules and warnings. Provider failures become typed errors; internal
   details and upstream bodies are logged, never returned.

## 7. Checkpoint sampling method

`routing/services/checkpoint_sampler.py`, `routing/services/geo.py`

- The route polyline (Valhalla polyline6 or OSRM GeoJSON) is decoded into
  `(lat, lon)` points, respecting each provider's coordinate order.
- Cumulative distance along the polyline is computed with the haversine
  formula (R = 6,371,008.8 m). It is then scaled so the total matches the
  distance the provider reports: geometry-to-road differences are spread
  evenly instead of piling up at the end.
- Checkpoints are placed at every multiple of the interval (10, 25 or 50 road
  miles), plus the **origin** (mile 0) and the **destination**. The last
  interval may be shorter. A regular checkpoint within 0.05 mi of the
  destination is dropped so two markers don't sit on top of each other.
- Each checkpoint's position is found by binary search over cumulative
  distance and linear interpolation inside the containing segment. It
  therefore lies on the actual road geometry, and interpolation handles
  routes that cross the antimeridian.
- A route that would need more than 400 checkpoints is rejected with a
  message to choose a larger interval.

## 8. Arrival-time estimation method

- **Valhalla**: every maneuver reports its duration. That time is spread over
  the maneuver's shape segments in proportion to their length, which builds an
  elapsed-time profile along the polyline. Slow city streets and fast
  interstates therefore get their own speeds instead of one average speed.
- **OSRM**: per-segment `duration` annotations give the same profile directly.
- The profile is normalised so it ends exactly at the provider's total trip
  duration. If a provider gives no usable timing detail, time is assumed
  proportional to distance.
- `ETA = departure (UTC) + elapsed time at the checkpoint's distance`, found by
  interpolating the profile. ETAs are returned in ISO 8601 with the trip
  timezone's offset, and the UI labels every time with its zone abbreviation
  (for example MST).
- The ETA is the routing engine's driving time. It does not model traffic,
  stops, hours-of-service breaks or weather slowdowns (see §19).

## 9. Weather unit conversion

Open-Meteo is called with explicit units. The response's `hourly_units` are
checked, and a series with unexpected units is rejected rather than silently
misread. Conversions use `Decimal`, so threshold comparisons are exact:

| Quantity | Provider field and unit | Conversion | Used as |
| --- | --- | --- | --- |
| Wind speed | `wind_speed_10m`, km/h | ÷ 1.609344 | mph |
| Rain intensity | `rain` + `showers`, mm (sum over the preceding hour) | ÷ 25.4 | in/hr |
| Snow intensity | `snowfall`, cm (sum over the preceding hour) | ÷ 2.54 | in/hr |

**Forecast hour matching.** Open-Meteo's precipitation values are totals for
the hour *ending* at the timestamp. Each checkpoint therefore uses the
**first whole hour at or after its ETA**: an 11:26 arrival uses the 12:00
value, which covers 11:00–12:00. The UI shows both the ETA and the forecast
hour used.

## 10. Exact risk thresholds

The assessment's notation overlaps at some boundaries (0.25, 0.50, 1.0 and so
on). This implementation uses **non-overlapping intervals**: each lower bound
is inclusive and each upper bound exclusive. The exception is the Severe band
for rain and snow, which includes its upper bound, so the value that equals
the boundary stays in the less severe band.

| Level | Wind (mph) | Rain (in/hr) | Snow (in/hr) |
| --- | --- | --- | --- |
| Low | < 25 | < 0.10 | < 0.5 |
| Moderate | 25 to < 35 | 0.10 to < 0.25 | 0.5 to < 1.0 |
| High | 35 to < 45 | 0.25 to < 0.50 | 1.0 to < 2.0 |
| Severe | 45 to < 55 | 0.50 to 1.00 (inclusive) | 2.0 to 3.0 (inclusive) |
| No Travel | ≥ 55 | > 1.00 | > 3.0 |

Every boundary value is covered by a unit test
(`routing/tests/test_risk_engine.py`). The same tables come from one
definition in `routing/services/risk_engine.py`. They are returned by
`GET /api/v1/risk-rules/` and with every analysis (`risk_rules`).

## 11. Load-rule implementation

| Rule | Condition | Result |
| --- | --- | --- |
| `wind_55_any_load` | wind ≥ 55 mph | No Travel, any load |
| `wind_45_55_load_over_30000` | 45 ≤ wind < 55 mph **and** load > 30,000 lb | No Travel |
| `wind_35_45_load_over_40000` | 35 ≤ wind < 45 mph **and** load > 40,000 lb | Severe |

"Over" means strictly greater: 30,000 lb exactly does not trigger the 45–55 mph
rule. For each checkpoint:

```
base levels      = classify(wind), classify(rain), classify(snow)
weather level    = worst of the three
load-adjusted    = max(wind level, level of the matching load rule)
checkpoint risk  = max(weather level, load-adjusted wind level)
```

A load rule only ever raises the risk. The response reports which rule
applied (only when it raised the level) and which factors drove the final
level. The checkpoint panel shows weather-only risk, load-adjusted wind risk
and final risk side by side.

## 12. Route ranking logic

**Risk miles.** Each checkpoint stands for the stretch of road nearest to it:
from the midpoint with the previous checkpoint to the midpoint with the next
one. The origin covers the first half-interval and the destination the last.
These stretches add up exactly to the route length. Each stretch's miles are
added to the checkpoint's level. **Distance-weighted average risk** is
`Σ(score × miles) / known miles`, with scores Low 0, Moderate 1, High 2,
Severe 3, No Travel 4.

**Ranking.** Routes are compared lexicographically. The first criterion that
differs decides:

1. fewest **No Travel** miles
2. fewest **Severe** miles
3. fewest **High** miles
4. lowest **distance-weighted average risk**
5. shortest **travel time**

The assessment lists Severe miles first and does not mention No Travel miles.
This implementation adds **No Travel miles** as the first criterion as a
safety interpretation: No Travel is stricter than Severe, so a route with any
No Travel distance should never beat one without it just because it has fewer
Severe miles.

Values are compared at the precision they are shown with (0.1 mi, 0.01 risk
points, whole minutes). Two routes that look identical on screen are
therefore treated as tied. Exact ties keep the routing provider's order. The
response includes each route's values, the criterion that decided its rank, a
sentence explaining it, and summary reasons for the winner. The UI shows these
in the recommendation card, on the route cards and in a comparison table that
highlights the deciding criterion.

## 13. Handling of missing forecasts

- A checkpoint with any missing value (wind, rain or snow) is **Unknown**,
  never Low. The reason is recorded:
  - beyond the forecast horizon;
  - provider error;
  - rate-limited;
  - timeout;
  - incomplete forecast;
  - missing hour.
- Unknown miles are counted separately. They are excluded from the
  average-risk calculation, and each route reports its forecast coverage.
- A route with **no** forecast coverage cannot be recommended. If no route has
  coverage, the status is `insufficient_data`: no recommendation is made,
  and the UI explains why.
- Partial coverage produces a warning per route (for example "Route A: 75.0 mi
  (14%) have no forecast…"). Ranking then uses only the miles that have data.
- Arrivals beyond Open-Meteo's horizon (today + 15 days, 23:00 UTC) and slider
  hours beyond it are flagged. Heatmap cells without data are drawn as a
  hatched pattern, not as a colour.
- A weather outage does **not** fail the analysis. Routes still render with
  Unknown risk and a "Weather data could not be retrieved… please retry"
  notice. A routing or geocoding outage returns a 502/503/504 error, and the
  UI offers **Retry**.

## 14. Installation instructions

Prerequisites: Python 3.13 and Node.js 20.19+ or 22.12+ (as required by Vite).
The project was tested with Python 3.13.18 and Node.js 22.

```bash
git clone https://github.com/ari2612sarkar/test_full.git
cd test_full
```

```bash
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

```bash
cd frontend
npm ci
```

## 15. Environment variables

### Backend (`backend/.env.example`)

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_DEBUG` | `False` | `True` only for local development |
| `DJANGO_SECRET_KEY` | none | **Required** when `DJANGO_DEBUG=False` |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` in debug | API host names; Render's `RENDER_EXTERNAL_HOSTNAME` is added automatically |
| `CORS_ALLOWED_ORIGINS` | localhost:5173 in debug | Frontend origin(s), e.g. `https://<app>.vercel.app` |
| `DJANGO_NUM_PROXIES` | `1` in production | Reverse proxies in front of Django (client IP for throttling) |
| `DJANGO_SECURE_SSL_REDIRECT` / `DJANGO_HSTS_SECONDS` | `True` / `3600` | HTTPS enforcement in production |
| `ANALYSIS_THROTTLE_RATE` | `12/min` | Analyses per client IP |
| `REDIS_URL` | empty | Shared cache; empty means a per-process memory cache |
| `WEATHER_CACHE_TTL_SECONDS` / `GEOCODE_CACHE_TTL_SECONDS` / `ROUTE_CACHE_TTL_SECONDS` | 900 / 86400 / 900 | Cache lifetimes |
| `ROUTING_PROVIDER` | `valhalla` | `valhalla` or `osrm` |
| `VALHALLA_BASE_URL`, `OSRM_BASE_URL`, `NOMINATIM_BASE_URL`, `OPEN_METEO_BASE_URL` | public instances | Point at self-hosted or commercial endpoints |
| `OPEN_METEO_API_KEY` | empty | Optional commercial key (use with `https://customer-api.open-meteo.com`); server-side only |
| `PROVIDER_USER_AGENT` | identifies this project | Required by the OSM services' usage policies |
| `LOG_LEVEL` | `INFO` | Logging level |

### Frontend (`frontend/.env.example`)

Everything prefixed `VITE_` is compiled into public JavaScript, so it must
never contain a credential.

| Variable | Purpose |
| --- | --- |
| `VITE_API_BASE_URL` | API origin for production builds, e.g. `https://<api>.onrender.com`. Leave empty in development. |
| `VITE_MAP_TILE_URL`, `VITE_MAP_TILE_ATTRIBUTION` | Optional basemap override |
| `API_PROXY_TARGET` (shell, dev only) | Where the Vite dev server proxies `/api`. Default `http://127.0.0.1:8000`. |

## 16. Local development

Run the API in one terminal and the frontend in another:

```bash
cd backend && . .venv/bin/activate && python manage.py runserver 127.0.0.1:8000
```

```bash
cd frontend && npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` to Django, so
no CORS setup is needed locally. The header shows whether the API is
reachable.

## 17. Running tests

Backend: pytest, ruff and Django's deployment checks.

```bash
cd backend && . .venv/bin/activate && pytest
```

```bash
cd backend && . .venv/bin/activate && ruff check . && ruff format --check .
```

```bash
cd backend && DJANGO_DEBUG=False DJANGO_SECRET_KEY=check-only-$(python -c "import secrets;print(secrets.token_urlsafe(40))") DJANGO_ALLOWED_HOSTS=example.com python manage.py check --deploy
```

Frontend: type check, lint, unit/component tests and production build.

```bash
cd frontend && npm run typecheck && npm run lint && npm test && npm run build
```

Browser end-to-end tests (Playwright, Chromium):

```bash
cd frontend && npx playwright install chromium && npm run test:e2e
```

What the suites cover:

- **Backend** (162 tests). Every wind, rain and snow boundary. Every load-rule
  combination, including exactly 30,000 and 40,000 lb. Unit conversions.
  Haversine, polyline decoding, sampling for 10, 25 and 50 mi, final partial
  intervals and antimeridian crossing. ETA profiles. Risk miles and ranking
  tie-breaks. Provider parsing and error mapping: Valhalla, OSRM, Nominatim and
  Open-Meteo, with mocked HTTP. Full API integration with mocked providers:
  validation, timezone/DST, partial weather, horizon, outages, throttling and
  payload limits.
- **Frontend unit and component** (52 tests). Form schema and request mapping,
  timezone helpers, formatting, truck position, heatmap colouring (missing data
  stays empty), API error mapping, cancellation, form behaviour (validation,
  submit, swap, server field errors), recommendation, warnings, retry UI and
  the slider debounce.
- **Playwright** (13 runs across desktop, tablet and mobile Chromium). Form
  validation. A full analysis with the exact request body. Route and
  checkpoint selection, including a load-rule No Travel checkpoint. Forecast
  slider and metric switching, with no extra requests. A provider outage
  followed by **Retry**. An unknown location shown next to its field.
  Missing weather never shown as Low. No horizontal overflow. No console
  errors. These tests mock the API with
  `frontend/e2e/fixtures/analysis.json`. That fixture was produced by
  `backend/scripts/generate_e2e_fixture.py` from **real Nominatim and Valhalla
  responses but synthetic weather**, so the test scenario contains every risk
  level. It is test data only; the application itself always calls the real
  providers.

## 18. Deployment

Code that is ready to deploy is included. The application has **not** been
deployed from this repository yet. The steps below are what remains.

### Backend on Render

1. On Render, choose **New → Blueprint** and select this repository.
   `render.yaml` creates a Python web service with these settings:
   - root directory `backend`;
   - build command `pip install -r requirements.txt`;
   - start command `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 120`;
   - health check `/api/v1/health/`;
   - a generated `DJANGO_SECRET_KEY` and `DJANGO_DEBUG=False`.
2. When prompted, set `CORS_ALLOWED_ORIGINS` to the frontend URL from the
   next section. You can update it after the frontend is deployed.
3. Optional: create a Render Key Value (Redis) instance and set `REDIS_URL` to
   its internal connection string to get a shared cache.
4. `PYTHON_VERSION` is pinned to the version the tests were run on (3.13.18).
   If Render reports it unavailable, set it to the newest 3.13 release Render
   offers.
5. Confirm with
   `curl https://<service>.onrender.com/api/v1/health/`.

### Frontend on Vercel

1. Import the repository into Vercel and set **Root Directory** to `frontend`.
   `frontend/vercel.json` configures Vite: `npm ci`, `npm run build`, output
   `dist`, plus security headers.
2. Set `VITE_API_BASE_URL=https://<service>.onrender.com` and deploy.
3. Add the resulting `https://<project>.vercel.app` origin to the API's
   `CORS_ALLOWED_ORIGINS`. Render redeploys automatically.

### Production notes

- One gunicorn worker keeps the Nominatim 1 request/second limiter and the
  memory cache shared. Scale with threads, or add Redis before adding workers.
- On free hosting tiers, the first request after an idle period can be slow
  because the service has to wake up.
- For real traffic, use commercial or self-hosted routing, geocoding, weather
  and tile services, and configure them with the variables in §15.

## 19. Known limitations and approximations

- **Public provider instances.** Valhalla (FOSSGIS), the OSRM demo server,
  Nominatim, Open-Meteo's free tier and the OSM tile server are shared,
  free services with usage policies and no SLA.
  - Open-Meteo's free tier limits requests per IP per day and counts every
    location in a multi-location request. While building this project the
    sandbox's shared egress IP hit that daily limit. The app then degraded as
    designed (Unknown risk, no recommendation, a retry notice). After the
    quota reset, live runs were verified end to end: Salt Lake City → Denver
    returned 3 routes and Chicago → New York 2, both with full forecast
    coverage. A spot check of one checkpoint matched Open-Meteo's own value
    exactly (27.9 km/h → 17.34 mph). Production traffic still needs a
    commercial key.
- **Route alternatives.** Valhalla returns at most three routes, often fewer
  for short trips or where the road network has no sensible alternative. The
  app shows the real count and never pads the list.
- **Truck profile.** Valhalla's default truck dimensions and weight are used
  for routing. The entered load weight drives the risk rules only. OSRM, the
  optional router, uses a car profile.
- **ETAs** use the routing engine's driving time. They ignore traffic, stops,
  hours-of-service breaks and weather-related slowdowns.
- **Forecast resolution.**
  - Hourly model forecasts on Open-Meteo's grid, with location coordinates
    rounded to 0.01° (about 1 km) for caching.
  - Wind is the **sustained** 10 m wind speed; gusts are not assessed.
  - Snowfall is snow depth (cm → in), not water-equivalent.
  - Rain intensity is the hourly total of rain plus showers.
- **Risk between checkpoints** is approximated by the nearest checkpoint.
  A larger interval gives coarser resolution.
- **Heatmap.** Blobs are drawn around corridor checkpoints for visual context
  only. Values exist only at the checkpoints themselves.
- **Departure window.** From 1 h in the past to 30 days ahead. Anything
  beyond the about 16-day forecast horizon is Unknown.
- **Throttling and caching** are per process unless Redis is configured.
  There are no user accounts and no history, by design.

## 20. API endpoint examples

All errors use one envelope: `{"error": {"code": "...", "message": "...", ...}}`.
Internal exception details and provider response bodies are never returned.

### `GET /api/v1/health/`

```bash
curl http://127.0.0.1:8000/api/v1/health/
```

```json
{"status": "ok", "service": "weather-aware-truck-routing", "version": "1.0.0",
 "time": "2026-12-13T22:26:50.126482+00:00",
 "providers": {"routing": "valhalla", "geocoding": "nominatim", "weather": "open_meteo"}}
```

### `GET /api/v1/risk-rules/`

Returns the levels, the wind, rain and snow bands and the load rules
described in §10–§11.

### `POST /api/v1/routes/analyze/`

```bash
curl -X POST http://127.0.0.1:8000/api/v1/routes/analyze/ \
  -H "Content-Type: application/json" \
  -d '{"origin": "Salt Lake City, UT", "destination": "Denver, CO",
       "departure_datetime": "2026-12-14T08:00", "timezone": "America/Denver",
       "load_weight_lb": 35000, "sampling_interval_miles": 25}'
```

An abridged response is shown below (`…` marks omitted items). The routes and
places are real provider output. The **weather values are the synthetic test
fixture's**, not a real forecast.

```json
{
  "analysis": {
    "id": "e439c0c1-acf5-4138-9788-7175ac438ff7",
    "origin": {"query": "Salt Lake City, UT", "label": "Salt Lake City, UT, US", "lat": 40.7596198, "lon": -111.886797},
    "destination": {"query": "Denver, CO", "label": "Denver, CO, US", "lat": 39.7392364, "lon": -104.984862},
    "departure": {"local": "2026-12-14T08:00:00-07:00", "utc": "2026-12-14T15:00:00Z", "timezone": "America/Denver"},
    "load_weight_lb": 35000.0,
    "sampling_interval_miles": 25,
    "requested_route_count": 3,
    "returned_route_count": 3,
    "providers": "…"
  },
  "recommended_route_id": "route-b",
  "recommendation": {
    "status": "recommended",
    "reasons": [
      "No Travel miles: 0.0 mi — fewer than Route A (50.0 mi); tied with Route C.",
      "Severe miles: 0.0 mi — tied with Route C.",
      "High miles: 112.5 mi — fewer than Route C (187.5 mi)."
    ],
    "ranking": [
      {"route_id": "route-b", "rank": 1,
       "values": {"no_travel_miles": 0.0, "severe_miles": 0.0, "high_miles": 112.5, "average_risk": 0.51, "travel_time": 513.0},
       "deciding_criterion": null, "explanation": "Recommended route."},
      {"route_id": "route-c", "rank": 2,
       "values": {"no_travel_miles": 0.0, "severe_miles": 0.0, "high_miles": 187.5, "average_risk": 0.76, "travel_time": 501.0},
       "deciding_criterion": "high_miles", "explanation": "Route B has fewer High miles (112.5 mi vs 187.5 mi)."},
      "…"
    ]
  },
  "routes": [
    {
      "id": "route-b", "label": "Route B", "provider_rank": 1, "via": "US 40 · I 70",
      "distance_miles": 491.64, "duration_seconds": 30768,
      "departure_time": "2026-12-14T08:00:00-07:00", "arrival_time": "2026-12-14T16:32:48-07:00",
      "risk_summary": {
        "overall_level": "HIGH",
        "miles_by_level": {"LOW": 354.14, "MODERATE": 25.0, "HIGH": 112.5, "SEVERE": 0.0, "NO_TRAVEL": 0.0, "UNKNOWN": 0.0},
        "average_risk_score": 0.509,
        "weather_coverage_ratio": 1.0
      },
      "geometry": [[40.75962, -111.88643], [40.75945, -111.88611], "…"],
      "checkpoints": [
        {
          "id": "route-b-cp-8", "index": 8, "kind": "checkpoint",
          "lat": 40.28454, "lon": -109.11541, "distance_miles": 200, "covered_miles": 25.0,
          "elapsed_seconds": 12387, "eta": "2026-12-14T11:26:27-07:00",
          "weather": {
            "status": "available", "unavailable_reason": null, "unavailable_message": null,
            "requested_time": "2026-12-14T11:26:27-07:00", "forecast_time": "2026-12-14T12:00:00-07:00",
            "wind_speed_mph": 8.76, "rain_in_per_hr": 0.0, "snow_in_per_hr": 0.055
          },
          "risk": {
            "level": "LOW", "weather_level": "LOW", "wind_level": "LOW", "load_adjusted_wind_level": "LOW",
            "rain_level": "LOW", "snow_level": "LOW", "load_rule": null, "drivers": ["wind", "rain", "snow"]
          }
        },
        "…"
      ]
    },
    "…"
  ],
  "heatmap": {
    "hour_offsets": [0, 1, 2, "…", 48],
    "times": ["2026-12-14T08:00:00-07:00", "2026-12-14T09:00:00-07:00", "…"],
    "points": [[40.76, -111.886], "…"],
    "risk": [[2, 2, 1, 1, "…"], "…"]
  },
  "risk_rules": "…",
  "warnings": []
}
```

Error examples:

```json
{"error": {"code": "validation_error", "message": "Some fields are invalid.",
           "fields": {"sampling_interval_miles": ["\"15\" is not a valid choice."]}}}
```

```json
{"error": {"code": "location_not_found",
           "message": "We couldn't find “Qwertyuiop Nowhere”. Try a city and state, a full address, or 'lat, lon'.",
           "field": "destination"}}
```

| Status | Codes |
| --- | --- |
| 400 | `validation_error`, `parse_error`, `invalid_request` (origin and destination too close) |
| 404 | `not_found` |
| 413 | `payload_too_large` |
| 422 | `location_not_found`, `no_route_found`, `route_too_long` |
| 429 | `rate_limited` (with `Retry-After`) |
| 502 / 503 / 504 | `provider_error`, `provider_rejected_request`, `provider_unavailable`, `provider_rate_limited`, `provider_not_configured`, `provider_timeout` |
| 500 | `internal_error` |

---

Data © OpenStreetMap contributors (routing, geocoding, map tiles). Weather data
by [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0). Routing by Valhalla
on the FOSSGIS servers.
