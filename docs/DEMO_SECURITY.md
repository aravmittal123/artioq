# Guest demo security

The demo lets anyone use Artioq without a password. It must never reach the owner's data, a real courier, a phone or a paid service.

## How a guest is separated

- `POST /api/v1/demo/session` creates a new tenant and a new user with the role `guest`. The optional name appears on screen. An email is checked for format, then thrown away. It never selects or unlocks an account.
- The guest user has a random address under `guest.invalid` and an unusable password. The staff sign-in refuses that domain.
- **Try AI Agent** (`/try`) uses this same session and the same guest routes. It adds no new access.
- The role is refused by default. Staff routes accept `admin` and `operator` unless a route opts in to guests. A test calls every tenant route of another workspace as a guest and expects a refusal.
- The token ends with the workspace, after three hours.

## What a guest cannot do

| Risk | Protection |
| --- | --- |
| Change a real shipment | Guest workspaces use `DemoKey`, a separate type that only server code can create. Its transport answers inside the process and opens no connection. Text supplied by a user cannot select it. |
| Reach a real courier key | No real key is read for a guest workspace |
| Place a call or use credit | Live voice routes refuse guests. The simulator has its own routes and no provider. |
| Use the owner's NVIDIA allowance | Clarification is skipped for guests |
| Read the owner's workspace or ID | Tenant checks on every route. Public status holds no workspace ID, key or number. |
| Change real brand rules | A guest can edit only brands in its own workspace |

## Limits

| Limit | Value |
| --- | --- |
| New workspaces | 12 for each address and 60 in total, every 10 minutes |
| Turns | 40 a minute for each workspace |
| Resets | 6 every 10 minutes |
| Scenarios | 40 for each workspace |
| Workspaces at once | 200. When full, unused ones make room. |
| Message length | 500 characters |

The limits live in the web process, so a restart clears them. The address comes from `X-Forwarded-For`, which a caller can forge. The total limit still applies.

## Data

Demo parcels, names, addresses and messages are written for the demo in `demo_data.py`. None comes from the pilot pack. An automatic run uses fixed replies, stored as simulated. What a guest types is kept in that workspace so the chat reads naturally, and is deleted with it. The page asks people not to enter real details.

Expired workspaces are deleted when a new guest arrives and on scheduler visits. Only tenants listed in `demo_workspaces` can be deleted.

## Turn it off

Set `ENABLE_GUEST_DEMO=false` and restart. The routes answer 404. The owner's console and the evaluator are not affected.

## Tests

`backend/tests/test_guest_demo.py` covers isolation, refused routes, expiry, reset, limits, cleanup, the simulated courier, voice, brand rules and the off switch.
