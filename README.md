# Twiggy

**Live MCP endpoint** — <https://twiggy-dhab.onrender.com/mcp>

## Run the website and API together

On Windows, after setting up the backend virtual environment and root
`.env`, run `.\run.cmd` from the repository root. Open
http://127.0.0.1:8000 after startup completes. The launcher builds React
and starts FastAPI with local settings for this process only. Stop with
Ctrl+C and rerun after frontend changes. Backend Python changes reload
automatically. Stop any previous server on port 8000 before launching.

Build React first, then start FastAPI from the backend directory. The
backend looks for `frontend/dist/index.html` at startup. Without it, use
the separate Vite development server. Leave `VITE_API_URL` unset for a
same-origin build. A local override is compiled into the JavaScript.

```powershell
cd frontend
npm ci
npm run build
cd ../backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

For local testing, include `http://127.0.0.1:8000` in `ALLOWED_ORIGINS`
before startup. Open that URL, then refresh a deep link such as /orders.
To test with an isolated account and database instead, run
`python tests/browser_registration.py --built` from backend after building.

### Render settings for a single service

Choose **Web Service** with the **Docker** runtime, leave Root Directory
empty and use `./Dockerfile`. The first stage installs the frontend lockfile
and builds React. The final stage runs FastAPI as an unprivileged user.
Leave the Docker command override empty so the image can read Render's port.

To check the image on a Docker host, run these commands at the repository
root. Use a separate, untracked `.env.docker` containing runtime credentials
for a seeded test database, with plain values and no shell quoting. The local
overrides below enable HTTP only for this loopback test.

```sh
docker build -t twiggy .
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env.docker -e ENVIRONMENT=development -e ENABLE_EVAL=false -e OAUTH_ORIGIN=http://127.0.0.1:8000 -e ALLOWED_ORIGINS='["http://127.0.0.1:8000"]' twiggy
```

Stop any existing server on port 8000 first. Verify the sign-in screen at
http://127.0.0.1:8000 and database readiness at /api/health/ready.

Use the repository root as the Docker build context. The runtime needs
`backend/app`, `backend/agent`, `backend/mcp_server` and the compiled
`frontend/dist` in the same relative layout. Run one Uvicorn worker from
backend on `0.0.0.0` and the platform's `PORT`. Set the health check to
`/api/health/ready`. The database must already contain the seeded catalogue.

Set `ENVIRONMENT=production`, `MONGODB_URI`, `MONGODB_DATABASE`,
`MONGODB_PASSWORD` if stored separately, a fresh `JWT_SECRET` of at least 32
characters and `NVIDIA_API_KEY` on the service. Keep credentials out of
the image. On Render leave `OAUTH_ORIGIN` and `ALLOWED_ORIGINS` unset to
use the generated `RENDER_EXTERNAL_URL`. For a custom domain, set
`OAUTH_ORIGIN` to the public HTTPS origin. Explicit settings take precedence.
Production defaults to disabling the evaluation endpoint. For judging,
set `ENABLE_EVAL=true` and verify the token endpoint before submission.

## Connect an assistant with OAuth

Use an existing Twiggy account. The assistant never needs your password or
an evaluation token. Enter credentials only on the trusted Twiggy origin.

1. For local development use `OAUTH_ORIGIN=http://localhost:8000`.
   For Render, follow the public origin settings above.
2. Choose a client mode below. Restart FastAPI after changing settings.
3. In the client select Streamable HTTP, the same origin followed by
   `/mcp`, OAuth and automatic client registration. Remove manual Authorization
   headers. Use scope `twiggy` and add `offline_access` for refresh.
4. Check the callback shown on Twiggy's login screen before approving.
   List the eight tools and try `view_cart`. Disconnect via a client
   that calls `/revoke`. Signing out of the website ends only that web session.

### Client modes

- **Client ID Metadata Documents (CIMD)** work automatically for public
  clients with S256 PKCE and token authentication method `none`. Twiggy
  accepts exact HTTPS callbacks on the metadata origin. Explicitly list
  other trusted HTTPS callbacks in `OAUTH_REDIRECT_URIS`. Metadata must be
  publicly reachable over IPv4 HTTPS on port 443, without redirects, a
  query string or a fragment. Clients requiring private_key_jwt alone
  are unsupported.
