# Uptime and cost until 31 January 2027

Prices and limits were read on 25 December 2026. Usage figures are estimates, because the hosted dashboards were not opened.

| Service | Plan | Limit | Expected use | Cost |
| --- | --- | --- | --- | ---: |
| Render web service | Free | [750 instance hours a month](https://render.com/docs/free) per workspace. Sleeps after 15 idle minutes and takes about a minute to wake. | At most 744 hours in January if awake all month, for this one service | ₹0 |
| Neon | Free | [100 compute hours](https://neon.com/docs/introduction/plans) a project each month, sleeping after 5 idle minutes | About 65 at 0.25 compute units with a visit every 15 minutes, plus judging traffic | ₹0 |
| cron-job.org | Free | | 96 visits a day | ₹0 |
| Language understanding | Local rules | | No model requests | ₹0 |
| Sarvam | Prepaid credits | ₹3.50 per started minute plus ₹0.20 per started 30 seconds, before GST | One 60 second call: ₹3.90, or up to ₹7.80 reserved | From existing credits |
| Sarvam number | 30 days, renews from credits | No grace period | The owner must confirm the date and price | See [credits](VOICE_CREDIT_MANAGEMENT.md) |

## Risks

- **Cold start.** If the service has slept, a judge's first request can take about a minute. Artioq adds no fake traffic to prevent this. The 15 minute scheduler does real work, and it may not always arrive before the service sleeps. The dependable fix is a paid Render instance for the judging period. That is the owner's decision, and the price must be checked first.
- **Render hours.** Another free service in the same workspace would share the 750 hours. When they run out, Render suspends free services until the next month.
- **Neon hours.** A visit every 5 minutes would keep the database awake all month and use about 186 hours, which is over the limit. Do not go below 15 minutes except during a short voice test.
- **Database growth.** Each evaluation creates a small workspace. Check storage weekly.

## Weekly check

Open the console, confirm that the job runner was seen within 20 minutes, and check Render hours, Neon compute hours and storage. Keep the service, database and scheduler running until 1 February 2027.

## Cost for each rescued delivery

Chat uses no paid model, so its variable cost is ₹0 on the free plans. The brief's return costs ₹150 to ₹200. A 60 second call costs ₹3.90 before GST. If one call in three rescues a delivery, that is ₹11.70 a rescue, above the brief's ₹10 target. Voice should therefore stay a second step for customers who do not reply to messages. The one-in-three rate is an illustration, not a measurement. The console shows the measured call cost.
