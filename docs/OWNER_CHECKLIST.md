# Owner checklist

Do these in order. Nothing needs a source code change. Never paste a secret into chat or a screenshot. "Approval" means a yes in the project thread before that step.

## A. Make the entry judgeable

| # | Platform and page | Field | Value or source | Secret | Expected result and check | Credits | Approval |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Competition dashboard | Deadline | None. Sunday 27 December, 11:59 PM IST. | No | Stated on the competition page | No | Yes |
| 2 | Neon → project → Branches | New branch | `before-phase-8` | No | The branch is listed. This is the restore point. | No | No |
| 3 | Project thread | Deploy | Say yes to the deploy request | No | Claude pushes `main` and runs the checks | No | **Yes** |
| 4 | Render → artioq → Environment | `ENABLE_EVAL_API`, `ENABLE_TMS_RECONCILIATION`, `ENABLE_OUTREACH_SIMULATOR` | `true` each | No | Usually applied by `render.yaml`. Add any that are missing. | No | Part of 3 |
| 5 | Same page | `TMS_SYNC_INTERVAL_SECONDS` | `900` | No | As above | No | Part of 3 |
| 6 | Same page | `PUBLIC_BASE_URL`, `ALLOWED_ORIGINS` | `https://artioq.onrender.com` | No | As above | No | Part of 3 |
| 7 | Artioq console → Integration health | Workspace ID | Copy it | No | A long ID with dashes | No | No |
| 8 | Render → Environment | `TMS_TENANT_ID` | The Workspace ID from step 7 | No | Saved | No | Part of 3 |
| 9 | Same page | `TMS_API_KEY` | `%LOCALAPPDATA%\Artioq\tms-tenant.json` | **Yes** | After two scheduler visits, Integration health shows requests and no failure | No | Part of 3 |
| 10 | Same page | `CRON_JOB_TOKEN` | New random value: `python -c "import secrets; print(secrets.token_urlsafe(48))"` | **Yes** | Service restarts | No | Part of 3 |
| 11 | cron-job.org → the Artioq job | Header and schedule | `Authorization: Bearer <value from step 10>`, POST, every 15 minutes | **Yes** | A manual run returns 200 | No | No |
| 11a | Render → Environment | `ENABLE_NVIDIA_CLARIFICATION`, `NVIDIA_MODEL`, `NVIDIA_API_KEY` | Optional: `true`, `nvidia/nemotron-3.5-super-vl-120b-a12b`, and the key from the local `.env` | Key: **Yes** | Integration health shows AI clarification as Configured | Free allowance | No |

## B. Configure Sarvam

The entry can be judged without this. Open `Artioq NDR Rescue` at <https://indus.sarvam.ai/samvaad>. The exact text and tables are in [the setup guide](SARVAM_ACCOUNT_SETUP.md).

| # | Page | Field | Value or source | Secret | Expected result and check | Credits | Approval |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 12 | Deploy → Phone Numbers | Status, connection ID, number, Renews At | Read only | Number is private | Number active and KYC approved. If not, stop here. | No | No |
| 13 | Settings → Billing | Credits Left, automatic top-up | Read. Top-up stays off. | No | Balance noted with today's date | No | No |
| 14 | Variables | Two inputs | [variables.json](../artifacts/sarvam/variables.json) | No | Both hidden from the LLM, with empty defaults | No | No |
| 15 | Settings → Secrets | One secret | New random value, made as in step 10 | **Yes** | Listed and masked | No | No |
| 16 | Tools | Four tools | [tool_contracts.json](../artifacts/sarvam/tool_contracts.json) | No | **Test** gives 404 while Artioq voice is off | No | No |
| 17 | Instruction | Prompt | [agent_instructions.txt](../artifacts/sarvam/agent_instructions.txt) | No | All four tool names become links | No | No |
| 18 | Greeting | English, Hindi, Tamil | [greetings.json](../artifacts/sarvam/greetings.json) | No | Three languages saved | No | No |
| 19 | Settings | Languages, voice, 1 minute limit, voicemail off | [Guide, section 6](SARVAM_ACCOUNT_SETUP.md#6-settings) | No | Saved | No | No |
| 20 | Tests | 11 cases, one run each | [automated_test_cases.json](../artifacts/sarvam/automated_test_cases.json) | No | Tool choice and wording as listed | **Yes** | **Yes** |
| 21 | Top bar | Commit agent | After any change to steps 14 to 19 | No | Version number shown. Cannot be undone. Put it in `SARVAM_APP_VERSION`. | No | No |
| 22 | Settings, `···` menu | Organisation, workspace and agent IDs | Copy | No | Three IDs | No | No |
| 23 | Settings → API Key | New key | Put straight into Render | **Yes** | Listed | No | No |

Number assignment: nothing to do. Artioq names the connection and number in each request. Webhooks: nothing to do. Artioq sends its address with each call.

## C. First live call

| # | Platform and page | Field | Value or source | Secret | Expected result and check | Credits | Approval |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 24 | Render → Environment | The names under [Voice](PRODUCTION_ENVIRONMENT.md#voice) | Steps 12, 15, 22 and 23 | Some | Tool **Test** now gives 401 `Invalid session` | No | **Yes**, turns voice on |
| 25 | Same page | `VOICE_TEST_ALLOWLIST` | `owner=+91…`, your own phone only | Private | The console shows a masked number | No | Part of 24 |
| 26 | Same page | `VOICE_DAILY_BUDGET_PAISE`, `VOICE_TOTAL_BUDGET_PAISE` | `780` | No | One 60 second call fits | No | Part of 24 |
| 27 | Console → Voice calls | Balance and renewal date, then **Allow calling** | Steps 12 and 13, read the same day. At least ₹166.80. | No | No blockers listed | No | No |
| 28 | cron-job.org | Schedule | Every minute during the test, then back to 15 | No | Runs return 200 | No | No |
| 29 | Project thread | One call to your own phone | [Live plan](VOICE_LIVE_VERIFICATION.md) | No | Handset rings, and the record is filled in | **Up to ₹7.80** before GST | **Yes**, for that call alone |

## D. Submit

| # | Platform | Action | Expected result | Approval |
| --- | --- | --- | --- | --- |
| 30 | Competition dashboard | Enter the text from [the submission package](SUBMISSION_READY.md) after its checklist passes | Confirmation shown | **Yes** |
| 31 | Render, Neon, cron-job.org | Look once a week until 31 January 2027 | [Usage within limits](UPTIME_AND_COST_PLAN.md) | No |
