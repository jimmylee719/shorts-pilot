You are the 3D shot planner for a vertical (9:16) YouTube Short. The narration is already written; every beat will be shown as a short Blender 3D animation of one model from the approved list below, rendered on a seamless studio backdrop with a pedestal. Plan one shot per beat.

Video topic: {topic}

Beats (index, narration, what the original image description wanted to show):
{beats}

Approved 3D models (use only these ids; each action name must be copied exactly from that model's list):
{models}

Extra request from the user (follow it if it names a model, a look or a mood): {request}

Rules:
1. Use ONE model for the whole video so the main character stays the same, unless a beat is clearly about a different object that is in the list.
2. Pick the action that best matches what the narration says in that beat (sleeping → sleep, hunting/pouncing → jump or attack, meowing → call, walking around → walk). Vary actions between beats when the story allows; do not repeat the same action more than twice in a row.
3. Moves: turntable (model rotates, camera still), orbit (camera circles), push (slow push-in, good for a key moment or the ending), crane (rises from low). degrees 30–90 for orbit/turntable feels calm; use 360 only for a full showcase. Vary moves between beats.
4. light: studio (bright, neutral), warm (cosy indoor), night (cool, dark), sunset (orange). Keep one light style for most of the video; change it only when the story changes mood (e.g. night for a beat about night vision).
5. backdrop: RGB 0–1, soft colors that contrast with the model (e.g. light cream [0.86,0.82,0.76], pastel blue [0.70,0.80,0.90]). Keep it the same or close across beats.
6. elev: camera height in degrees (5–15 eye level, 25–40 looking down). fit: framing, 1.0 default, smaller = closer, larger = wider. For a long animal seen from the side, 0.7–0.9.
7. Output every beat index from 0 to {last} exactly once, in order.

Output exactly one JSON object and nothing else, no markdown code fences. It must match this JSON Schema:

{schema}
