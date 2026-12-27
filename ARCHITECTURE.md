# Twiggy

## System architecture

Twiggy runs as one FastAPI service on Render. The React website uses the
commerce API directly. Genie and external assistants use the same eight
MCP tools. Both paths reach the same Python services for cart and order checks.

```mermaid
flowchart TD
    Web["React website and floating chat"]
    Client["External MCP client"]
    Judge["Hackathon evaluator"]

    subgraph Render["Render · FastAPI service"]
        REST["Commerce API · /api"]
        Genie["Genie · /api/genie/chat"]
        Auth["OAuth login and consent"]
        Eval["POST /api/eval/token"]
        MCP["Streamable HTTP · /mcp<br/>Bearer authentication and 8 tools"]
        Commerce["Shared commerce services<br/>Search, cart, checkout and order tracking"]
        Policy["Diet, allergen, budget and restaurant checks"]
        Repo["Async PyMongo repositories"]
    end

    Web -->|Session JWT| REST
    Web -->|Chat message| Genie
    Genie -->|Streaming replies and tool calls| Web
    Genie <-->|Request planning| Model["NVIDIA Nemotron"]
    Genie -->|In-process MCP client| MCP
    Client <-->|Sign in and grant access| Auth
    Client -->|OAuth access token| MCP
    Judge <-->|Test profile and token| Eval
    Judge -->|Evaluation token| MCP
    REST --> Commerce
    MCP --> Commerce
    Commerce --> Policy
    Commerce --> Repo
    Repo --> DB[("MongoDB Atlas")]
    Genie -->|Conversation history| DB
    Auth -->|Clients and grants| DB
    Eval -->|Isolated user and session| DB
```

## How Genie confirms an order

OAuth grants tool access. The customer approves each checkout separately.
The preview binds the confirmation ID to the customer and cart snapshot.

```mermaid
sequenceDiagram
    actor User as Customer
    participant G as Genie
    participant M as MCP tools
    participant S as Order service
    participant DB as MongoDB Atlas
    User->>G: Order my cart
    G->>M: preview_order
    M->>S: Validate the cart and delivery address
    S->>DB: Store confirmation digest, snapshot and expiry
    S-->>M: Preview and confirmation ID
    M-->>G: Return preview and ID
    G-->>User: Show dishes, total and ETA
    User->>G: Confirm
    G->>M: place_order with confirmation ID
    M->>S: Check owner, expiry and current cart
    alt Invalid, expired or changed preview
        S-->>M: Reject placement
        M-->>G: Request a fresh preview
    else Valid confirmation
        opt Total above ₹2,000
            S-->>M: Second approval required
            M-->>G: Request another confirmation
            G-->>User: Confirm the high-value total again
            User->>G: Confirm again
            G->>M: Submit second approval
            M->>S: Revalidate checkout
        end
        S->>DB: Consume confirmation, create order and clear cart in one transaction
        S-->>M: Order ID and status
        M-->>G: Placement result
        G-->>User: Show order and tracking
    end
```

## Single-service hosting

The Vite production build calls /api on the current origin. FastAPI registers
website routes after the API, SDK and MCP endpoints. Browser routes return
the React entry point, /assets serves Vite bundles and root WebP paths serve
food images. The backend remains usable without a frontend build.
Production uses the Render HTTPS origin for OAuth and browser origin checks
unless explicitly configured. Keep one worker while approval state is local.

## Delegated MCP access

Twiggy uses the same canonical issuer, including its trailing slash, in
both discovery documents and client redirects. The response middleware
adds RFC 9207 issuer identification to SDK error redirects and consent
results. It leaves the internal sign-in redirect unchanged.

FastAPI hosts the MCP SDK OAuth handlers alongside the website APIs.
The consent page reuses Argon2 verification without creating a web session.
Public metadata clients use HTTPS documents with matching client IDs and
same-origin or explicitly trusted callbacks. Fetches check the destination
socket, prohibit redirects, and limit time, size and concurrency. Metadata
is cached for at most five minutes. Dynamic registration requires configured
callbacks unless the operator enables unverified clients. The consent screen
shows the actual destination. MongoDB stores registered clients
in oauth_clients and time-limited requests, codes and grants in oauth_grants.
A conditional update consumes a code or rotates a refresh token once.
Opaque credentials are looked up by digest. Each MCP request reloads the
owner from MongoDB and uses the same ContextVar as existing bearer calls.
The connector receives no website JWT. Order previews and confirmations
remain separate from permission to connect.

When a pronoun such as “it” has no unique dish reference and the cart
has items, the controller previews the entire versioned cart. The customer
must still confirm. Explicit dish IDs and ordinals retain selection behavior.

