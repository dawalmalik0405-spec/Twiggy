# REST

When the compiled website is present, GET / and browser deep links serve
React. GET /register serves the account page and POST /register remains
OAuth client registration. Unknown API paths retain JSON errors.

## MCP OAuth

An HTTPS client_id may identify a public client through its metadata
document. The callback must match the document and the origin policy.
POST /register accepts listed clients by default, with optional open DCR
via OAUTH_OPEN_REGISTRATION. Public clients use S256 PKCE and no secret.

Discovery advertises RFC 9207. Redirects to approved OAuth clients include
the exact discovery issuer as `iss` on success, denial and authorization
errors. Invalid redirect URIs receive a direct error without a redirect.

Unauthenticated /mcp returns 401 with a resource_metadata challenge.
GET /.well-known/oauth-protected-resource/mcp and
GET /.well-known/oauth-authorization-server describe discovery.
POST /register registers an allowed client. GET /authorize uses code
and S256 PKCE. GET and POST /oauth/consent handle sign-in or denial.
POST /token accepts form-encoded authorization_code or refresh_token
with client_id. The only resource is OAUTH_ORIGIN plus /mcp.
The twiggy scope grants all eight tools for 15 minutes. Adding
offline_access enables rotating refresh tokens for up to 14 days.
POST /revoke invalidates a token pair. Website JWTs and eval tokens
remain supported on /mcp.

Whole-cart requests such as “jo bhi cart mein hai use order karo” return
the standard preview and approval events. A budget approval only approves
the cart edit. Placement requires a separate confirmation of the preview.

Genie maps “sweet dish mein kya ha” to the existing search_restaurants
cuisine filter Desserts. No endpoint or schema changes are required.

The existing MCP search_restaurants input accepts optional meal_period
with values breakfast, lunch, snacks, dinner or late night. It affects
recommended dish order only. Omitting it retains normal ranking. The
chat API accepts Roman Hindi and English in the same message field.

## Conversation restrictions on MCP writes

add_to_cart and preview_order accept optional diet and allergens fields
using the search tool enums. They only restrict the authenticated profile.
The client must send them on each applicable request. A conflicting cart
returns ALLERGEN_CONFLICT or DIET_VIOLATION without creating a preview.
Removal is allowed to resolve a conflict. Saved profile settings never
change through these fields. Existing MCP clients can omit them.

max_total is an inclusive integer number of rupees. Genie translates
“under ₹231” to 230 and “up to ₹231” to 231 for both search and cart.

Cart checkout requests in chat invoke preview_order. They are never an
approval. Confirm the returned preview on a separate turn with its matching
reply_to reference. The REST and MCP schemas are unchanged.

Genie can issue up to three search_restaurants calls for a generic spicy
meal, each with a different exact spice_level. No endpoint or schema change
is required. Existing consent and account restrictions remain in force.

## Evaluation client

The local runner uses POST /api/eval/token, GET /api/profile, GET /api/cart
and the existing authenticated /mcp route. No additional public API is
required. The generated report.json contains date, model, dataset, summary
and cases. Latencies are in milliseconds and unknown costs are JSON null.

## Genie

All routes require the signed-in user's bearer. Each conversation belongs
to one account. Unknown or inaccessible history returns 404.

- GET /api/genie/conversations lists recent chats with id, text and at.
- GET /api/genie/conversations/{chat_id} returns saved turns with id,
  user, reply, tools and at. DELETE on the same URL clears only the
  caller's matching history and returns 204.
- POST /api/genie/chat accepts a message of 1–4000 characters. Omit chat_id
  to start a new chat. Send the preceding turn_id as reply_to when replying
  to an approval. Use text/event-stream with JSON data lines. Event types
  include tool_start, tool_end, cart, dishes, order, delta, approval and
  done. The done event carries chat_id, turn_id and the final reply.
  An error event or a missing done means the client should check state
  before retrying. Never automatically replay a submitted action.