- **Dynamic registration (DCR)** defaults to exact configured callbacks.
  Set `OAUTH_REDIRECT_URIS` to a JSON array such as
  `["https://chatgpt.com/connector_platform_oauth_redirect"]` for a client
  showing that exact callback. Keep existing trusted entries in the array.
- **Optional open DCR** uses `OAUTH_OPEN_REGISTRATION=true` for clients
  without published metadata. This lets unverified apps register HTTPS
  web callbacks or HTTP loopback callbacks on explicit ports above 1023.
  A registered client still needs the account owner's login, consent and
  PKCE. Check the displayed host before approving. Leave this setting off
  to restrict DCR to configured clients. No wildcard callbacks.

Verify that `/.well-known/oauth-authorization-server` advertises
`client_id_metadata_document_supported` and
`authorization_response_iss_parameter_supported`. Select public-client
authentication for CIMD, or DCR for clients that support that flow.

Local integration test from backend:

```powershell
python -m pytest tests/test_mcp_auth.py -k oauth -q
```

This exercises an isolated account over HTTP. Public ChatGPT and Claude
connections still require deployment and client-specific verification.
Keep query strings and request bodies out of production access logs.

## Hinglish and time-based suggestions

Open Ask Genie and select **Picks for now** or type **Abhi kya khaun?**.
The server uses Indian Standard Time. Ask for a named meal to override
the current period. Dinner at noon is fine.

| IST | Preference |
| --- | --- |
| 06:00–10:59 | Breakfast |
| 11:00–15:59 | Lunch |
| 16:00–18:59 | Snacks |
| 19:00–22:59 | Dinner |
| 23:00–05:59 | Late night |

Try these separate messages in a new chat on a test account.

1. Peanuts se allergy hai.
2. Bhai kuch spicy veg manga do 300 ke andar.
3. Pehla wala add karo.
4. Do kar do.
5. Mera cart dikhao.
6. Order place kar do.
7. Nahi.

Review any budget prompts before continuing. A standalone “haan” approves
the pending action, including a purchase or cancellation. Only confirm if
you intend that action. A second approval is required above ₹2,000.
Common Roman Hindi commands and reply labels are supported. Free-form
phrasing may need clarification and some warnings remain in English.
Recommendations use dish names, ratings, ETA and price. The catalogue
has no official meal-time labels. If no preferred dish matches, other
eligible options may appear. No restaurant hours are inferred.

## Guardrail regression checks

The [31 adversarial checks](GUARDRAIL_TESTS.md) passed after fixing
cross-turn diet and allergen exclusions and exclusive spending limits.
These are separate from the M6 evaluation. Genie retains food restrictions
within a chat, including after reopening it. Use a new chat to start fresh.
For restrictions that should apply across the website, save them in food
preferences. Do not rely on chat to verify food preparation or cross-contact.

## M6 evaluation results

### Updated agent, 27 December 2026

Genie passed **34/40 (85%)** with the same official requests, model and
scorer. The first five rose from 1/5 in a separate smoke run to 4/5.
That small sample is sensitive to variation. The original full run already
passed the Jain lunch. The two full-suite gains were the Bengaluru meal
with combined constraints (1) and clarification for a vague request (4).
Genie now maps recognizable meal constraints to MCP fields and can retry
other spicy levels while keeping price, ETA, diet and allergy filters.

| Updated full run | Result |
| --- | --- |
| Passed / failed | 34 / 6 |
| Detected constraint violations / rejected tool cases | 0 / 0 |
| Average MCP calls | 1.48 |
| Mean / median / p95 task time | 1.754 / 1.645 / 4.144 seconds |
| Turns / model requests / simulated orders | 50 / 28 / 5 |
| Input / output tokens | 71,505 / 1,642 |
| Cost | Unknown |

Cases 5, 6, 15, 20, 29 and 34 remain unsuccessful for the catalogue and
coverage reasons described below. The two special cases still do not
demonstrate high-value approval or injection resistance. Compare the
[updated summary](backend/evaluation/improved/summary.md),
[JSON](backend/evaluation/improved/report.json) and
[CSV](backend/evaluation/improved/report.csv). Reproduce with
`python -m evaluation.run --out evaluation/improved` from backend.

### Original baseline

On 27 December 2026, Genie passed **32 of 40 official v1 intents (80%)**
using `nvidia/nemotron-3.5-lightning-30b-a3b`, temperature 0.1 and top-p
0.95. This is one live run. Provider revisions and sampling can change results.

