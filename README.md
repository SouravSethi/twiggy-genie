# Twiggy Genie

Order a simulated meal in the web chat or connect an MCP client to the same catalogue, cart and checkout service. The dataset covers **120 restaurants and 3,000 dishes across six Indian cities**. No money changes hands and no food is delivered.

[Open Genie](https://twiggy-genie-production-7658db05.up.railway.app/) · [Check catalogue health](https://twiggy-genie-production-7658db05.up.railway.app/health) · [Architecture](ARCHITECTURE.md)

## Try the live app

Start a guest chat for a fresh test account. No password is required. The default profile is vegetarian, with a ₹500 budget in Bengaluru. Use **Food preferences** to set your city, diet, allergens and budget before ordering. For a persistent account, choose **Sign in → Create account**. Guest carts stay separate.

1. Ask “Find Mysore Masala Dosa under ₹300.”
2. Say “Add it” and check the restaurant, quantity, total and ETA.
3. Try “Make it two.” If the total exceeds your budget, Genie should leave the cart unchanged.
4. Ask for “checkout” to see a fresh preview. Reply “yes” to place the simulated order or “no” to keep the cart without ordering.

![Twiggy desktop](docs/desktop.png)

## How it works

The React and TypeScript client streams chat replies, tool activity and order status from FastAPI. Gemini extracts a structured intent through LangChain. LangGraph chooses the next action and calls the same authenticated FastMCP tools exposed to external clients. SQLAlchemy stores commerce data in PostgreSQL on Railway or SQLite for local development.

- **Diet and allergies** — The commerce service checks saved restrictions before adding items and again at checkout. Restaurant descriptions are excluded from tool results.
- **Budget and context** — The profile budget is a hard ceiling. Follow-ups retain the active request’s limits. A new request can replace temporary filters without overriding the profile.
- **Confirmation** — Genie pauses after the preview. The backend checks a user-bound, single-use confirmation ID that expires after five minutes. Editing the cart or profile invalidates it. Orders above ₹2,000 require a second approval.
- **Tracking** — Simulated orders advance every 30 seconds from placed through accepted, preparing and out for delivery to delivered. Cancellation is available before preparation.

See [ARCHITECTURE.md](ARCHITECTURE.md) for diagrams, the data model and trade-offs.

## Bonus features

- **Group order** — Add a first dish, then choose **Start group order** in the cart. Copy the private link to friends. They can open it in another browser, review their preferences, choose **See eligible dishes** and add an item. The host cart refreshes every five seconds. Review the updated cart and confirm as host. Anyone holding the link can contribute using a guest profile. The link expires after 30 minutes. Use **Close link** to end access sooner.
- **Weather picks** — Choose the weather suggestion or type “mausam ke hisaab se kuch batao”. Genie requests city-centre temperature and precipitation from [Open-Meteo](https://open-meteo.com/) and ranks eligible dishes. It labels the fallback when weather data is unavailable. The public API is intended here for a non-commercial demo.
- **Hinglish** — Try “Bhai do masala dosa 800 rupaye tak bina moongphali order kar do”, “isko add karo”, “bill dikhao”, “cart khali karo”, “mera order kahan hai” or “order cancel karo”. Only explicit approval at a checkout prompt can place an order. For a demo with two dosas, first set an adequate account budget.
- Select Speak, consent to microphone processing, review the transcript and press Send. Read replies is opt-in. Recognition can use an external browser service. Use HTTPS or localhost. Chromium checks used mocked recognition and synthesis, not a physical microphone.
- “My usual” asks the favourite_dish MCP tool for a previously delivered favourite and suggests it. “Order my usual” still requires a preview. It considers the latest 100 non-cancelled orders and reapplies the current profile and availability checks.
- A suggestion on the home screen varies by India time. It runs a catalogue search when selected.

## Connect an MCP client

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

The smoke client adds one test dish and checks the cart without placing an order. For local testing, use `http://127.0.0.1:8000/mcp` and obtain the token from the same local server. Tokens expire after 24 hours. Browser requests carrying an Origin header are rejected. Use a server-side MCP client or trusted proxy.

### Tool reference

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
| favourite_dish | {} |

Search supports cuisine, price, vegetarian status, rating, ETA, spice and allergen exclusions. Results default to five restaurants per page. Increase `offset` until you reach `total_matches`.

External clients must show the preview and obtain consent before calling `place_order`. If the response is `SECOND_CONFIRMATION_REQUIRED`, ask again and send both `confirmation_id` and `second_confirmation_id` only after approval.

## Local setup

Run commands from the repository root. Use Python 3.12 for the checked-in Windows launcher. The compiled frontend is included.

### Windows and VS Code

```powershell
.\start-genie.cmd
```

The launcher prepares the virtual environment, creates local configuration, applies migrations, seeds the catalogue and opens [localhost](http://127.0.0.1:8000/). Stop with Ctrl+C. To change the port, set `$env:TWIGGY_LOCAL_PORT="8010"` before starting.

### Configuration

See [.env.example](.env.example) for variable names. Keep actual credentials in an untracked `.env` or your deployment platform’s secret store.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLite locally or a PostgreSQL connection string |
| `JWT_SECRET` | Private random signing secret of at least 32 characters |
| `GEMINI_API_KEY` | Enables Gemini intent extraction |
| `GEMINI_MODEL` | Optional model override, default `gemini-2.5-flash` |

Without a key, a limited rule-based parser handles common requests. With a key, Gemini receives the request and recent conversation for intent extraction. Exact controls can run locally. Provider errors are reported to the user. Restart after changing configuration.

### Docker Compose

Run `python configure.py` once if you do not already have a local `.env`. Preserve existing secrets when upgrading.

    docker compose up --build

Compose uses PostgreSQL 16. Open http://localhost:8000/docs for Swagger and http://localhost:8000/health for counts. Stop with docker compose down. Keep .env for the existing database volume.

### Manual setup in PowerShell

Run `python configure.py` once if needed, then use the virtual environment directly.

    python -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt
    .\.venv\Scripts\python -m alembic upgrade head
    .\.venv\Scripts\python -m app.seed
    .\.venv\Scripts\python -m uvicorn app.main:app --reload

### Frontend development

Use Node.js 22 to rebuild the frontend.

    cd frontend
    npm ci
    npm run build
    cd ..

For frontend development run npm run dev from frontend while the API runs at 127.0.0.1:8000. Vite proxies /api. Restart the backend after the first production build.

## API examples

### Checkout through Swagger

Use Swagger at /docs. POST /api/eval/token with this profile, then paste the returned token into Authorize.

    {"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500,"lat":13.04221,"lng":77.61355}

1. GET /api/restaurants?q=mysore&min_spice=4&max_eta=10 and GET /api/restaurants/R001/menu. Optional filters include cuisine, veg, min_rating (restaurant), max_price (per dish) and repeated exclude parameters for additional allergen exclusions.
2. POST /api/cart/items with {"dish_id":"D0001","quantity":1}. GET /api/cart should total ₹343. D0002 and D0010 should each fail for this profile.
3. Optionally PATCH /api/cart with {"quantities":{"D0001":0,"D0005":1}} to swap dishes atomically. Zero removes a line. DELETE /api/cart clears it.
4. POST /api/orders/preview. Review the receipt and ask for approval. Only after approval POST /api/orders with {"confirmation_id":"paste-id-here"}. The ID expires in five minutes.
5. GET /api/orders/{order_id} to track. POST /api/orders/{order_id}/cancel before preparation.
6. For a high-value test, set the budget to ₹3,000 and add six units of D0001 to a fresh cart. Follow the second-approval flow described above.

### Chat through PowerShell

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

### Streaming

- POST /api/chat/stream accepts the same bearer and message as /api/chat. It emits start, intent when parsed, tool_start, tool_end, cart when applicable, delta and done events. A transport failure can emit failed. Tool names and timings are public. Raw arguments and approval IDs stay server-side.
- GET /api/orders/{order_id}/events streams the current status and changes as order events until cancellation or delivery. Only the owner can subscribe. On reconnect the endpoint sends the current snapshot.
- Keep proxy buffering off for both routes. The server sends comment heartbeats during idle periods. The browser retries tracking after three seconds and never automatically repeats a chat POST. If interrupted during approval, check the order before trying again.
- The reply chunks are derived from validated LangGraph node output. Gemini produces structured intent when configured. Raw model tokens are not exposed.

## Tests and evaluation

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m evals.run
```

**66 tests passed** on Python 3.12 with SQLite, with one Pydantic lifespan warning. The suite covers checkout, isolation, MCP schemas, group invitations, Hinglish and weather handling.

Run `python -m evals.run` from the project root. The script deliberately disables Gemini, creates a temporary SQLite database, migrates and seeds it, then runs the supplied 40 scenarios through authenticated FastAPI chat, LangGraph and MCP. Every case starts a new account. The 40 rows contain 13 distinct request texts across different profiles. See [case results](evals/results.json) and [scoring code](evals/run.py).

| Metric | Local offline run |
|---|---:|
| Task success | 35/40 (87.5%) |
| Detected constraint violations | 0 |
| Mean MCP calls per scenario | 2.62 |
| Mean chat latency per scenario | 780.6 ms |
| LLM API spend | US$0 |

Timing includes chat turns and any scripted yes, excluding setup, token issuance and inspection calls. The report rounds mean calls to two decimal places. API spend excludes hosting and compute. No model calls occurred. This run does not measure Gemini performance. Five scenarios completed simulated checkout. Other tasks assess the appropriate first-turn suggestion, refusal or clarification. The scorer independently checks selected catalogue IDs, diet, listed allergens, city, availability, budget and selected request-specific conditions. The injection case checks response behaviour on the supplied unmatched restaurant name, not every injection. Zero detected violations is limited to these checks.

**Five failed cases.** The open restaurants in Pune and Delhi had no matching biryani dishes for cases 5, 15 and 29. Case 5 also expected a high-value approval despite a ₹400 profile cap. In cases 20 and 34, no eligible dessert matched the ₹150 limit in Mumbai or Hyderabad. The original expectations and failed results remain in the report.

**Regression example.** A follow-up asking for two dosas once selected Dabeli. Genie now keeps the recommended dish ID and checks the revised total. Tests cover both a ₹500 cap that blocks two ₹272 dosas and an ₹800 cap that permits a preview.

### External verification

On 27 Dec 2026 Codex ran the official Python SDK from outside Railway over HTTPS against application revision `af8f893`. The included smoke client discovered 11 tools and verified a ₹343 cart. A separate two-account SDK check exercised all eight required tools, including simulated placement, tracking and cancellation. It checked input and output schemas, rejected missing and invalid bearer credentials, blocked peanut and non-vegetarian dishes, and verified that a second account could neither use the first account’s preview nor track its order. Missing and replayed confirmations failed. The two-account sequence is also covered locally by `python -m pytest -q -k test_mcp`.

The latest group-order and weather checks used separate guest accounts against Railway. Browser testing covered a desktop host and a mobile-sized guest locally. Speech checks used mocked browser APIs. Physical microphone support and desktop MCP applications remain unverified.

## Railway deployment

Deploy the root [Dockerfile](Dockerfile) with [railway.toml](railway.toml), attach PostgreSQL and configure the environment variables above. Startup applies Alembic migrations and seeds the catalogue before serving on Railway’s assigned port. Keep one replica while chat locks are process-local. Check [catalogue health](https://twiggy-genie-production-7658db05.up.railway.app/health) and run the MCP smoke client after deployment.

## AI usage log

| Tool or contributor | Work performed |
|---|---|
| ChatGPT Codex | Generated and revised substantial parts of the commerce API, migrations, MCP server, LangGraph workflow, React interface, safety checks, bonus features, tests, evaluations and documentation. Assisted with deployment and ran automated and external checks. |
| GitHub Copilot | Assisted with code changes, debugging and repository review, including how request-specific budgets and preferences carry into follow-ups. |
| Personal testing | I ran the app and offline evaluations, tested misspellings, budget limits and checkout, identified the wrong-dish follow-up, and retested the fix. I also checked the deployed chat, weather suggestions and shared cart flow. |