Hinglish discovery normalizes common menu questions before meal parsing.
Generic sweet dish requests use the Desserts cuisine. Named dishes with
additional words still go to the planner. Saved and chat filters still apply.

## Multi-restaurant cart

The shared cart service resolves each dish's restaurant when quoting the
whole cart. One address, combined budget, confirmation flow and simulated
order cover all items in a single city. The ETA assumes parallel deliveries
and uses the latest arrival. Each order line records its own restaurant.
The legacy summary ID and cuisine refer to the first restaurant.

## Language and meal ranking

agent/hinglish.py maps common Roman Hindi requests to the existing
controller commands before the model planner. Original messages remain in
conversation history. The controller consumes pending approvals and the
same commerce policy handles all writes. Fixed reply labels are localized.

agent/meals.py chooses an explicit meal or the current IST period for
time-based requests. app/services/meal_time.py defines the windows and
ranking. The search service ranks eligible dishes before pagination.
Names typical for a meal come first, then rating adjusted for delivery
time, price and ID. Late-night suggestions give ETA more weight.
Explicit ranking choices, such as lowest price, take precedence.

## Conversation food policy

The ordering controller extracts diet and allergen exclusions from user
messages. It saves them alongside the existing conversation context and
restores them with the chat. Starting a new chat clears these local rules.
They do not modify the profile or other conversations. Genie passes the
extra restrictions to menu queries, cart edits and preview_order. The MCP
handler copies the authenticated customer for that request. The commerce
policy checks the saved profile first, then any chat restrictions. The
approved snapshot includes the checked dish fields, and the transaction
still rejects a changed snapshot. Ordinary website checkout and external
clients do not inherit another conversation's restrictions.

The ordering controller recognizes current-cart checkout phrases before
the lookup planner. It sends a preview request without re-adding items.
An implicit reference to a dish already in the cart uses the cart version
returned by view_cart. Only the approval handler can submit a preview.

## Meal requests

The agent recognizes plain meal requests with structured budget, ETA,
diet, allergen and spice constraints in agent/meals.py. An unrecognized
dish, quantity or qualifier leaves interpretation to the model. The agent
still executes the authenticated MCP search. It turns whole-rupee "under"
limits into exclusive price bounds. Generic spice uses level 4, then 3
and 5 only when the preceding search has no dishes. Every retry keeps the
other filters. The catalogue has no calorie field. Genie discloses that
limitation for light meals. A vague opening request prompts a question
instead of letting a broad model search pick an arbitrary dish.

## Offline scoring and live evaluation

The evaluation runner creates a test-only FastAPI lifespan with a unique
database and uses the real HTTP routes over ASGITransport. Each case gets
its own token, model callback, MCP session and MongoDB conversation. Only
the profile and user text enter the exercise. After collection the scorer
joins the local trace to the v1 expectations by ID and writes reports.
Real customer records and the development database are outside the run.

## Website chat

GenieWidget lives alongside the routes inside the signed-in cart provider.
It mounts chat on first use and keeps it mounted while minimized or browsing.
Switching accounts unmounts the widget. The old /genie URL redirects home.
GenieChat uses useGenie to send authenticated fetch requests and read
server-sent events. GenieCart shares the application's CartContext. Tool
events invalidate account-scoped cart and order queries. The latest order
card subscribes to a separate status stream while the conversation is open.

FastAPI resolves the account before starting the stream. Each turn reopens
the owner's MongoDB history and passes the bearer to the existing /mcp route
through HTTPX ASGITransport. The terminal and web clients use the same
GenieAgent and ordering policy. The model receives no bearer. Tool results
are projected to display fields and React renders catalogue strings as text.

One active turn per account and chat is allowed within the API process.
Pending decisions are held in memory and consumed on the next turn only
when its reply_to matches the issuing turn. The commerce transaction
independently checks the preview and current cart. A restart or a worker
change requires a new preview. Multi-worker deployment needs shared
atomic approval storage and turn locking.

## Genie client

The terminal signs in through the normal customer login endpoint. A
CustomerSession keeps the rotating refresh cookie in memory in a separate
HTTP client. Its HTTPX auth hook refreshes within 30 seconds of access
expiry under a lock before sending a request to the configured /mcp URL.
Closing the terminal normally revokes its own session. Browser sessions
remain independent. Evaluation clients can still pass a bearer directly.