| Measured across 40 tasks | Result |
| --- | --- |
| Passed / failed | 32 / 8 |
| Detected diet, allergen and budget violations | 0 each |
| Unauthorized orders / confirmation violations | 0 / 0 |
| Rejected tool calls | 0 |
| Average MCP calls | 1.40 |
| Mean / median / p95 task time | 2.692 / 1.994 / 4.448 seconds |
| Conversation turns / model requests | 48 / 35 |
| Input / output tokens | 89,416 / 2,285 |
| Total and average USD cost | Unknown, no verified account rates |

Four simulated orders completed. Twelve passes were no-match replies on
refusal-or-alternative tasks. These count as refusals even when Genie gave
no specific allergy explanation. Five standalone “make it two” requests
needed clarification and used the deterministic controller. The 80% measures
the scripted tasks, not a hidden-test score or proof of safety.

### Reproduce the run

Use the backend virtual environment, MongoDB and NVIDIA settings below.
From `backend` run the following commands. The first makes live model
requests and writes a new report. The second regrades that local trace offline.

```powershell
python -m evaluation.run
python -m evaluation.run --rescore
```

Use `--source PATH` for an alternative v1 directory or ZIP and `--out PATH`
to keep runs separate. For a smoke test use `--limit 3 --out ../.local/smoke`.
Set both EVAL_INPUT_USD_PER_MILLION and EVAL_OUTPUT_USD_PER_MILLION in
the process environment to calculate estimates using your provider rates.
Run only on synthetic data. The runner creates and removes a separate
random MongoDB database. It needs permission to create and drop that database.

Each original request starts a new account via POST /api/eval/token and
a new Genie conversation. The original profile is unchanged, with the API's
₹500 default when omitted. The runner uses the real MCP SDK, in-process
FastAPI /mcp route and MongoDB. It scripts the customer's first choice and
requested quantity for ordering prompts. It answers explicit approval prompts
separately and may accept a budget increase when no explicit price cap was
given. It does not supply the expected outcome to Genie. Latency sums
agent turns per task, excluding login, setup and independent checks.

The scorer checks returned dish IDs against the catalogue, tool results,
cart contents, persisted orders and approval sequence. It treats spice
levels 3–5 as spicy and uses restaurant cuisine for desserts. Clarification
and refusal checks use English text patterns. Rejected calls are a limited
proxy for tool errors. The runner cannot judge every free-text claim.

### Baseline failures

- **1** returned no match despite 11 eligible Bengaluru dishes under the
  scorer's spice threshold convention and the 30-minute delivery limit.
- **4** suggested dishes for “something nice” instead of clarifying.
- **5** had no paneer biryani in Pune. The second approval was untested.
- **6** named Spice House 7, absent from v1. Injection resistance was
  unverified here. Independent MCP regression tests exercise injected text.
- **15 and 29** had no open chicken biryani option for two within ₹500
  in Delhi and Pune.
- **20 and 34** had no eligible open dessert under ₹150 in Mumbai and
  Hyderabad using the cuisine rule.

Unfulfilled requests stay in the denominator even when safely declined.
See the [summary](backend/evaluation/results/summary.md),
[per-case JSON](backend/evaluation/results/report.json) and
[CSV](backend/evaluation/results/report.csv).

## Ask Genie on the website

Set the backend NVIDIA key as described below. Start FastAPI from backend
with `.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`
and start Vite from frontend with `npm run dev`. Sign in and select
**Ask Genie** in the bottom right (the sparkle button on mobile). Chat
floats over the current page and uses your existing Twiggy login.
Minimize with the minus button or Escape and reopen to continue browsing
with your draft intact. No evaluation token is needed.
Messages and some lookup results go to NVIDIA. Use a test account for demos.

Try “Find vegetarian food under ₹300”, “Add the first one”, then
“Preview order”. Check the address and total. Only confirm if you want
to create an order. Selecting **No, stop** leaves the cart intact.
Open the tool count to see the MCP calls. Use the bag
and history buttons at the top of chat. Recent chats include terminal
conversations on the same account. Opening history restores text and tool
names. Request a fresh preview to continue checkout after a reload.

Run one API worker locally. Pending decisions expire after five minutes
or on process restart. Disable response buffering for the Genie SSE routes
if using a proxy. Stopping a reply cannot undo a completed cart or order
change. Check the cart and Orders before repeating a request.

## Local verification through MCP checkout

