"""Songs from Instagram's own free library (Audio API, June 2026).

    python ig_audio.py "punjabi" "hindi"     # search, nothing is posted
"""
import json
import sys


def search(ig, query):
    from instagram import _get
    r = _get("ig_audio", audio_type="music", user_id=ig, search_query=query)
    return r.get("audio") or r.get("data") or []


def main():
    from instagram import ig_user_id
    ig = ig_user_id()
    for q in sys.argv[1:]:
        try:
            for a in search(ig, q):
                print(json.dumps({"q": q, **{k: a.get(k) for k in ("audio_id", "title", "display_artist", "duration_in_ms")}},
                                 ensure_ascii=False))
        except Exception as exc:
            print(json.dumps({"q": q, "error": str(exc)[:200]}))


if __name__ == "__main__":
    main()