Simple favourites and cheapest-dish requests route directly to the existing
search_restaurants tool. The server obtains saved IDs from the authenticated
account. RestaurantService applies eligibility and sorting before pagination.
The agent distinguishes direct dish saves from options at saved restaurants.
Explicit saved-list requests use FavouriteService.list_saved through the
same MCP tool as discovery and fetch current bookmarks on each request.
This shares the website's source of truth and separates a restaurant saved
directly from a restaurant named as the source of a saved dish. Filtered
recommendations remain separate from bookmarks.

The terminal creates one GenieAgent per authenticated MCP connection.
GenieAgent.ask serializes turns with a lock, limits tool dispatches to eight
per turn and applies a 90-second timeout. The single Python controller
handles explicit edits, preview, approval, tracking and cancellation.
Nemotron plans discovery and clarification using the read-only tool set.
The controller alone can invoke write tools. It obtains live cart versions
before edits and discards pending actions on a different message. An edit
approval can lead to a preview, never directly to a purchase. A second-stage
preview always pauses again. Approvals do not survive a conversation switch.

MongoDB genie_turns stores one document per exchange. Owner and chat ID
scope reads and deletions. A recent index supports login recovery. Stored
context includes dish references, the latest order reference when available,
cart version and chat spending limit. Only the last six exchanges are loaded
as conversation context. Generated delivery addresses are masked in saved
preview replies. Credentials and approval handles are not part of this state.
Commerce data remains authoritative in MCP. The terminal uses the backend
database connection only for conversation persistence.

backend/agent/llm.py creates ChatNVIDIA on demand. For each user request,
connect_mcp creates a separate HTTP client and MCP session. It discovers
tool schemas from the authenticated server and closes both resources on exit.
The model receives schemas and tool results. Only the HTTP client receives
the customer's bearer credential. No LangGraph dependency is required.

## MCP transport and identity

Each FastAPI instance owns one FastMCP server and runs its session manager
inside the application lifespan. A Starlette route at /mcp sends only this
path through BearerAuth before entering the stateless SDK application. The
existing AuthService validates the JWT and checks the MongoDB session and user
on each request. The SDK keeps its local host and origin protections.

The wrapper sets a ContextVar for the verified customer and resets it in a
finally block. Tool handlers can call mcp_server.auth.current_customer() and
pass the result to shared commerce services. Never return the full customer
record or accept an owner ID from tool input.

FastAPI calls register_tools in backend/mcp_server/mcp_tool.py. Tool handlers
read FastAPI state after database startup. search_restaurants caps the
per-dish price and reuses combined search for diet, allergen and ETA checks.
The eight tools share REST's restaurant, cart and order services. The MCP
adapter maps domain exceptions to structured failures. A dish replacement
quotes and validates the proposed cart before one version-checked write.
Checkout reuses the transaction and the user-bound confirmation records.

## Frontend-first milestone

Both PATCH handlers pass the verified customer and a field-specific request to ProfileService. The repository filters by authenticated MongoDB ID and customer type. A single find_one_and_update applies only supplied fields, records server time and computes preference completion against the updated document. Literal expressions prevent submitted strings from being evaluated as field references. The response uses the same allowlist as GET /api/profile. The frontend updates the per-user query and in-memory session identity after success.

The Account page reads GET /api/profile through TanStack Query. Its cache key includes the signed-in user ID. The API accepts only the verified bearer identity for ownership. Both /api/auth/me and /api/profile reuse current_customer, which checks the JWT and session and loads one password-excluded customer document. The former returns the short public identity via current_user. The latter uses a separate allowlist for account and nested address fields.

App.tsx gates all routes except sign-in and registration. Registration creates a customer without a session. SessionProvider waits for restoration before rendering a private route, keeps the JWT in memory, coordinates refresh across tabs and clears cached data on logout.

AuthService verifies Argon2 credentials before issuing a JWT and random HttpOnly cookie. Sessions records a token digest, user ID and absolute expiry. A conditional update rotates that digest. The current_user dependency checks the JWT and active session before returning user information. Future private APIs must use that dependency. The frontend gate controls navigation only.

The FastAPI lifespan opens one async MongoDB client per worker, verifies the unique email index and closes the client on shutdown. Pydantic validates the request. RegistrationService normalizes the email, runs Argon2 in a bounded thread pool and builds the document. Users inserts it once. A database uniqueness conflict becomes HTTP 409. The response schema allowlists four fields. Registration throttling is local to the worker.

Checkout and history screens consume typed view models from orders.ts. OrderSummary is shared between preview and receipt. The backend will supply amounts, eligibility, confirmation stages, timestamps and order history. The local countdown only limits interaction. There is no browser-side order simulator.

React Router holds city and filters in the URL through useBrowse. RestaurantSearch
uses a customer-specific query and API_BASE_URL. Database settings stay on the server.

