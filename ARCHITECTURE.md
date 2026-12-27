# Twiggy Genie architecture

```mermaid
flowchart TD
    Client --> FastAPI
    FastAPI --> Auth[Argon2 and JWT]
    Auth --> SQLAlchemy
    Seed[JSON importer] --> SQLAlchemy
    SQLAlchemy --> DB[(PostgreSQL or local SQLite)]
```

Users store the profile directly. Evaluation users have no email or password. Each authenticated profile operation resolves the token subject to a user in the current request session. JWTs expire after 24 hours. There is no session revocation yet.

Restaurants have many dishes through dishes.restaurant_id. Catalogue IDs are preserved. The importer validates counts and updates rows by ID in one transaction. Restaurant descriptions remain untrusted data and must stay out of future agent prompts.

SQLite makes local checks possible without a database service. A PostgreSQL smoke test verified a sequential order flow. The concurrency regression suite currently uses SQLite. Genie and external MCP clients share commerce policies. LangGraph pauses for checkout approval and the database enforces single-use confirmations.

## Production topology

Railway serves the compiled React assets, FastAPI routes and Streamable HTTP endpoint from one application service. The service uses PostgreSQL for commerce and LangGraph checkpoints. Local SQLite is selected by the local launcher. Keep one application worker until chat turns can be serialized across processes.

```mermaid
flowchart TD
    Web[React chat] -->|POST /api/chat/stream| Graph[LangGraph]
    Graph -->|Structured intent| Gemini[Gemini via LangChain]
    Graph -->|In-process SDK client| MCP[FastMCP]
    External[External MCP client] -->|HTTPS /mcp with bearer| MCP
    MCP --> Commerce[Commerce policies]
    Web -->|Menu and cart REST| Commerce
    Commerce --> DB[(PostgreSQL)]
    Graph -->|Checkpoints| DB
```

A recommendation stores the selected dish ID. A follow-up such as “make it twice and add it” rechecks the same ID against the catalogue, remaining budget and dietary limits. An unavailable choice triggers a question. The graph cannot silently use a cheaper dish for that follow-up.

Genie waits for an explicit reply at the checkout interrupt. An external client must present the preview and collect consent itself. The commerce service verifies a user-bound, single-use confirmation against a cart snapshot with a five-minute expiry. It requires another challenge above ₹2,000. A confirmation ID proves a valid preview exists, but cannot prove that an external client displayed it to a human.

## Commerce
FastAPI resolves the bearer principal and passes that user and database session into app/commerce.py. Search returns allowlisted fields only. Descriptions are excluded. Restaurant availability uses the dataset is_open flag. ETA uses the slowest dish prep time plus rounded-up Haversine travel at 25 km/h. Both coordinates are optional together. Text addresses are stored without geocoding. Missing coordinates use a fixed city centre.

Each user has one single-restaurant cart row with JSON quantities, preview snapshot, expiry and optional challenge. Writes serialize through the user row. A successful checkout rechecks current dishes and restaurant, inserts an immutable receipt into orders and clears the cart and confirmation in one transaction. The order status simulator computes a state from elapsed time on read, advancing every 30 seconds independent of quoted ETA. Cancellation persists separately. This design avoids a background worker and survives restarts. JSON simplifies atomic updates but limits line-level reporting.

## MCP transport
```mermaid
flowchart TD
    Client[External client or Genie] --> Route[Streamable HTTP /mcp]
    Route --> Auth[Verify bearer and resolve user]
    Auth --> SDK[FastMCP tool dispatch]
    SDK --> Services[Shared commerce services]
    REST[REST routes] --> Services
    Services --> DB[(SQLAlchemy)]
```

The ASGI endpoint verifies the bearer before MCP initialization and every subsequent request. Only the request scope carries the resolved user ID. Tool handlers open short-lived database sessions in a worker thread. Stateless HTTP permits different workers to serve successive calls because cart and checkout state lives in the database. The SDK session manager runs inside FastAPI lifespan. JSON responses use Streamable HTTP, separate from chat streaming.

Pydantic outputs omit profile coordinates, address and raw restaurant descriptions. Only order previews and second approval challenges return their respective opaque credentials. A tool error must stop the dependent action. A client must obtain real human approval since the server can verify valid IDs but cannot observe a conversation in another assistant.

