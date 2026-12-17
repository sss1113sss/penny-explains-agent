"""YouTube Data API upload (OAuth refresh token)."""
import os

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload


def youtube():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
    )
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(path, title, description, tags, publish_at=None, privacy=None):
    privacy = privacy or os.environ.get("YT_PRIVACY", "public")
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:15],
            "categoryId": "27",            # Education
            "defaultLanguage": "en",
            "defaultAudioLanguage": "en",
        },
        "status": {
            "privacyStatus": "private" if publish_at else privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    if publish_at and privacy == "public":
        body["status"]["publishAt"] = publish_at
    req = youtube().videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(path, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True),
    )
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


def set_thumbnail(video_id, png):
    """True if YouTube accepted the thumbnail. Fails with 403 until the channel is phone-verified."""
    try:
        youtube().thumbnails().set(videoId=video_id, media_body=MediaFileUpload(png, mimetype="image/png")).execute()
        print("Обложка загружена:", video_id)
        return True
    except Exception as e:
        print("Обложку загрузить не удалось (подтвердите канал по телефону: youtube.com/verify):", repr(e)[:300])
        return False
