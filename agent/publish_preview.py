"""Publishes the test Short saved on the branch preview/latest, exactly as it was made.

Used by the workflow "Publish the preview": a manual run with short + dry_run + preview makes a Short
and saves it with meta.json; once the owner has watched it, this script uploads that same file
(public, right away) and adds it to state.json, so the agent will not repeat the topic.
  python agent/publish_preview.py <folder with short.mp4 and meta.json>
"""
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from upload import upload  # noqa: E402

STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state.json")


def load_state():
    with open(STATE, encoding="utf-8") as f:
        return json.load(f)


def save_state(st):
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def main():
    folder = sys.argv[1]
    with open(os.path.join(folder, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    path = os.path.join(folder, meta.get("file") or "short.mp4")
    sid = upload(path, meta["title"], meta["description"], meta.get("tags", []), privacy="public")
    print("Short опубликован: https://youtube.com/shorts/" + sid)
    st = load_state()
    today = dt.date.today().isoformat()
    st["videos"].append({"id": sid, "title": meta["title"], "date": today, "type": "short",
                         "format": meta.get("format"), "manual": True})
    st["history"].append(meta.get("topic") or meta["title"])
    st["short_count"] = st.get("short_count", 0) + 1
    save_state(st)


if __name__ == "__main__":
    main()