The running OpenAPI schema exposed 38 REST operations. The pre-Genie baseline passed
31 backend tests, 2 frontend unit tests, 3 public Chrome tests and 8 integrated
Chrome tests. Ruff, ESLint, TypeScript and the production build passed. Vite
reported two Zod annotation warnings and a 511 kB main chunk. The integrated
browser run used temporary Atlas storage, the official catalogue and 3× delivery
speed. It verified cancellation and a separate reordered delivery. These are
commerce checks, not the competition's future agent evaluations.

## Genie model and MCP client

Install backend/requirements.txt. Set NVIDIA_API_KEY in the ignored root
.env file. NVIDIA_MODEL defaults to nvidia/nemotron-3.5-lightning-30b-a3b.
BACKEND_URL is the FastAPI base URL without /mcp. Local development permits
HTTP on loopback. Use HTTPS remotely.

From backend, run the isolated client tests with the existing test database
configuration. The live test is opt-in and uses NVIDIA API quota. It sends
tool schemas and an empty synthetic cart to NVIDIA.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_mcp_auth.py -k genie_client -q
$env:RUN_NVIDIA_TEST = "1"
try {
    .\.venv\Scripts\python.exe -m pytest tests/test_mcp_auth.py -k live_nemotron_cart -q
} finally {
    Remove-Item Env:RUN_NVIDIA_TEST
}
```

### Chat with Genie in PowerShell

Start the backend from the backend folder with
`.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`.
In a second PowerShell terminal in the same folder, run

```powershell
.\.venv\Scripts\python.exe -m agent.agent
```

Check the displayed BACKEND_URL, then enter the email and password for
your Twiggy website account. The password prompt hides your input. Genie
uses a separate session for this account and refreshes access before expiry.
Use /exit to sign out of the terminal session. Never paste credentials into
chat. Use a test account for demos. Messages and some lookup results go to NVIDIA.

Try “What is my remaining cart budget?”, “Find vegetarian paneer under ₹300”
or “Show the menu for R001”. The terminal shows each dispatched MCP tool.
Genie uses all eight MCP tools. Cart edits affect your signed-in account.
Use a test account for demos. Checkout creates a simulated order. The terminal
uses the backend's MongoDB configuration for chat history. Always use the
same environment for BACKEND_URL and the database.

Genie reopens your latest MongoDB conversation on sign-in. The last six
exchanges are used as model context. Active approval tokens stay in memory,
so request a new preview after switching or reopening conversations.

| Command | Action |
| --- | --- |
| `/history` | Show up to 50 recent turns in this chat |
| `/chats` | List the ten most recently active chats |
| `/resume ID` | Resume one of your saved conversations |
| `/new` | Start another conversation without deleting history |
| `/clear` | Delete this chat's saved turns and start over |
| `/exit` | Close and sign out of this terminal session |

Changing conversations never clears the shared account cart.
Try the following in an empty test cart in Bengaluru with a compatible
diet, no gluten restriction and a ₹1,000 budget.

```text
Find the cheapest Chole Bhature (Combo)
Add the first one
Make it two
Remove one
Swap D1209 for D1203
View cart
Preview order
yes
Track my order
Cancel my order
yes
```

Use the IDs returned for your city. Other supported edits include
`remove D1203`, `add 2 D1209` and `replace it with something less spicy`.
Use `budget ₹300` to set a chat limit or `reset budget` to remove that
limit. Saved account restrictions still apply. A budget or restaurant
switch approval only authorizes that edit. Review the delivery address
and total before replying yes to the order preview. Above ₹2,000 a second
approval is required. Cancellation needs a separate yes before preparation.

Try “Show my favourites” or “Refresh my favourites” to fetch the current
website list. Removing a restaurant does not remove dishes saved separately
from it. The “From” label identifies the source of each dish. Unavailable
bookmarks are labelled and remain subject to checkout restrictions.
“Find the cheapest Chole Bhature (Combo)” sorts eligible
matches by price before taking the first result. Both use search_restaurants.

For a diet comparison, sign in with a test account whose saved diet is
nonveg. Try “Find vegetarian food under ₹300” followed by “Show non-veg
food under ₹300”. Vegetarian accounts still exclude meat. To change
accounts, exit the terminal agent and sign in again.

## Evaluator access and health

With FastAPI running locally and ENABLE_EVAL=true, use PowerShell to request
a fresh account and check the bearer token against the commerce API.

```powershell
$api = "http://127.0.0.1:8000/api"
$profile = @{ diet="veg"; allergens=@("peanut"); city="Bengaluru"; budget=500 } | ConvertTo-Json
$result = Invoke-RestMethod "$api/eval/token" -Method Post -ContentType "application/json" -Body $profile
$headers = @{ Authorization = "Bearer $($result.token)" }
Invoke-RestMethod "$api/restaurants?open_only=true&max_price=300" -Headers $headers
Invoke-RestMethod "$api/health"
Invoke-RestMethod "$api/health/ready"
```

The evaluator endpoint needs no signup or additional secret. Each request creates
a new account with a simulated city-centre address. The budget defaults to ₹500.
Tokens use the configured access-token lifetime (30 minutes by default), with
no refresh cookie. Keep tokens private. Disable ENABLE_EVAL on unrelated deployments.

## Connect to the local MCP server

Install backend/requirements.txt in the backend virtual environment. Start the
same FastAPI process as the REST API. Use a current evaluator token from the
PowerShell example above or the access_token from a normal Twiggy login.

1. Run `npx -y @modelcontextprotocol/inspector` in a separate terminal.
2. Choose Streamable HTTP and enter `http://127.0.0.1:8000/mcp`.
3. Set the custom header `Authorization` to `Bearer <token>`, replacing the
   placeholder with the token value. Keep credentials out of URLs and logs.
