# Set up the Sarvam agent

Written from Sarvam's official documentation on 25 December 2026. The signed-in dashboard has not been inspected, so a label may differ slightly. Where it does, follow the dashboard and note the difference.

**State on 26 December 2026, as reported by the owner.** The dashboard setup of `Artioq NDR Rescue` is complete, version 2 is committed, and `SARVAM_APP_VERSION` is `2` in Render. None of this has been inspected from here. No call has been placed.

**The instructions changed after version 2.** A customer can now opt out in their very first reply. Paste the new [agent_instructions.txt](../artifacts/sarvam/agent_instructions.txt), and the new "when to call" text of `begin_call` and `end_contact`, then commit version 3 and set `SARVAM_APP_VERSION=3`.

Do not create another agent, buy another number, open a Vobiz account or add a SIP trunk. Keep automatic top-ups off.

The text to paste is in [`artifacts/sarvam`](../artifacts/sarvam). Sarvam has no import for these files, so copy each value by hand.

## 1. Open the agent

Sign in at <https://indus.sarvam.ai/samvaad> and open `Artioq NDR Rescue`. The tabs are **Instruction**, **Variables**, **Tools**, **Settings** and **Tests**.

## 2. Variables

Add two input variables from [variables.json](../artifacts/sarvam/variables.json). Leave both defaults empty and turn off sending them to the LLM.

| Name | Purpose |
| --- | --- |
| `artioq_call_ref` | Finds a call again when the creation response is lost |
| `artioq_session` | One-call token that every tool must send |

The dashboard's request also lists `call_summary` and `user_name`. Artioq does not need them. Remove them if nothing uses them, and make sure the greeting does not contain `user_name`, because Artioq never sends a customer name.

Never mention `artioq_call_ref` or `artioq_session` in the instructions. Sarvam keeps any variable named there in the model's context.

## 3. Secret

In **Settings → Secrets**, add one secret holding the same value as `SARVAM_TOOL_AUTH_SECRET` in Render. Generate it yourself:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Do not paste it into chat, a document or a screenshot.

If the value was ever exposed, replace it in Render and in Sarvam. Artioq cannot show from outside that this was done, because every tool answers 404 while voice is off. Once voice is on, a request with the old value must get 401 `Invalid credentials`, and the tool **Test** button must get 401 `Invalid session`.

## 4. Tools

Create four tools. Each is a POST request that runs **During conversation**, with bearer authentication using the secret above and a maximum wait of 30 seconds.

| Tool | URL | Field the agent fills in |
| --- | --- | --- |
| `begin_call` | `https://artioq.onrender.com/api/v1/voice/sarvam/begin` | `answer`: `available`, `wrong_person` or `declined` |
| `customer_turn` | `https://artioq.onrender.com/api/v1/voice/sarvam/turn` | `utterance`: the customer's exact words |
| `end_contact` | `https://artioq.onrender.com/api/v1/voice/sarvam/signal` | `kind`: `opt_out` or `human` |
| `check_result` | `https://artioq.onrender.com/api/v1/voice/sarvam/result` | none |

Every body also contains these two fields. Pick the values from the `@` menu.

| Field | Value |
| --- | --- |
| `session` | `@artioq_session` |
| `interaction_id` | `@Interaction ID` |

The complete bodies, with nothing else in them:

| Tool | Agent variable or fixed value | Filled in by the agent |
| --- | --- | --- |
| `begin_call` | `session`, `interaction_id` | `answer` |
| `customer_turn` | `session`, `interaction_id` | `utterance` |
| `end_contact` | `session`, `interaction_id` | `kind` |
| `check_result` | `session`, `interaction_id` | none |

Every field is required text. **Do not add a `transcript` field.** The dashboard offers no Call Transcript variable, as the owner found on 25 December, and Artioq does not need one. Never let the agent fill it in, because a transcript written by the agent is not proof of what the customer said. Any other extra field is rejected with 422.

Copy descriptions, failure wording and examples from [tool_contracts.json](../artifacts/sarvam/tool_contracts.json). Give the agent the whole JSON reply, or a response template holding `{{say}}`, `{{end_call}}` and `{{state}}`.

What the tool **Test** button should show:

| Artioq state | Reply |
| --- | --- |
| Voice disabled, or this revision not deployed | 404 |
| Voice enabled, wrong secret | 401 `Invalid credentials` |
| Voice enabled, right secret, synthetic session | 401 `Invalid session` |

The last result is correct. Only a real call has a valid session.

## 5. Instructions and greeting

1. Paste [agent_instructions.txt](../artifacts/sarvam/agent_instructions.txt) into **Instruction**. Type `@` at each tool name and pick the tool, so that it becomes a link.
2. Set the greeting from [greetings.json](../artifacts/sarvam/greetings.json), and add the Hindi and Tamil translations. The main Hindi text is written for a female voice.

## 6. Settings

| Setting | Value |
| --- | --- |
| Starting language | English. Artioq overrides it for each call. |
| Languages allowed | English, Hindi, Tamil |
| Switch language during call | On |
| Voice | Bulbul V4. Choose a clear Indian voice and use the same gender in every language. V3 ended on 30 November 2026. |
| Temperature | 0.1 to 0.3 |
| Let callers interrupt | On |
| Nudge quiet callers | On, then hang up after two unanswered nudges |
| Max call length | 1 minute, matching `VOICE_MAX_CALL_SECONDS=60`. Only this setting ends the call. Artioq cannot hang up. |
| Voicemail | Off, or hang up. An answered voicemail is billed. |
| Background sound | Off |
| Protect sensitive info | On |

The documentation describes no switch for recording. Review Sarvam's data retention before anyone except the owner is called.

## 7. Tests

Enter the 11 cases from [automated_test_cases.json](../artifacts/sarvam/automated_test_cases.json) in **Tests**. **Every run uses credits**, so run each case once, and only after deciding to spend. A test has no Artioq call session, so live tools answer 401. These cases check tool choice and wording. Artioq's own suite checks the decisions and courier updates.

## 8. Commit and collect the IDs

1. Commit the agent and note the version number. Only a committed version can be called, and a commit cannot be undone.
2. **··· → Copy agent ID**.
3. Copy the organisation and workspace IDs from **Settings** or the dashboard URL.
4. In **Deploy → Phone Numbers**, copy the connection ID and the number, and note **Renews At**.
5. In **Settings → Billing**, note **Credits Left**.
6. Create a key in **Settings → API Key** and put it straight into Render.

No campaign or inbound assignment is needed. Artioq sends the connection and number with each request.

## 9. Webhook

Nothing to configure. Artioq sends its webhook address with each call. Sarvam does not sign webhooks for this type of call, so Artioq uses one only as a prompt to read the result through the authenticated API.

## 10. Before the first call

Enter the values in [the production environment](PRODUCTION_ENVIRONMENT.md#voice), then follow [the live verification plan](VOICE_LIVE_VERIFICATION.md). That call needs its own approval.

The number renews every 30 days from the same credits, with no grace period. Losing it is possible if the balance is short on the renewal date. See [credit management](VOICE_CREDIT_MANAGEMENT.md).