## Genie agent
```mermaid
flowchart TD
  Input[Authenticated chat turn] --> Route{Pending approval?}
  Route -->|No| Intent[LangChain structured intent or offline parser]
  Intent --> Act[Choose and call MCP tools]
  Act -->|Preview| Gate[LangGraph interrupt]
  Route -->|Yes| Gate
  Gate -->|Edit| Intent
  Gate -->|Explicit yes| Place[Place order via MCP]
  Place -->|Second approval required| Gate
  Gate -->|No| End[Return reply]
  Place -->|Placed| End
  Act -->|Answer or clarification| End
```

The model proposes a typed intent and has no place_order action. The graph selects tools through LangChain MCP adapters using an authenticated in-process Streamable HTTP session on /mcp. The approval node does no work before interrupt so resume cannot replay an addition. Confirmation IDs stay in private checkpoints. Chat replies expose only tool names and public cart data. Saved diet, allergens and budget are enforced by commerce services. Extra conversational constraints depend on correct interpretation and are applied by the graph.

A single conversation per account matches the single cart. Checkpoints use AsyncPostgresSaver under PostgreSQL and a separate SQLite file locally. Protect checkpoint storage because it includes messages and transient approval IDs. The last four completed turns are passed to interpretation. Different devices share the same thread. Use a single application worker for this version. Per-process locks serialize chat turns but do not coordinate separate replicas. The commerce database still controls single-use checkout. Plan checkpoint retention, distributed coordination and cleanup before scaling.

## Web client
The React client talks to same-origin REST endpoints. Direct menu browsing and cart changes use commerce routes. Chat and the Review order button both reach POST /api/chat/stream. The UI never holds a preview credential and sends explicit approval as a new chat turn. After a chat mutation it refreshes the cart from the database. The current bearer and last order ID live in sessionStorage. A reload clears visible chat bubbles but preserves the server-side conversation for the token. The UI updates the cart from tool results and shows order changes in the conversation.

## Streaming lifecycle
A request-local queue connects graph execution to an SSE generator. Tool events bracket real MCP invocations. Only selected graph updates are published. The final checkpoint controls whether approval buttons appear. The JSON chat API stays available. A disconnect cancels the stream producer but cannot roll back an already committed order.

The client uses fetch with bearer headers and a UTF-8 streaming decoder. The tracking stream verifies ownership before starting, then uses short-lived database sessions once per second to read the simulator. It emits only changed states and heartbeats. This costs one lookup per active viewer per second. At higher scale, replace polling inside the server with notifications. On reconnect the client deduplicates the latest status. Missed intermediate states are not replayed.

## Preferences and speech
The favourite tool looks at up to 100 non-cancelled orders for the authenticated user, counts dish occurrences in delivered orders and checks current availability, diet and price. Suggestions return through the normal catalogue search, where chat constraints are applied. No embeddings or extra profile service are needed. Time suggestions use the Asia/Kolkata clock. Voice input only fills the composer. It cannot send a checkout command without an explicit user action.

## Shared carts

An authenticated host can issue one random link per nonempty cart. The URL fragment carries the invitation, separate from login credentials. The server stores a SHA-256 digest and expiry on the cart. A friend presents the code in a POST body with their own authentication. The guest menu returns the restaurant, city, total and eligible choices without the host address, cart credentials or order history. Each contribution is one serving from the selected restaurant. Both profiles filter added dishes. The guest budget limits the individual dish and the host budget limits the entire basket. The host lock serializes changes with normal commerce operations. Every edit invalidates checkout approval. Clearing the basket, updating the host profile, closing the link or completing checkout revokes the invitation. There are no individual payments or guest checkout rights.

## Weather ranking

The graph obtains eligible options through MCP first. For a weather recommendation it sends only the configured city centre and requested measurement names to Open-Meteo. A process-local cache keeps successful results for ten minutes and failures for thirty seconds. Rain or temperatures below 20°C favour warm dishes. At 30°C or above in dry conditions it favours lighter or cool options. No eligible weather match falls back to ordinary ranking. The service cannot override dietary filters or initiate checkout.