- GET /api/genie/orders/{order_id}/events streams order events when the
  authenticated track_order result changes. The server checks every
  three seconds for up to six minutes or until a terminal status.

## Profile updates

Both PATCH routes require a bearer token and a nonempty JSON object. Only supplied fields change. Success returns 200 with the complete GET /api/profile response and updated_at. Invalid or extra fields return 422 INVALID_INPUT. Expired or revoked sessions return 401. Database errors return 503.

| Endpoint | Accepted fields |
| --- | --- |
| PATCH /api/profile | name (2–80 trimmed characters), email (normalized lowercase), phone (10 digits with optional +91, or null to clear), city (one of the six supported cities) |
| PATCH /api/profile/preferences | diet (veg, jain, eggetarian, nonveg), allergens (unique list), budget (positive whole rupees up to JavaScript's maximum safe integer) |

Duplicate email returns 409 EMAIL_TAKEN with no partial write. The new email becomes the login identifier immediately. Allergen values are peanut, tree_nut, dairy, gluten, egg, soy and shellfish. An explicit empty list clears the selection. An omitted list preserves it. Both diet and explicit allergen selection are required to complete preferences.

## Saving and removing favourites

Both writes require a customer bearer token. The original item ID is also the
favourite ID within that account. Repeated requests return 200 with the same state.

| Method and path | Input | Response example |
| --- | --- | --- |
| POST /api/favourites | `{"item_id":"R001"}` or a dish ID such as D0001 | `{"favourite_id":"R001","saved":true}` |
| DELETE /api/favourites/{favourite_id} | Catalogue ID in the path | `{"favourite_id":"R001","saved":false}` |

Invalid IDs and extra body fields return 422. Unknown catalogue entries return
404 on save. Removal works even after an item disappears from the catalogue.
Invalid sessions return 401 and database failures return 503.

## GET /api/favourites

Bearer authentication selects the owner. No parameters are needed. A 200 response
contains restaurants (RestaurantInfo), dishes (DishResult) and unavailable_ids
for missing catalogue entries. Each list spans all cities, newest saves first.
An empty account receives three empty arrays. Errors include 401 and 503.

## Internal Genie client

The terminal uses `async with CustomerSession() as session`, calls
`await session.login(email, password)` and passes that session to
`connect_mcp(session)`. The client uses login, refresh and logout under
`/api/auth`. The raw-token interface remains available for evaluation.

`GenieAgent(client, model, memory)` belongs to one conversation. The optional
ConversationStore is scoped to the verified account. Call `await agent.resume()`
to load the newest conversation or supply a chat ID to resume a specific one.
Call
`await agent.ask(text, trace=callback)` inside its MCP session. The optional
synchronous callback receives the tool name before dispatch. The method
returns text. When memory is supplied it saves redacted turns to genie_turns.
Explicit commands go through the ordering controller. Only a later user
confirmation can consume a pending placement or cancellation. Resuming clears
all pending actions. Use `/clear` to delete the current conversation.

Use `async with connect_mcp(token) as twiggy` with a raw user token.
`twiggy.bind(create_llm())` advertises read-only tools by default. Passing
`read_only=False` exposes all discovered Twiggy schemas for planning.
`await twiggy.call_read_only(call)` returns a LangChain ToolMessage linked
to the model's call ID. It rejects unrecognized tools and mutations before
dispatch. Set `require_tool=True` for a turn requiring live data. The caller
must check the chosen tool and successful result before answering. The client
always sends empty arguments for view_cart. Optional search and menu fields
containing the model's null placeholders are omitted. Diet terms map to
diet filters, preserving named dish queries and server profile rules.
No public HTTP route is introduced.

## MCP transport

Streamable HTTP at `/mcp` uses the same host and port as REST and the official
Python SDK. Supply exactly one `Authorization: Bearer <token>` header on every
request. Invalid credentials return HTTP 401 with a Bearer challenge before
MCP dispatch. The SDK rejects untrusted origins. Identity comes from the
verified customer session.

The read-only tool `search_restaurants` also supports `sort` (recommended,
price_asc, price_desc, rating, eta or distance) and `favourites_only` (default
false). Favourites mode matches the authenticated user's saved dishes and
dishes at saved restaurants before pagination. saved_dish_ids and
saved_restaurant_ids identify direct saves on the returned pages in this mode.
When favourites_only and include_saved_list are both true, saved_items
contains the authenticated website bookmarks for display. It includes
unavailable IDs and labels blocked dishes. The normal search fields still
contain only filtered matches. The three-item limit applies to suggestions.

The tool accepts optional query, city, cuisine,
veg, diet, allergens (additional exclusions), max_price (INR per dish),
min_rating, max_eta_minutes, spice_level (exact), open_only (default true),
page (default 1) and page_size (default 12, maximum 50). The saved budget
limits each dish. Cart totals are checked separately. SearchPage returns
independently paginated restaurants and dishes, with total and dish_total.
Closed restaurants can appear with open_only false. Check blocked_reason.

### MCP menu, cart and orders

The optional integer max_total on add_to_cart and REST cart changes can
tighten the per-edit spending cap. Raising it cannot bypass the profile
limit. An over-budget edit requires its own signed approval.

All tools use the bearer identity. Domain failures have isError and a structured
code and message. Invalid argument types are rejected by the SDK.

- `get_menu(restaurant_id)` returns MenuPage. Optional filters are query, veg,
  diet, allergens, max_price, min_rating, max_eta_minutes, spice_level, page
  and page_size. The profile budget limits dish price. Inspect blocked_reason.
- `add_to_cart(dish_id, quantity=1, action="add")` returns CartView. Actions
  include set, remove (entire line), and replace (old dish_id, new
  replacement_dish_id, quantity of new units). Optional version prevents
  stale edits. Only retry the exact proposal with approval_token after
  consent to a budget increase or whole-cart restaurant switch.
- `view_cart()` returns CartView. `preview_order(address_id?, version?)`
  returns Preview with the selected or default address and a five-minute id.
- `place_order(confirmation_id)` returns Order or, above ₹2,000 on the first
  approval, Preview with stage second. Ask again before sending its new id.
- `track_order(order_id)` and `cancel_order(order_id, reason?)` return Order.
  The optional cancellation reason (up to 250 characters) is stored in
  the cancellation event and omitted from public history.

## Evaluator token and health

| Route | Public contract |
| --- | --- |
| POST /api/eval/token | JSON diet and city, optional allergens (default empty) and budget (default 500). Returns 200 with only `{"token":"..."}`. |
| GET /api/health | 200 with `{"status":"ok"}` when the process responds |
| GET /api/health/ready | MongoDB ping with a three-second timeout. 200 ready or 503 unavailable. |

Evaluation accepts veg, jain, eggetarian and nonveg and the same supported cities
and allergen codes as profiles. The endpoint rejects unknown fields and nonpositive
or fractional budgets (422). Each worker allows 120 requests per source IP per
minute (429). Database errors return 503. ENABLE_EVAL=false removes the route.

## Simulated orders

All seven endpoints require a customer bearer token. Money is in whole rupees.
Order IDs are customer-scoped. A missing or unowned order returns 404 ORDER_NOT_FOUND.

| Method and path | Request and result |
| --- | --- |
| POST /api/orders/preview | Optional JSON address_id and cart version. Defaults to the saved default address. Returns 200 with a five-minute preview. |
| POST /api/orders | JSON containing only confirmation_id. Returns 201 with the order or 202 with a second preview requiring explicit approval. |
| GET /api/orders | Optional section (all, active, delivered, cancelled), page (starts at 1), page_size (1–50, default 20). Returns orders, page, page_size and has_more. |
| GET /api/orders/{order_id} | Returns the customer's order and status timeline. |
| GET /api/orders/{order_id}/track | Returns the same order shape with current simulation progress. |
| POST /api/orders/{order_id}/cancel | No body required. Returns the cancelled order or 409 ORDER_NOT_CANCELLABLE. |
| POST /api/orders/{order_id}/reorder | Rebuilds a cart at current prices. Repeat with approval_token only after accepting any cart warning. Returns CartView. |

Preview fields include restaurant_id, restaurant, address, items, subtotal, total,
eta_minutes, warnings, confirmation_id, expires_at, stage and requires_second.
An order replaces the preview control fields with id, created_at, status, history
and can_cancel. A preview requires a saved address in the restaurant city.
The server returns 409 for an empty or changed cart, delivery location conflicts,
expired or invalid confirmations, budget or eligibility violations and closures.
Missing confirmation_id and extra client approval flags return 422.

Above ₹2,000 the first POST /api/orders rotates the ID and returns stage
`second` with the original expiration. Ask again before submitting that new
ID. A 202 response creates no order. Never automatically retry placement.
If the response is uncertain, inspect order history before starting over.

## Cart

All routes use the bearer session's customer ID. No client price, owner or
restaurant ID is accepted in cart bodies. Each success returns 200 with the cart.

| Method and path | Input |
| --- | --- |
| GET /api/cart | No input. A new account has version 0 and no items. |
| POST /api/cart/items | JSON `{"dish_id":"D0001","quantity":1,"version":0}`. Increments quantity, default 1. |
| PATCH /api/cart/items/{dish_id} | JSON `{"quantity":2,"version":1}`. Sets an existing quantity. |
| DELETE /api/cart/items/{dish_id} | Optional version query parameter. Removes one line. |
| DELETE /api/cart | Optional version query parameter. Empties this customer's cart. |

Quantity is an integer from 1 to 20 per dish. Send the last version on writes
to detect stale tabs. Cart fields include version, restaurant (null if empty),
items with quantity, unit price, line_total and blocked_reason, subtotal, total,
budget, remaining, eta_minutes, location_source, warnings and requires_second_confirmation.
Cart lines carry restaurant_id and restaurant_name. The summary ID identifies
the first restaurant, with a combined display name for all restaurants.
Cross-city additions return 409 CITY_MISMATCH without modifying the cart.
Totals are integer rupees. ETA uses the maximum of each dish's prep plus
its own restaurant's travel time, or null for a
closed restaurant or empty cart. Above ₹2,000 a second checkout approval is required.

Only explicit reorders can request replacement of a nonempty cart.
Adding or swapping across restaurants never requests replacement.
409 RESTAURANT_CONFLICT or BUDGET_EXCEEDED returns message, budget, proposed_total,
replaces_cart and approval_token. Show the complete message and total. Only after
explicit consent repeat the same POST or PATCH with approval_token in the JSON.
The token expires after five minutes. A replacement can require both approvals
in one prompt. A budget increase applies to the resulting cart only. For an
existing over-budget cart, PATCH an unchanged quantity to request approval.
Cart consent never authorizes placing an order.

Other failures include 409 CART_CHANGED, RESTAURANT_CLOSED, DIET_VIOLATION or
ALLERGEN_CONFLICT, 404 ITEM_NOT_FOUND, DISH_NOT_FOUND or RESTAURANT_NOT_FOUND,
422 INVALID_INPUT or QUANTITY_LIMIT, 401 SESSION_EXPIRED and 503 DATABASE_UNAVAILABLE.
Reload the cart before retrying an uncertain write.

## Restaurant and food discovery

All seven GET routes require a customer bearer token. IDs use the original catalogue
values, such as R001 and D0001. A missing item returns 404 RESTAURANT_NOT_FOUND
or DISH_NOT_FOUND. Invalid query fields return 422, invalid sessions 401 and
database errors 503.

| GET path | 200 response |
| --- | --- |
| /api/cities | cities array of supported cities present in MongoDB |
| /api/restaurants | Restaurant results described below |
| /api/restaurants/{restaurant_id} | ID, name, cuisine, city, rating, price_band, open_hours, is_open, distance_km, location_source and fastest eligible eta_minutes or null |
| /api/restaurants/{restaurant_id}/menu | Dish page plus restaurant details, future get_menu tool |
| /api/search | Restaurant page plus dishes and dish_total. Both lists use the same page and page_size with separate totals. |
| /api/dishes | City-wide dish page |
| /api/dishes/{dish_id} | One dish with restaurant summary and any restriction |

Dish pages include city, location_source, dishes, total, page and page_size. Each
dish includes id, restaurant_id, restaurant, name, price, rating, veg_type,
jain_friendly, allergens, spice_level, prep_minutes, eta_minutes and blocked_reason.
Menu and direct dish lookups include restricted items with reasons. Discovery
excludes saved diet and allergen conflicts. Closed restaurants remain browsable.
An ETA on a closed restaurant's dish is theoretical. Check blocked_reason and is_open.

Menu, search and dish lists accept the restaurant filters below. Menu q searches
dish names within that restaurant, and defaults to 50 items per page. Menu and
dish min_rating refer to dish rating. Combined search uses restaurant rating.
Menu and direct lookup distances use the restaurant's city. An explicit conflicting
city filter on a menu produces no dish matches. Descriptions are excluded.

## GET /api/restaurants

All HTTP registrations are in backend/app/main.py. Moving the handlers into feature
files leaves the existing URLs, methods and request and response formats unchanged.

Requires a customer bearer token. MCP uses `search_restaurants`.
Example request: `GET /api/restaurants?city=Pune&veg=true&max_price=300&max_eta=30&exclude_allergens=peanut&open_only=true`.

| Query | Meaning |
| --- | --- |
| city | Supported city, defaults to the profile city |
| q, cuisine | Literal case-insensitive substring of restaurant, dish, city or cuisine within the city. The separate cuisine filter matches exactly, ignoring case. |
| open_only, min_rating, price_band | Require open status, restaurant rating at least 0–5, or exact band 1–4 |
| veg, diet | veg=true requires vegetarian dishes. diet supports veg, egg, nonveg (meat only), jain and eggetarian. |
| exclude_allergens | Repeat this key for each extra exclusion using profile allergen codes |
| spice_level, max_price, max_eta | Exact spice 0–5, inclusive rupee and minute limits |
| sort | recommended (open first, rating descending, fastest ETA), rating, eta, distance, price_asc (minimum), price_desc (maximum). ID breaks ties. |
| page, page_size | One-based page, 12 items by default, at most 50 |

200 returns city, location_source (default_address or city_center), cuisines available
in that city, restaurants, total, page and page_size. Each restaurant includes id,
name, cuisine, city, rating, is_open, price_band, distance_km, eta_minutes, min_price,
max_price, cheapest_dish and matching_dishes (count). Price and ETA summarize the
matching set independently. Closed restaurants are included unless open_only is true.
Saved diet and allergen restrictions always apply. Browsing uses max_price per dish,
independent of the cart budget. No matches returns an empty list. Errors include
401 SESSION_EXPIRED, 422 INVALID_INPUT and 503 DATABASE_UNAVAILABLE.

## Address changes

All four operations require a customer bearer token and return the updated GET /api/addresses object.

| Method and path | Request | Success |
| --- | --- | --- |
| POST /api/addresses | New address, server assigns the ID | 201 |
| PATCH /api/addresses/{address_id} | Changed fields only | 200 |
| PUT /api/addresses/{address_id}/default | No body | 200 |
| DELETE /api/addresses/{address_id} | No body | 200 |

POST requires label, house, line and locality (1–140 trimmed characters each),
city (a supported city) and postal (six-digit string starting with 1–9).
POST and PATCH accept optional make_default (boolean, true selects this address)
and paired lat and lng (numbers within ±90 and ±180 respectively, or both null).
PATCH preserves omitted fields except that changing city clears omitted coordinates.
Supply at least one address field or make_default=true. Unknown fields are rejected.

The first address becomes default. Deleting the default selects the first remaining
address or null. Errors include 401 SESSION_EXPIRED, 404 ADDRESS_NOT_FOUND for
missing or unowned IDs, 409 ADDRESS_CONFLICT for overlapping writes, 422 INVALID_INPUT
and 503 DATABASE_UNAVAILABLE. Refresh before retrying a conflicting or uncertain write.

## GET /api/addresses

Requires a bearer token. The session selects the customer. No parameters are required.
200 returns `addresses` (the same address fields as GET /api/profile) and
`default_address_id` (string or null). New accounts receive
`{"addresses":[],"default_address_id":null}`. Responses use Cache-Control no-store.
Invalid or revoked sessions return 401. Database failures return 503.

## GET /api/profile

Provide the access token in the Authorization header using the Bearer scheme. No body, path ID or query parameters are needed. A supplied user_id cannot change ownership.

200 returns id, name, email, city, phone, diet, allergens, budget in whole rupees, preferences_complete, addresses, default_address_id, account_type, created_at and updated_at. Dates are ISO 8601 UTC. Phone, diet and default address ID can be null. Address entries contain id, label, house, line, locality, city, postal, lat and lng. Coordinates may be null. The default address is identified by default_address_id.

New customers have an unconfirmed preference set. An empty allergens list alone does not establish that the customer has no allergies. Responses use Cache-Control no-store. An invalid, expired or revoked session returns 401 SESSION_EXPIRED. MongoDB failures return 503 DATABASE_UNAVAILABLE.

The types in frontend/src/orders.ts describe UI inputs only. Map API responses to these types at integration. Never infer authentication, ownership, success or approval from a page URL or a client-side timer.

VITE_API_URL selects the API base. The local default uses port 8000 and the matching loopback hostname.
Phase 1 routes under /api. FastAPI generates /openapi.json.

## Sessions

Send X-Twiggy: web for login, refresh and logout. Browser requests include credentials and must use an allowed origin. Missing custom headers and untrusted origins receive 403. The refresh cookie uses HttpOnly, SameSite Strict, path /api/auth and Secure in production.

| Endpoint | Input | Success |
| --- | --- | --- |
| POST /api/auth/login | JSON email and password | 200 with access_token, token_type, expires_at, user and a refresh cookie |
| GET /api/auth/me | Authorization Bearer access token | 200 with id, name, email and city |
| POST /api/auth/refresh | Current refresh cookie | 200 with new credentials and rotated cookie |
| POST /api/auth/logout | Current refresh cookie | 204, deletes the session and clears the cookie |

Invalid credentials or expired sessions receive 401. Login and registration have independent per-worker limits of 10 requests per minute per IP. Default access lifetime is 30 minutes, capped at the original 14-day session deadline.

## POST /api/auth/register

Public JSON request. Send exactly four fields.

| Field | Rule |
| --- | --- |
| name | Trimmed, 2–80 characters |
| email | Valid email, trimmed and lowercased before insertion |
| password | 8–128 characters, cannot be entirely whitespace |
| city | Bengaluru, Mumbai, Delhi, Hyderabad, Chennai or Pune |

201 returns `{id, name, email, city}`. The ID is the MongoDB object ID rendered as a string. No cookie, token or session is created. The new account is a customer with no saved address, no selected diet and an initial ₹500 budget. An empty allergens list is unconfirmed until preferences_complete is true.

Errors return `{code, message}`. 409 EMAIL_TAKEN covers duplicate normalized addresses. 422 INVALID_REGISTRATION covers malformed or extra fields. 429 RATE_LIMITED applies after ten registration attempts per IP in a rolling minute per worker. 503 DATABASE_UNAVAILABLE indicates that the write outcome could not be verified. No MCP tool maps to registration.
