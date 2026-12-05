# Adapter pattern: skills call capabilities, not vendors

How the video bot stays vendor-neutral. The capability list and contracts are in `capabilities.md`; the owner's choices are in `vendors.yaml` (template: `vendors.example.yaml`).

## The rule

1. A skill names the **job** as a capability in backticks: `image_to_video`, `lip_sync`, `generate_song` …
   (list and contracts: `capabilities.md`).
2. The skill never names a vendor, model, price or connector tool. Those live only in the
   owner's `vendors.yaml`.
3. Model-specific abilities are asked about, not assumed: "if `supports.end_frame` is true for the
   resolved model", rather than "model X can pin frames".
4. Spend is computed as `units x unit_cost` from `vendors.yaml`, never from prices written in a skill.
5. Gates stay in the skills and stay vendor-free (test clip first, spend yes, warm faces, figure
   realism, lip-sync / mouth-to-vocal, cut pace, no text over faces, never posts or uploads without the owner's explicit yes on that exact post).
6. Owner-specific policy (a country or company allow-list, named exceptions, "never" vendors) moves to the profile's
   `allowed_vendors` / `allowed_exceptions` / `never`. Skills keep one line: "Check every call against
   the active profile's allowed and never lists (per model, not just per platform)."
7. Local tools (ffmpeg, Remotion) may stay named **inside example commands**, because they're the
   free default for local capabilities. The step text names the capability (`measure_video`).

Shared line every video skill would carry (replaces vendor locks):

> **Vendors:** this skill calls capabilities only. Resolve each through the active profile in
> `vendors.yaml` ([video-vendor-setup](video-vendor-setup)). A capability with no
> vendor is refused, not substituted.

---

## Before / after (generic example)

**Motion ladder**
- Before: `3. Cheap image-to-video for volume. <Vendor A> Animate; non-face shots.` / `4. Paid hero clip. <Vendor B> <Model>; face-lock shots.`
- After: `3. Volume clip. image_to_video at the profile's volume model; non-face shots.` / `4. Hero clip. image_to_video at the profile's face-lock model; face/body-lock shots.`
- Moves to `vendors.yaml`: `image_to_video.model` (volume) and `image_to_video.face_lock_models`.

**Spend check**
- Before: `show the estimated credits per tool (<Vendor B>). Any <Vendor B> credits need a yes on the total shown (hub § Spend).`
- After: `show the estimate per capability (units x unit_cost from vendors.yaml, with each price's checked_on date). Any paid unit, or anything over a spend cap (default 0), needs the owner's yes on the total shown (hub § Spend).`

**Vendor lock**
- Before: `Allowed: <Vendor A>, <Vendor B>, <Vendor C>. Never use <Model D>.`
- After: `Call image_to_video with only the models vendors.yaml allows, checked per model, not per platform.`
- Moves to `vendors.yaml`: `allowed_vendors`, `allowed_exceptions`, `never`.

**Vendor click-paths** (screen steps for a song or stem tool) move into the vendor's adapter notes (example: `skills/audio-check/adapters/generate_song-notes.md`) or the capability's `steps:` in `vendors.yaml`; the skill keeps only the QA logic.
