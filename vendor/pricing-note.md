# Pricing note

**The template is free.** Importing it costs nothing. The bot itself uses your normal Grok Bot plan.

**You pay your own vendors.** Every image, clip, song or voice is made in your own account with the tool you picked in setup (for example Runway, Suno or a local tool on your machine), and it is billed by that vendor on your plan. The bot never signs you up, upgrades a plan or buys credits.

**How spend is controlled**
- Every spend cap starts at **0**, one cap per currency or account (for example video credits and song credits). A cap is a ceiling, not a yes. Before any paid step the bot shows the estimated credit or dollar total and waits for your yes. The yes covers the shown estimate: the billed amount may be lower, and is never higher without a new yes. Paid stills count against the cap like clips.
- Every job starts with a short test clip (about 20 seconds) before any full run.
- Local steps are free: editing, captions, alignment, and the audio and video checks run with ffmpeg and Python on your machine.

**Example costs (one vendor, Runway, Credits Mode; prices change, so the bot re-reads them before each yes)**

| Step | Rate | Example | Credits | Source |
|---|---|---|---|---|
| Image, `nano-banana-2.1`, 2K | about 6 credits per image | one still | 6 | vendor's published rate (example) |
| Image-to-video, `kling-4`, 720p | 12 credits per second (72 for a 6 s clip) | 6 s clip | 72 | vendor's published rate (example) |
| Image-to-video, `kling-4-flash`, 720p | about 9.4 credits per second | 6 s clip | 56 | vendor's published rate (example) |
| Image-to-video, Gen-4 | 12 credits per second | 10 s clip | 120 | connector's published rate (example) |
| Image-to-video, Gen-4 Turbo | 5 credits per second | 10 s clip | 50 | connector's published rate (example) |
| Image-to-video, Gen-4.5 | 12 credits per second (API rate) | 5 s clip | 60 | connector's published rate (example) |
| Lip sync, Seedance 2.5 720p | 30 credits per second | 5 s clip | 150 | connector's published rate (example) |
| Song, Suno Create (a paid plan) | 10 Suno credits per Create (two takes) | one instrumental | 10 Suno credits | the vendor's Create screen (example) |
| 20 s test clip without lip sync (4 shots of 5 s, plus a few stills) | | | about 250–300 Runway credits | estimate from the rows above |
| 15–20 s lip-synced music-video sample | lip sync 30 credits per second (450–600) plus the clips under it | | about 650–900 Runway credits | estimate from the rows above |
| One minute of finished picture, one pass | | | about 900 Runway credits | estimate from the rows above |
| One minute, planned the way the pipeline plans it | generated seconds run about 2× used seconds | | up to about 1,800 Runway credits, plus lip sync on sung seconds | estimate from the rows above |

Example rates only. The bot re-reads the live price, with source and date, before each yes.

A published per-second rate can be higher than what a job is actually charged, so treat a published rate as an upper bound and the provider's current statement as the number of record.

Dollars: at Runway's API rate of $0.01 per credit, 100 credits is about $1, so a 20 s test clip without lip sync is roughly $2.50 to $3 and a lip-synced sample roughly $6.50 to $9. App plan credits are bundled with the plan, so your real cost per credit depends on the plan you hold. Runway's connector spends **app credits in Credits Mode only**; the flat-rate Unlimited and Explore modes do not apply to connector calls.

Music: a Suno song uses your Suno plan's credits and is not part of the Runway cap; the bot prepares the copy-paste package, and you press Create yourself unless you explicitly opt in to the bot doing it. Splitting a song into stems may cost credits too; the price is not shown on the vendor's screen, so the bot treats it as unknown until you read it there.