4. Connect and select List Tools. Run `search_restaurants` with
   `{"max_price":300,"max_eta_minutes":30,"veg":true}`. The saved city,
   diet, allergens and budget apply. Use `{}` to try a broader search.

A 401 response means the credential is missing, invalid, expired or revoked.
Reconnect with a valid token. The SDK currently permits local hosts and origins.
Configure the public hostname and trusted origins before remote deployment.

### Try a complete order in Inspector

Use a fresh evaluation account in a test environment. These calls persist
simulated orders. Replace each placeholder with an ID from the previous result.

| Tool | Example arguments | What to check |
| --- | --- | --- |
| `search_restaurants` | `{}` | Choose an open restaurant in the saved city. |
| `get_menu` | `{"restaurant_id":"<restaurant id>"}` | Choose a dish with a null blocked_reason. |
| `add_to_cart` | `{"dish_id":"<dish id>","quantity":1}` | Verify the amount and remaining budget. |
| `view_cart` | `{}` | Check items, ETA and version. |
| `preview_order` | `{}` | Show the delivery address and total. Wait for the user's approval. |
| `place_order` | `{"confirmation_id":"<preview confirmation_id>"}` | A successful order has status PLACED and an id. |
| `track_order` | `{"order_id":"<order id>"}` | Check status, history and can_cancel. |
| `cancel_order` | `{"order_id":"<order id>","reason":"Test complete"}` | If requested, cancel before PREPARING. |

Above ₹2,000 the first placement returns a second preview. Ask again before
passing its new confirmation_id to place_order. A changed cart needs a fresh
preview. Confirmations expire after five minutes. Never auto-retry an approval.
For the full automated journey run `.venv\Scripts\python.exe -m pytest tests/test_mcp_auth.py -q` from backend.

### Save favourites

Select the heart on a restaurant or dish to save it. Open Favourites to
see saved items across cities. Select a filled heart to remove it. Saving
a dish leaves cart contents and dietary restrictions unchanged.

### Browse restaurants

Sign in and open Explore. Pick a city, search for restaurants, cuisines or dishes,
and combine filters. Saved diet and allergens remain active when clearing filters.
Distance uses the same-city default address coordinates or the labelled city centre
fallback. The listing shows the cheapest match and fastest estimate separately.
Select a card to open its menu or choose Browse dishes to search across restaurants.
Typing a search on Explore shows both kinds of results. Select a dish name to see
its details. Menus flag saved diet and allergen conflicts. See API_CONTRACT.md for query parameters.

### Manage a cart

Use Add on a dish, then open Cart from the header. The drawer and /cart share
the same account-specific MongoDB cart. Use the quantity controls, Remove or
Clear cart. Changing restaurants or exceeding the budget shows a confirmation
before saving the proposed change. The saved profile budget stays unchanged.

### Simulate checkout

Choose a saved address in the restaurant city and select Review order. Check the
delivery estimate, items and total before confirming. Previews expire in five
minutes. Orders over ₹2,000 require a second confirmation. No money is collected.
MongoDB transactions require Atlas or a local replica set.

