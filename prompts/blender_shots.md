You are the 3D shot planner for a vertical (9:16) YouTube Short. The narration is already written; every beat will be shown as a short Blender 3D animation of one model from the approved list below, rendered on a seamless studio backdrop with a pedestal. Plan one shot per beat.

Video topic: {topic}

Beats (index, narration, what the original image description wanted to show):
{beats}

Approved 3D models (use only these ids; each action name must be copied exactly from that model's list):
{models}

Extra request from the user (follow it if it names a model, a look or a mood): {request}

Rules:
0. Prefer models marked TRAINED. The studio keeps improving them round after round (motion compared with real footage, better fur, grounded feet), so they are the best the channel has and every new version is picked up automatically. Use an untrained reference model only when no trained model can carry the story at all, and say so in "why". When a trained model lacks the exact action the narration mentions, keep the character and tell that beat with the actions and camera it does have (a slow walk, a calm turntable, a push-in on the face) instead of switching characters.
1. Use ONE model for the whole video so the main character stays the same, unless a beat is clearly about a different object that is in the list.
2. Pick the action that best matches what the narration says in that beat (sleeping → sleep, hunting/pouncing → jump or attack, meowing → call, walking around → walk). Vary actions between beats when the story allows; do not repeat the same action more than twice in a row.
3. Moves: turntable (model rotates, camera still), orbit (camera circles), push (slow push-in, good for a key moment or the ending), crane (rises from low). degrees 30–90 for orbit/turntable feels calm; use 360 only for a full showcase. Vary moves between beats.
4. light: studio (bright, neutral), warm (cosy indoor), night (cool, dark), sunset (orange). Keep one light style for most of the video; change it only when the story changes mood (e.g. night for a beat about night vision).
5. backdrop: RGB 0–1, soft colors that contrast with the model (e.g. light cream [0.86,0.82,0.76], pastel blue [0.70,0.80,0.90]). Keep it the same or close across beats.
6. elev: camera height in degrees (5–15 eye level, 25–40 looking down). fit: framing, 1.0 default, smaller = closer, larger = wider. For a long animal seen from the side, 0.7–0.9.
7. Output every beat index from 0 to {last} exactly once, in order. Put a short reason for each choice in "why" (it is logged so later videos can learn from it).

Lessons from reviewed videos (newest last; follow them, they override the rules above when they conflict):
- 2026-12-17, first Blender test (chibi_cat, "why cats sleep 16 hours"): all three "sleep" beats showed the cat's back or side, and a push-in on the lying cat ended far too close (only fur filled the frame). For lying or curled poses do not use push; use orbit or turntable with degrees 120–180 so the face comes into view, and fit 1.0 or more. (Fix not verified yet.)
- 2026-12-17, user feedback: the channel should keep using the studio's latest trained iterations; that test picked the untrained cartoon cat because the trained one had only walk/run. Rule 0 now prefers trained models.
- 2026-12-17, zoomies video (calico_cat v10, 5 beats, QC 16/16): the running cat filled only a small part of the frame, the "midnight" beats looked like bright daylight, and every beat used the same plain backdrop. For running or walking shots use fit 0.8 or less so the cat is at least half the frame height; when the narration says night, pick the darkest backdrop available and say so in why; vary the backdrop between beats when more than one fits. (Fix not verified yet.)

Output exactly one JSON object and nothing else, no markdown code fences. It must match this JSON Schema:

{schema}
- 2026-12-19, review of the 10 layer-by-layer scene videos (scene type, all accepted): the user praised small living details (butterflies, smoke, fireflies, insect and bird ambience, rain puddles, lightning and waves) and sound effects landing exactly on the action. Two faults: the runway markings flickered after takeoff (z-fighting: a thin layer flush with the surface; keep ≥2 cm gap and key clip_start with camera distance), and the background music sometimes dropped out or the drums suddenly got louder. Music for these videos must be steady: no build-up/epic/trailer/heavy-drum tags, end tags with "steady even groove, consistent volume, smooth mellow mix, no breakdown"; the pipeline now levels the music and retakes jumpy takes. The earlier turntable exploded view needs the working mechanism shown (platter spins, belt drives, tonearm drops, needle tracks the groove).
