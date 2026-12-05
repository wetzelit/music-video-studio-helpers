# Adapter notes: `generate_song` and `split_stems` (example vendor: Suno)

These are vendor how-to notes, kept out of the skill text so the skill stays vendor-neutral. Use them only when `vendors.yaml` maps `generate_song` or `split_stems` to Suno. Menu labels change; never give the owner a click-path that hasn't been checked against their live screen. Labels not yet confirmed on the owner's screen are UNVERIFIED.

## Rules that stay with the owner
- Bots never paste lyrics, press Create, change settings, delete a project in the owner's account, buy credits, top up, or change the plan, unless vendors.yaml sets `method: mcp` and the owner said yes for that action and the total shown (hub § Spend). Sharing or publishing a project is posting, and no setting unlocks it: it never posts or uploads without the owner's explicit yes on that exact post (hub H5).
- Optional bot step (only if the owner allows it): create the song's Studio project once, named exactly after the Title, when the song has its first generated take from approved lyrics, after checking there is no duplicate. Other takes stay in the Library.

## Retry a missed take (Part 0, step 4; a retry counts against `song_create_retries`)
Studio has no pitch correction, so a pitchy or misheard word is fixed in the lyrics and regenerated (the regeneration counts against `song_create_retries`).
- a. **Default (all plans):** Remix > Reuse Prompt with the full corrected Lyrics block.
- b. **Trial path, only after the owner has confirmed it once on a real song:** section replace. Select 10–30 s containing the bad line (example at 120 BPM, 4/4: 2 s per bar, so 10–30 s is about 5–15 bars; work out bars from the song's own tempo), starting and ending at a bar line or phrase gap. Paste only the corrected lines for that span. Suno returns two versions; the owner picks one, which makes a new Full Song. Keep both takes; do not delete the original until Part A passes.
- c. Remix > Cover (new style) and Extend are not lyric fixes. Extend is only for an outro or runtime top-up, as a trial path.

## Stems (Part A, step 2)
- Right-click the accepted take's clip > Get stems > Advanced split, typing each instrument by name ("lead vocal, drums, bass, ...") (needs a plan that includes stems). Advanced split may cost credits per stem, and the dialog shows no price. Treat the price as unknown until it is read from the owner's own screen (note the date), then state the total and get the owner's yes before any split.
- WAV from the Library row: ... > Edit > Get Stems / MIDI > Download, tick WAV (MP3 is on by default), choose a tempo option, Download.
- Optional dry-vocal trial: right-click the vocal > Remove effects gives two dry versions in take lanes; keep the original unless the owner prefers a dry one.
- Hand the vocal stem (for `lip_sync` and `align_words`) and the drum stem (for the beat map) to the video steps. File exports under the song's name with the take date.
- Log the Studio project name (= song Title), the take picked, any section replace (start–end, lines changed), and the project tempo (Manual BPM or Follow Track plus detected BPM).