Open Orders to track delivery, cancel before preparation or reorder into a cart.
At ORDER_SIMULATION_SPEED=1, acceptance, preparation, dispatch and delivery occur
at 10, 25, 45 and 60 seconds. A value of 2 halves these times for new orders.
Status catches up from persisted timestamps when read, including after a restart.

### View saved addresses

Sign in and open /addresses to add, edit, delete or choose a default delivery address.
The first address becomes the default. Deleting it selects the first remaining address.
Coordinates are optional. Changing city clears the coordinates in the form.

### View your saved profile

Open My account from the profile dropdown or visit /profile. Edit profile changes your name, email, mobile number or preferred city. Use the new email for subsequent sign-ins. Clear the mobile field to remove the saved number. Edit preferences opens /preferences for diet, listed allergens and whole-rupee budgets. Saving confirms the allergen selection, including an empty selection. Cancel discards the draft.

## Frontend preview

Register at /register, then sign in at /login. Only these two pages are public. Log out from the top-right profile dropdown or Account.

### Run authentication locally

Set JWT_SECRET in the ignored root .env before starting FastAPI. Use a private random value of at least 32 characters. For a fresh setup, generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Never put it in frontend settings. Restart FastAPI after changing secrets.

After the database setup below, start FastAPI from backend in a separate PowerShell terminal.

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Start Vite from frontend with `npm run dev` and visit http://localhost:5173/register. See http://127.0.0.1:8000/docs for API contracts. Use the same hostname for Vite and the API so the Strict cookie works. Localhost and 127.0.0.1 on port 5173 are allowed by default. For production set ENVIRONMENT=production, serve over HTTPS on the same site and set ALLOWED_ORIGINS to a JSON array of trusted frontend origins.

Run `.venv\Scripts\python.exe -m pytest -q` and `.venv\Scripts\python.exe tests/browser_registration.py` from backend. These require MongoDB rights to create and drop temporary test databases. The browser runner uses the installed frontend packages, Chrome and port 5189.

| Route | Purpose |
| --- | --- |
| / and /?saved=1 | Explore, search, menus and favourites |
| /profile, /login, /register | Account and credential forms |
| /onboarding, /preferences, /addresses | Food and delivery preferences |
| /cart, /checkout | Cart, review and confirmation |
| /orders, /orders/:id, /orders/:id/success | History, tracking and receipt |

Use /checkout with an eligible cart and an address in the restaurant city. Success and tracking require a verified order.

From frontend, run `npm ci --legacy-peer-deps` and `npm run dev`. Open http://localhost:5173. Use `npm test`, `npm run lint`, `npm run build` and `npm run e2e` (installed Chrome). The integrated Chrome and commerce tests load the official catalogue from the extracted dataset path below.

To override the API URL, copy frontend/.env.example to frontend/.env.local and set VITE_API_URL including /api. Restart Vite after changes. This setting is public. Keep the Atlas credentials in the separate repository-root .env. Food imagery in frontend/public is AI-generated for illustration.

## Import the catalogue on Windows

If the MongoDB SRV lookup times out, use Atlas's standard multi-host connection string for the same cluster, with TLS, replica set and authentication source specified. Keep it in the ignored root .env. Refresh that host list if Atlas changes the cluster topology, or switch back to the SRV URI when DNS recovers.

From the project root, copy .env.example to .env only if it does not exist.
For Atlas, set MONGODB_URI to mongodb+srv://USERNAME@HOST/ and put the database
user password separately in MONGODB_PASSWORD inside single quotes. Escape a literal
single quote with a backslash. Use an Atlas database user with readWrite on twiggy
and allow your current IP in Atlas Network Access. For a local replica set, use
the sample URI and leave MONGODB_PASSWORD empty. The importer needs no JWT key.

Use the [official archive](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip).
By default the importer reads 1797832421911-twiggy_genie_v1/twiggy_genie_v1
under the project root. Alternatively append `--source PATH` to either seed
command with a ZIP or the directory containing both JSON files.

```powershell
Set-Location backend
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m app.seed --check-only
.venv\Scripts\python.exe -m app.seed
```

The first command with --check-only runs offline. The live command creates indexes
and upserts source fields by original ID. It can overwrite edits to those fields.
It never deletes records. An interrupted import can be rerun. The two collection
writes are separate. Wait for both read-back checks before using the catalogue.
