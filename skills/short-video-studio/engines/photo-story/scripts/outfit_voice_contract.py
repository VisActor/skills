"""Respect declared narration intent across the outfit composition mechanisms."""


def validate_voice_intent(plan, stages, tracks):
    intent = plan.get("global", {}).get("voice")
    if intent is None:
        return  # Frozen canvas plans retain their explicit existing soundtrack.
    mode = intent.get("mode", "narrated")
    if mode not in ("narrated", "music_only", "silent"):
        raise ValueError("invalid global.voice mode")
    voices = [t for t in tracks if t.get("role") in ("voice", "narration")]
    if mode == "narrated":
        if not voices:
            raise ValueError(
                "Narration requested but no final voice tracks; generate or import the finalized copy before composing"
            )
        if any(t.get("volume", 1) <= 0 or not t.get("text") for t in voices):
            raise ValueError("Narration needs audible gain and the actual finalized spoken text")
        def normalize(x):
            return "".join(str(x).split())
        expected = "".join(c["text"] for s in stages for c in s.get("captions", []))
        actual = "".join(t["text"] for t in sorted(voices, key=lambda t: t.get("start", 0)))
        if normalize(expected) != normalize(actual):
            raise ValueError("Narration text must match all finalized captions in order")
    elif not intent.get("reason"):
        raise ValueError("No-voice or silent mode needs the actual user choice")
    elif voices:
        raise ValueError("No-voice mode must not contain narration tracks")
