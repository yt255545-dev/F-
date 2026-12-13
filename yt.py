import os, re
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPE = ["https://www.googleapis.com/auth/youtube.force-ssl"]

def service():
    if not os.getenv("YT_REFRESH_TOKEN"):
        return None
    creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"],
                        client_id=os.environ["YT_CLIENT_ID"],
                        client_secret=os.environ["YT_CLIENT_SECRET"],
                        token_uri="https://oauth2.googleapis.com/token", scopes=SCOPE)
    return build("youtube", "v3", credentials=creds)

def recent(yt):
    """Titles and source links of the channel's last 50 uploads (the real source of truth)."""
    if not yt:
        return [], []
    try:
        up = yt.channels().list(part="contentDetails", mine=True).execute()
        pl = up["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        items = yt.playlistItems().list(part="snippet", playlistId=pl, maxResults=50).execute()["items"]
    except Exception as e:
        print("channel check failed:", e)
        return [], []
    titles = [i["snippet"]["title"] for i in items]
    links = [l for i in items for l in re.findall(r"https?://\S+", i["snippet"].get("description", ""))]
    return titles, links

def upload(yt, video, meta, when):
    status = {"privacyStatus": "public", "selfDeclaredMadeForKids": False,
              "embeddable": True, "publicStatsViewable": True}
    if when:
        status.update(privacyStatus="private", publishAt=when)
    req = yt.videos().insert(
        part="snippet,status",
        body={"snippet": {"title": meta["title"], "description": meta["description"],
                          "tags": meta["tags"], "categoryId": "27",
                          "defaultLanguage": "en", "defaultAudioLanguage": "en"},
              "status": status},
        media_body=MediaFileUpload(video, chunksize=8 * 1024 * 1024, resumable=True))
    res = None
    while res is None:
        _, res = req.next_chunk(num_retries=5)
    return res["id"]

def extras(yt, vid, fmt):
    """Thumbnail, English captions and playlist. Failures here never cause a re-upload."""
    steps = []
    if fmt == "long":
        steps.append(lambda: yt.thumbnails().set(videoId=vid, media_body="thumb.jpg").execute())
    steps.append(lambda: yt.captions().insert(
        part="snippet",
        body={"snippet": {"videoId": vid, "language": "en", "name": "English", "isDraft": False}},
        media_body=MediaFileUpload("output/captions.srt", mimetype="application/octet-stream")).execute())
    pl = os.getenv("PLAYLIST_LONG" if fmt == "long" else "PLAYLIST_SHORT")
    if pl:
        steps.append(lambda: yt.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": pl, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute())
    for step in steps:
        try:
            step()
        except Exception as e:
            print("extra step failed:", e)
