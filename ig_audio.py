"""Songs from Instagram's own music library, attached by Instagram itself.

Instagram's Audio API (June 2026) finds songs that Meta allows apps to use and
puts one on a Reel while it is published. That is the only way a famous
recording may go on our posts: we never put one into our own video files.

    python ig_audio.py                    # which songs of content/songs.json the library offers us
    python ig_audio.py "Jagjit Singh"     # search
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def songs():
    return json.loads((ROOT / "content" / "songs.json").read_text(encoding="utf-8"))


def search(ig, query="", kind="music"):
    from instagram import _get
    extra = {"search_query": query} if query else {}
    r = _get("ig_audio", audio_type=kind, user_id=ig, **extra)
    return r.get("data") or r.get("audio") or []


def main():
    from instagram import ig_user_id
    ig = ig_user_id()
    for q in sys.argv[1:] or [s["search"] for s in songs()] + ["Jagjit Singh", "ghazal", ""]:
        try:
            found = search(ig, q)
            print(f"== {q or 'trending'}: {len(found)} found")
            for a in found[:12]:
                print("  ", json.dumps({k: v for k, v in a.items() if "ur" not in k[-3:]}, ensure_ascii=False))
        except Exception as exc:
            print(f"== {q or 'trending'}: {str(exc)[:300]}")


if __name__ == "__main__":
    main()