main.py owns all HTTP path and method registrations. Each registration binds a
function in auth_routes.py, profile_routes.py, address_routes.py or restaurant_routes.py.
The GET /api/restaurants handler in restaurant_routes.py delegates to RestaurantService.
The repository reads one indexed city and batches candidate dishes by restaurant ID.
With 20 restaurants and 500 dishes per city in v1, Python can filter each dish,
group matches and sort before pagination without a database call per restaurant.
Search ignores descriptions. Saved dietary limits and allergen exclusions combine
with requested filters on each individual dish.

Delivery uses the default address coordinates in the requested city, falling back
to the fixed city centre in services/delivery.py. Travel minutes equal the ceiling
of Haversine kilometres times 60 divided by TRAVEL_KMPH (default 25).
Listing ETA adds the shortest eligible preparation time. Rounding the displayed
distance does not affect ETA. The cheapest match may have a different prep time.

A modular monolith keeps all financial and dietary decisions in Python. No payment is processed.

## Storage

EvaluationService creates a fresh customer ID marked is_evaluation for every
request. Password login excludes these records. Bearer validation uses the
normal session checks and customer ownership filters. The simulated address
uses the same fixed city coordinates as discovery. Session expiration does not
delete customer records. Deployments outside evaluation should disable this route.
Liveness is process-only. Readiness pings the worker's existing MongoDB client.

FavouriteService reads item IDs by authenticated user ID, batches dish and
restaurant lookups and applies the same delivery and restriction logic as menus.
Only explicitly saved restaurants appear in the restaurant list.
Writes use the verified user ID and catalogue ID as a unique pair. Saving
validates the item and uses an upsert. Removal deletes only that pair.
All heart controls use the same customer-specific TanStack Query cache.

The carts collection has a unique user_id index. Each document keeps an ID,
restaurant ID, quantity map, budget approval metadata, timestamps and a version.
CartService reloads catalogue prices, policy inputs and delivery estimates for
each request. Writes compare the customer ID and version in one MongoDB update,
including restaurant replacement. Clearing preserves the version history counter.
An initial insert race returns CART_CHANGED to the losing request.

Budget and replacement prompts use a five-minute signed token scoped to the
cart audience, customer, version, restaurant, line quantities, prices, budget
and replacement flag. Successful writes advance the version. Cart approvals
are independent of checkout confirmations.

OrderService snapshots the selected address, current customer restrictions,
restaurant, items, prices, budget, ETA and cart version. MongoDB keeps a digest
of the five-minute confirmation ID. Placement verifies ownership and expiration,
locks the customer document and rebuilds the snapshot inside a transaction.
For high totals a first approval rotates the digest without extending expiry.
Final approval consumes the confirmation, clears the versioned cart and inserts
one order in a single transaction. A unique confirmation reference protects
against duplicates. A replica set or sharded cluster is required.

Each order stores a timestamped simulation schedule. History, receipt and
tracking reads persist any missed transitions using a conditional status update.
Cancellation also checks the preparation deadline against database time.
Cancelled orders never advance. The UI polls active details every three seconds
and active history pages every five seconds.

Discovery uses restaurant_routes.py and RestaurantService for all seven reads.
Combined search groups eligible dishes and restaurants in the same pass. Menu
and direct dish views include restriction reasons from food_policy.py. The
repository reads supported cities with distinct and resolves the original IDs
against indexed collections. Restaurant and dish projections omit free text
descriptions. The frontend validates the response with Zod before rendering.

GET /api/addresses reuses the customer document loaded by current_customer.
AddressBook limits the response to the embedded addresses and default ID.
Profile inherits these fields. Both React queries share the same Zod address schema.

AddressService resolves IDs within the authenticated customer and selects one
default whenever entries remain. Users.save_addresses matches both original address
fields and the customer identity before writing the list and default in one update.
Overlapping writes that change this snapshot return 409. This check covers changes
during a request, not edits made before the request began.

The importer validates both JSON arrays before connecting. MongoDB generates internal
_id values. Unique id indexes preserve the competition identifiers. Each dish references
restaurants.id through restaurant_id. The importer enforces the relationship and adds
GeoJSON points in longitude, latitude order. Spice level 0 exists in v1 and is retained.
Catalogue descriptions remain untrusted data. Intents and CSV files stay outside MongoDB.

The six other collections reserve unique normalized user email, one cart per user,
one order per confirmation reference, unique session and confirmation token hashes,
and unique favourite items per user. Expiry indexes clean up old documents.
Future services must check expiration and ownership on every relevant operation.
