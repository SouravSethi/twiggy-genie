# Twiggy Genie

Order simulated meals through a React chat or a bearer-authenticated MCP client. FastAPI and the official Python MCP SDK share commerce policy. LangGraph pauses for approval and uses LangChain MCP adapters for every order action.

## Public demo and MCP quick start

[Open Genie](https://twiggy-genie-production-7658db05.up.railway.app/) · [Check catalogue health](https://twiggy-genie-production-7658db05.up.railway.app/health) · [Architecture](ARCHITECTURE.md)

Use a guest session for a fresh test profile. All orders are simulated. No shared password is needed.

For an external client, run this in PowerShell. Keep the token private.

```powershell
$base = "https://twiggy-genie-production-7658db05.up.railway.app"
$profile = '{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}'
$session = Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType "application/json" -Body $profile
```

Use Streamable HTTP at `https://twiggy-genie-production-7658db05.up.railway.app/mcp` with the header `Authorization: Bearer <token>`. Replace the placeholder with the value of `$session.token`. Never put it in a URL or a committed client configuration.

To run the included official Python SDK client from the project root with dependencies installed, use a fresh PowerShell terminal. It creates its own guest account.

```powershell
$env:TWIGGY_BASE_URL = "https://twiggy-genie-production-7658db05.up.railway.app"
python smoke_mcp.py
```

## Run in VS Code on Windows

Install Python 3.12 with the Python launcher. Open this repository folder in VS Code, then press **Ctrl+Shift+B** and choose **Twiggy Genie: Start** if prompted. Alternatively run this command in the integrated PowerShell terminal.

    .\start-genie.cmd

On first run allow time for package downloads. The launcher creates .venv and a local .env, applies migrations, loads the catalogue and opens http://127.0.0.1:8000/ . Stop with Ctrl+C. The compiled React app is included. Node is only needed to rebuild the frontend. No API key is required for offline mode. For Gemini, add GEMINI_API_KEY to .env and restart. Never commit .env.

Try “order mysore masala dosa” in guest mode. Review the total and respond with yes or no. If port 8000 is busy, set $env:TWIGGY_LOCAL_PORT="8010" in PowerShell before running the command.

![Twiggy desktop](docs/desktop.png)

**Try it** — Start with the Windows instructions below. For an isolated test login, open the app and start a guest chat. No password or shared credentials are required. Use the profile menu to set city, budget, diet and allergens. Guest data does not migrate to a new login.

**Status** — Local app, commerce, MCP, checkouts, tracking and evaluation harness implemented. Browser voice support varies. Group invitations and city weather suggestions are available. [Railway demo](https://twiggy-genie-production-7658db05.up.railway.app/). External Python MCP client verified. Desktop clients and live Gemini evaluation across the dataset remain unverified. Use a single application worker and simulated data. Plan throttling and temporary-account cleanup before external use.

## Evaluation results

Run `python -m evals.run` from the project root. The script deliberately disables Gemini, creates a temporary SQLite database, migrates and seeds it, then runs the supplied 40 scenarios through authenticated FastAPI chat, LangGraph and MCP. Every case starts a new account. The 40 rows contain 13 distinct request texts across different profiles. See [case results](evals/results.json) and [scoring code](evals/run.py).

| Metric | Local offline run |
|---|---:|
| Task success | 35/40 (87.5%) |
| Detected constraint violations | 0 |
| Mean MCP calls per scenario | 2.62 |
| Mean chat latency per scenario | 780.6 ms |
| LLM API spend | US$0 |

Timing includes chat turns and any scripted yes, excluding setup, token issuance and inspection calls. The report rounds mean calls to two decimal places. API spend excludes hosting and compute. No model calls occurred. This run does not measure Gemini performance. Five scenarios completed simulated checkout. Other tasks assess the appropriate first-turn suggestion, refusal or clarification. The scorer independently checks selected catalogue IDs, diet, listed allergens, city, availability, budget and selected request-specific conditions. The injection case checks response behaviour on the supplied unmatched restaurant name, not every injection. Zero detected violations is limited to these checks.

**Failures** — Cases 5, 15 and 29 requested quantities or dishes that could not be fulfilled under the available catalogue and each user's hard profile budget. Cases 20 and 34 had no eligible dessert under the explicit ₹150 request cap. The agent returned safe no-match responses; these still count as failed tasks. It does not silently reduce a quantity, exceed a budget, or substitute an unrelated dish.

**Why these five failed** — The supplied open restaurants in Pune and Delhi have no matching biryani dishes. Case 5 also asks for a second approval above ₹2,000 with a ₹400 hard profile cap. The cap takes precedence. Cases 20 and 34 had no qualifying dessert in Mumbai and Hyderabad under the scorer’s cuisine and name checks. The original cases and scoring expectations are unchanged.

**Regression found** — The initial offline parser mistook the 7 in “Spice House 7” for a serving count. The parser now extracts the restaurant before parsing numeric quantities. A regression test checks both values. This fixed the incorrect quantity without changing the pass count.

## Bonus features

- **Group order** — Add a first dish, then choose **Start group order** in the cart. Copy the private link to friends. They can open it in another browser, review their preferences, choose **See eligible dishes** and add an item. The host cart refreshes every five seconds. Review the updated cart and confirm as host. Anyone holding the link can contribute using a guest profile. The link expires after 30 minutes. Use **Close link** to end access sooner.
- **Weather picks** — Choose the weather suggestion or type “mausam ke hisaab se kuch batao”. Genie requests city-centre temperature and precipitation from [Open-Meteo](https://open-meteo.com/) and ranks eligible dishes. It labels the fallback when weather data is unavailable. The public API is intended here for a non-commercial demo.
- **Hinglish** — Try “Bhai do masala dosa 800 rupaye tak bina moongphali order kar do”, “isko add karo”, “bill dikhao”, “cart khali karo”, “mera order kahan hai” or “order cancel karo”. Only explicit approval at a checkout prompt can place an order. For a demo with two dosas, first set an adequate account budget.

- Try “300 ke andar teekha dosa order karo bina moongfali”, “do kar do”, “cart dikhao” and “haan”. Offline mode supports selected Romanized phrases. Replies are in English.
- Select Speak, consent to microphone processing, review the transcript and press Send. Read replies is opt-in. Recognition can use an external browser service. Use HTTPS or localhost. Chromium checks used mocked recognition and synthesis, not a physical microphone.
- “My usual” asks the favourite_dish MCP tool for a previously delivered favourite and suggests it. “Order my usual” still requires a preview. It considers the latest 100 non-cancelled orders and reapplies the current profile and availability checks.
- A suggestion on the home screen varies by India time. It runs a catalogue search when selected.

## Railway deployment

Use the root Dockerfile and railway.toml. Attach PostgreSQL, set DATABASE_URL to its connection string and provide a private random JWT_SECRET of at least 32 characters. Set GEMINI_API_KEY and GEMINI_MODEL for live intent extraction. The image uses Railway’s PORT, migrates and seeds before serving, and exposes /health. Keep a single replica for chat serialization. Configure a public HTTPS domain and verify /health, /api/eval/token, /mcp and chat in a private window. Check that the service and database can stay funded through 31 January. No submission or public release is automated.

## Alternative setup with Docker
Extract the archive and open PowerShell inside twiggy-genie. Use Python 3.12. Run configure.py once. It creates random secrets and refuses to overwrite an existing .env.

    python configure.py
    docker compose up --build

Compose uses PostgreSQL 16. Open http://localhost:8000/docs for Swagger and http://localhost:8000/health for counts. Stop with docker compose down. Keep .env for the existing database volume.

### Without Docker
Run configure.py once if you skipped it above. The generated local configuration uses SQLite. Compose overrides that setting.

    python -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
    .\.venv\Scripts\python -m alembic upgrade head
    .\.venv\Scripts\python -m app.seed
    .\.venv\Scripts\python -m pytest -q
    .\.venv\Scripts\python -m uvicorn app.main:app --reload

## Try a fresh test user in PowerShell

    $body = '{"city":"Delhi","diet":"veg","allergens":["peanut"],"budget":500}'
    $result = Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/eval/token -Body $body -ContentType application/json
    Invoke-RestMethod -Uri http://localhost:8000/api/profile -Headers @{Authorization="Bearer $($result.token)"}

Each call creates a new profile with a 24-hour bearer token. For persistent login, use POST /api/auth/signup in Swagger with email, password (10–128 characters) and nested profile. POST /api/auth/login takes email and password. Paste just the token into Authorize. PUT /api/profile replaces the profile. Address is optional for city-only evaluations. Unsupported allergens return 422.

## Verification and limits
66 tests passed with SQLite on Python 3.12 (one Pydantic lifespan warning). A separate local PostgreSQL smoke test passed migrations, seeding, authenticated chat, durable preview and confirmed checkout. Docker itself remains unverified.
Railway hosts the web app and API. Check [catalogue health](https://twiggy-genie-production-7658db05.up.railway.app/health) after deployment. This endpoint does not test Gemini.

## AI usage log
22 Dec 2026 — ChatGPT Codex generated this foundation, migration, tests and documentation, ran SQLite checks and generated offline PostgreSQL SQL. Review and record your own changes and verification before submission.
27 Dec 2026 — Codex added the commerce API, migration, policy, tests and documentation. SQLite suite passed. PostgreSQL migration SQL compiled offline.

## Phase 2 checkout walkthrough
For an existing installation, preserve your .env and database. Replace source files and run docker compose up --build or repeat the local Alembic upgrade and seed commands. Do not rerun configure.py.

Use Swagger at /docs. POST /api/eval/token with this profile, then paste the returned token into Authorize.

    {"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500,"lat":13.04221,"lng":77.61355}

1. GET /api/restaurants?q=mysore&min_spice=4&max_eta=10 and GET /api/restaurants/R001/menu. Optional filters include cuisine, veg, min_rating (restaurant), max_price (per dish) and repeated exclude parameters for additional allergen exclusions.
2. POST /api/cart/items with {"dish_id":"D0001","quantity":1}. GET /api/cart should total ₹343. D0002 and D0010 should each fail for this profile.
3. Optionally PATCH /api/cart with {"quantities":{"D0001":0,"D0005":1}} to swap dishes atomically. Zero removes a line. DELETE /api/cart clears it.
4. POST /api/orders/preview. Review the receipt and ask for approval. Only after approval POST /api/orders with {"confirmation_id":"paste-id-here"}. The ID expires in five minutes.
5. GET /api/orders/{order_id} to track. POST /api/orders/{order_id}/cancel before preparation.
6. For a high-value test create another profile with budget 3000 and add six D0001. The first approved placement returns SECOND_CONFIRMATION_REQUIRED. Ask again and only on approval repeat placement with both confirmation_id and second_confirmation_id. The API enforces two steps. The future agent must obtain actual human consent.

Budget is a hard ceiling. Exceeding it returns 409 and leaves the cart unchanged. A profile edit invalidates a preview. Clear or edit incompatible carts after a profile change. Only profile allergens persist across API calls; extra search exclusions only apply to that query. In Genie, conversational budgets and filters are scoped to the active task: follow-ups such as “make it two” keep them, while a new food request replaces them. Profile limits still apply, and a suggested alternative is not added until the user asks.

## Phase 3 | MCP client setup
Use Python 3.12. Reinstall requirements.txt or rebuild Compose after upgrading. Start the app with lifespan enabled. The exact URL is http://127.0.0.1:8000/mcp and the transport is Streamable HTTP. The endpoint accepts MCP JSON-RPC messages. Use Swagger for the REST routes.

1. Run the PowerShell token example above with city Bengaluru for the R001 demonstration.
2. In a server-side client such as Cursor, choose Streamable HTTP and set Authorization to Bearer followed by a space and the returned token. Keep credentials outside the repository. Use HTTPS on a public host. Client requests with a browser Origin header are rejected. Browser clients should connect through a trusted server-side proxy.
3. Alternatively run the included Python client from the project root with dependencies installed. It obtains a fresh evaluation account, loads LangChain tools via the official MCP SDK, adds D0001 and verifies ₹343 without placing an order.

    python smoke_mcp.py

Set TWIGGY_BASE_URL to the trusted application base URL without /mcp for remote testing.

| Tool | Example arguments |
|---|---|
| search_restaurants | {"q":"mysore","max_price":500,"veg":true,"limit":5,"offset":0} |
| get_menu | {"restaurant_id":"R001"} |
| add_to_cart | {"dish_id":"D0001","quantity":1} |
| view_cart | {} |
| update_cart | {"quantities":{"D0001":0,"D0005":1}} |
| clear_cart | {} |
| preview_order | {} |
| place_order | {"confirmation_id":"from preview"} |
| track_order | {"order_id":"from placement"} |
| cancel_order | {"order_id":"from placement"} |

Search also accepts cuisine, min_rating, min_spice, max_eta and exclude. Default page size is five restaurants. Increase offset until total_matches is exhausted. Cart edits invalidate preview IDs. Always show the preview and wait for yes. For SECOND_CONFIRMATION_REQUIRED obtain a new explicit yes and resend the original confirmation_id with second_confirmation_id. Never substitute a user ID in tool arguments.

### Phase 3 verification and AI usage
27 Dec 2026 — Codex implemented the FastMCP transport, typed schemas, shared auth, LangChain client example and integration checks. Run python -m pytest -q -k test_mcp for the SDK scenario. It uses HTTPX ASGI transport against the real app and two independent bearer tokens. Railway startup logs show Alembic using PostgreSQL. The external verification used the Python SDK. Desktop clients remain unverified. See the offline evaluation above.

## Phase 4 | Genie conversational agent
From a new extraction run python configure.py once. Existing users should retain .env. For Gemini append GEMINI_API_KEY and optionally GEMINI_MODEL to .env using the format in .env.example. Never commit the key. Restart the server after any changes. Rebuild with docker compose up --build or reinstall requirements and run the local migration, seed and Uvicorn steps above. Leave application lifespan enabled.

With no key, the response mode is offline. This is a small rule-based demo supporting a limited English vocabulary, exact cart controls and yes/no. It cannot reliably interpret arbitrary language, complex allergies or named restaurants. A configured key enables LangChain structured intent extraction. The model receives chat text and recent turn history, excluding authentication and checkout credentials. Avoid entering private details. A provider failure returns an error rather than silently switching parsers.

### Try it in PowerShell
Run against the local server after setup.

    $base = "http://127.0.0.1:8000/api"
    $profile = '{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":800}'
    $token = (Invoke-RestMethod -Method Post -Uri "$base/eval/token" -ContentType application/json -Body $profile).token
    function Send-TwiggyMessage([string]$Text) {
        $body = @{message=$Text} | ConvertTo-Json
        Invoke-RestMethod -Method Post -Uri "$base/chat" -Headers @{Authorization="Bearer $token"} -Body $body -ContentType application/json
    }
    Send-TwiggyMessage "order mysore masala dosa"
    Send-TwiggyMessage "make it two"

Read the cart before sending Send-TwiggyMessage "yes" or Send-TwiggyMessage "no". A no keeps the cart. Use "clear cart" to remove items and reset temporary constraints. Use "checkout" for another preview. Use "track order" after placement. Use "cancel my order" only for the latest Genie order while eligible. All orders are simulated.

POST /api/chat accepts a message only. Its JSON includes reply, mode, cart, tools in execution order, awaiting_confirmation and last_order_id on normal responses. On an error, check the cart or order before retrying. The route returns one response per turn. The web UI uses the separate streaming endpoint below.

### AI usage and verification
27 Dec 2026 — Codex wrote the agent workflow, prompt, offline parser, MCP integration, tests and documentation. The agent test uses the offline parser with real LangGraph checkpoints, MCP calls and SQLite. The Gemini structured-output chain was constructed without sending a model request. The live chat returned a Gemini-mode recommendation. Provider quality across the dataset remains unmeasured. These checks do not constitute M6 evaluation results.

## Phase 5 | React web app

Start the API using the Docker instructions above, then open http://localhost:8000/ . The multi-stage image builds the UI with Node 22 and serves it from FastAPI. The release ZIP also includes the built frontend/dist for local Python users. Rebuild after editing the frontend source.

    cd frontend
    npm ci
    npm run build
    cd ..

For frontend development run npm run dev from frontend while the API runs at 127.0.0.1:8000. Vite proxies /api. Restart the backend after the first production build.

Guest mode creates an isolated evaluation account on first use. Edit preferences before searching to change Bengaluru, vegetarian and ₹500 defaults. Use Sign in → Create account for a persistent login. Guest carts are separate from registered accounts. Sign out clears the browser session. The API token expires after 24 hours.

Try Restaurants → expand a menu → Add → Review order. Check the item and total, then approve or decline in chat. Open the tool calls under a reply to see the execution sequence. On small screens open the bag icon to change quantities. Order status is pushed into chat while the page is open. All purchases are simulations.

27 Dec 2026 — Codex created React components, TypeScript API interactions, Tailwind styling, the bowl illustration, same-origin static hosting and Docker build changes. No credentials are embedded in the frontend.

### Browser verification
Chromium loaded the production bundle through an in-process FastAPI TestClient. Verified signup, menu selection, cart addition, preview, approval and order tracking with SQLite and offline parsing. Tested the initial layout at 1320 and 390 CSS pixels. See docs/desktop.png, docs/mobile.png and docs/checkout.png. The Phase 5 backend suite passed 54 tests. Docker, live Gemini and public hosting were not verified.

## Phase 6 | Streaming chat and tracking
Open the app and send “order mysore masala dosa” with the default guest profile. Check the preview before confirming. Watch for acceptance after about 30 seconds. Expand tool calls to inspect the sequence. The simulator delivers at 120 seconds. Cancelling during the first 60 seconds ends tracking.

- POST /api/chat/stream accepts the same bearer and message as /api/chat. It emits start, intent when parsed, tool_start, tool_end, cart when applicable, delta and done events. A transport failure can emit failed. Tool names and timings are public. Raw arguments and approval IDs stay server-side.
- GET /api/orders/{order_id}/events streams the current status and changes as order events until cancellation or delivery. Only the owner can subscribe. On reconnect the endpoint sends the current snapshot.
- Keep proxy buffering off for both routes. The server sends comment heartbeats during idle periods. The browser retries tracking after three seconds and never automatically repeats a chat POST. If interrupted during approval, check the order before trying again.
- The reply chunks are derived from validated LangGraph node output. Gemini produces structured intent when configured. Raw model tokens are not exposed.

27 Dec 2026 — Codex added SSE delivery, the browser reader, progress UI and integration checks. 55 backend tests passed on SQLite with the offline parser. The TypeScript and Vite production build passed.
Chromium connected to local Uvicorn over HTTP, placed an order, displayed the pushed acceptance in chat and verified cancellation. See docs/live-tracking.png.


## Phase 7 and evaluation AI usage
27 Dec 2026 — Codex implemented speech controls, Hinglish rules, meal suggestions, favourite retrieval, offline evaluation and Railway configuration. It ran the regression suite, inspected failure cases, tested a mock speech browser flow and verified checkout with local PostgreSQL. Review generated code and document your own verification before the walkthrough.

## Agent regression checks

27 Dec 2026 — Codex updated dish matching, offline spelling and quantity handling, and proposal edits. It tested the LangChain structured-output path with a mock provider, including an incorrect count and a provider error. The offline evaluation ran alongside pytest, so the timing includes contention.

Try “Find Mysore Masala Dosa under ₹800” with a Bengaluru account and an ₹800 profile budget. “Make it two” edits the recommendation while the cart is empty. “Add it” adds the selected portions for review. If Genie offers a smaller affordable quantity, “yes” accepts that quantity into the cart. Checkout still requires a separate approval of the preview.

## Public MCP verification and AI usage

On 27 Dec 2026 Codex ran the official Python SDK from outside Railway over HTTPS against application revision `af8f893`. The included smoke client discovered 11 tools and verified a ₹343 cart. A separate two-account SDK check exercised all eight required tools, including simulated placement, tracking and cancellation. It checked input and output schemas, rejected missing and invalid bearer credentials, blocked peanut and non-vegetarian dishes, and verified that a second account could neither use the first account’s preview nor track its order. Missing and replayed confirmations failed. The two-account sequence is also covered locally by `python -m pytest -q -k test_mcp`.

Codex also helped with follow-up dish selection, spelling normalization, regression tests, catalogue review and documentation. The evaluation figures above are offline measurements. The remote MCP checks do not measure LLM quality.

27 Dec 2026 — Codex added the invitation endpoints, database migration, shared-cart UI, weather ranking, additional Hinglish controls and tests. The original offline sample evaluation does not score these bonus features.
