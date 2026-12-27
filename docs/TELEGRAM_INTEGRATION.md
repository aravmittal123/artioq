# Telegram test chat

A tester writes to a Telegram bot, and the reply comes from the same recovery engine as web chat and the evaluator. The parcel is a new disposable one in the Dellivery sandbox, and confirmed changes are really written there.

**Status, 27 December 2026.** The automated tests use stand-ins for Telegram and the courier. The owner reports one complete genuine recovery: a tester confirmed in Telegram, and the change was verified in the Dellivery sandbox. A separate read of the sandbox found one parcel with a matching change. See [the evidence report](FINAL_EVIDENCE_REPORT.md#genuine-telegram-test). It is off until the settings below are filled in.

**Competition rules.** Nothing in this repository or on the public competition pages mentions Telegram, so it is not confirmed as allowed. The brief lets messages outside web chat be simulated. The entry does not depend on Telegram: web chat and the evaluator work without it.

## How it works

1. An administrator presses **Create test parcel**. Artioq asks the Dellivery sandbox for a new failed delivery and shows a private link.
2. An approved tester opens the link and presses **Start**. Only then does the bot write to them.
3. Each message goes to `recover_turn`. The rules read it, make an offer, and wait for a clear yes.
4. A confirmed change is saved, sent to Dellivery once, and read back. The customer hears "confirmed" only after that read matches.
5. The chat, delivery status and audit timeline appear in **Conversations**, marked **Telegram test**.

| Code | Role |
| --- | --- |
| `telegram.py` | Two Bot API requests: send a message, set the webhook |
| `telegram_chat.py` | Webhook, approved testers, parcel links, turns, console routes |
| `0014_telegram.py` | Three new tables. No existing table changes. |
| `test_telegram.py` | 56 tests |

## Set up the bot

Allow about 15 minutes. Never paste the token or the secret into a chat, a screenshot or a file in this repository.

### 1. Create it with BotFather

Open [@BotFather](https://t.me/BotFather) in Telegram. Check for the blue tick.

| Send | Then answer |
| --- | --- |
| `/newbot` | Name: `Artioq Delivery Test`. Username: any free name ending in `bot`, such as `artioq_delivery_test_bot`. BotFather replies with the **token**. |
| `/setjoingroups` | Choose the bot, then **Disable** |
| `/setdescription` | Choose the bot, then: `Automated delivery assistant for approved Artioq testers. Uses test parcels only. Send STOP to end.` |

If the token is ever exposed, send `/revoke`, choose the bot, put the new token in Render, and press **Connect the bot** again.

### 2. Set the values in Render

**Render → artioq → Environment.** Make the secret on your own computer: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

| Name | Secret | Value |
| --- | --- | --- |
| `ENABLE_TELEGRAM` | No | `true` |
| `TELEGRAM_BOT_TOKEN` | **Yes** | The token from BotFather |
| `TELEGRAM_BOT_USERNAME` | No | The username, without `@` |
| `TELEGRAM_WEBHOOK_SECRET` | **Yes** | The value you made. 32 to 256 letters, digits, `_` or `-`. |
| `TELEGRAM_TEST_ALLOWLIST` | Private | Leave empty for now. Filled in at step 4. |
| `TELEGRAM_LINK_MINUTES` | No | Optional. A link lasts 30 minutes by default. |

These must already be set: `PUBLIC_BASE_URL`, `TMS_TENANT_ID`, `TMS_API_KEY` and `ENABLE_TMS_RECONCILIATION=true`.

### 3. Connect it

After the deploy, sign in as administrator, open **Integration health → Telegram test chats** and press **Connect the bot**. Artioq gives Telegram its address and secret from the server, so you never handle an address that contains the token. This drops messages that were waiting.

### 4. Approve yourself

1. Open your bot in Telegram and press **Start**. It replies with your Telegram ID and nothing else.
2. In Render, set `TELEGRAM_TEST_ALLOWLIST` to `owner=<that number>`. Separate more testers with commas: `owner=111,arav=222`. Add only people who agreed.
3. Save. The service restarts, and the panel shows **Ready**.

## Run a test

Press **Create test parcel**, then **Open in Telegram**, then **Start**. Use a new parcel for each row.

| Send | Expect |
| --- | --- |
| `Please come tomorrow evening`, then `yes` | An offer, then "confirmed". The console shows **Verified**. |
| `kal subah bhej do`, then `haan` | The same in Hinglish |
| `कल शाम को भेज दीजिए`, then `हाँ` | The same in Hindi |
| A corrected address with its PIN, then `yes` | The offer repeats the address. A yes saves it. |
| `I have moved`, then the new address in parts | It asks for what is missing and never fills it from the old address. |
| `Not Mumbai, Alwar` after an offer | The old offer is cancelled. The PIN is asked for or checked again before a new offer. |
| `yes`, before any offer | A question. Nothing is written. |
| `I want to talk to a person` | The console shows **With a person**. Your reply there arrives in Telegram. |
| `STOP` | One acknowledgment, then silence. Dellivery is told once. |

The free server sleeps when idle, so the first reply can take about a minute. Telegram repeats an unanswered delivery, and Artioq ignores the copy.

## Rules it keeps

| Risk | Rule |
| --- | --- |
| A forged webhook | 401 unless Telegram's secret header matches. 404 while Telegram is off or not set up. |
| A repeated or replayed update | Each update number is handled once. Messages older than an hour are ignored. |
| Someone else's parcel | A link has 32 random bytes, is stored only as a hash, works once and expires. It works only for approved accounts. |
| Writing to strangers | The bot never writes first. An unapproved account gets only its own ID after `/start`, twice an hour at most. |
| A yes to an offer that never arrived | It counts only if Telegram accepted the current offer before the yes was written |
| A reply sent twice | A send that may have worked is marked **Delivery not confirmed** and never repeated |
| A lost courier answer | The next scheduler visit reads the shipment and tells the customer once. That can take 15 minutes. The change is not sent again. |
| Mixed numbers | Telegram tests are left out of the overview, queue, analytics, activity and brand counts |
| Leaked secrets | The token, secret and Telegram IDs are not logged, returned or stored in the database. Only the tester's label is stored. |
| Guests | They cannot see or start Telegram tests |

Testers' words are kept so the chat can be read later, with numbers of ten or more digits hidden. Other channels outside the demo keep decisions, not words.

## Limits

- Text only. Photos, voice notes and shared locations get a request to write instead.
- One open parcel for each tester. A new link closes the older chat.
- **Sent** means Telegram accepted the message. The Bot API does not report whether it was read.
- If the server stops in the moment between saving a reply and sending it, that reply is lost, not repeated.

## Turn it off

Set `ENABLE_TELEGRAM=false`. The webhook then answers 404 and nothing is sent. Past chats stay in the console.
