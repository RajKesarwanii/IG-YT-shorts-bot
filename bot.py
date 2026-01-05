import os, time, random, subprocess, requests
from requests.auth import HTTPBasicAuth
from datetime import timedelta, timezone

# ================= TIME =================
IST = timezone(timedelta(hours=5, minutes=30))

# ================= ENV =================
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
IG_USER_ID = os.getenv("IG_USER_ID")
CLOUD_NAME = os.getenv("CLOUD_NAME")
API_KEY = os.getenv("API_KEY")
API_SECRET = os.getenv("API_SECRET")

# ================= FILES =================
IG_LOG = "uploaded_ig.txt"
YT_LOG = "uploaded_yt.txt"

# ================= CAPTIONS =================
BASE_CAPTIONS = [
    "Parents vs Dreams",
    "Middle class life be like",
    "Relatable cartoon moment",
    "Reality hits different",
]

EMOJIS = ["😂", "💔", "😭", "💭", "😮‍💨", "🔥"]

IG_TAGS = ["#reels", "#cartoon", "#animation", "#funny"]
YT_TAGS = ["#shorts", "#cartoon", "#animation"]

# ================= PRINT HELPER =================
def log(msg):
    print(f"[BOT] {msg}", flush=True)

# ================= CAPTION HELPERS =================
def ai_subtitle():
    return f"{random.choice(BASE_CAPTIONS)} {random.choice(EMOJIS)}"

def ig_caption():
    return f"{ai_subtitle()}\n\n{' '.join(random.sample(IG_TAGS, 3))}"

def yt_caption():
    return f"{ai_subtitle()} {' '.join(YT_TAGS)}"

# ================= FILE HELPERS =================
def read_file(path):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return set(f.read().splitlines())

def write_file(path, line):
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")

# ================= CLOUDINARY =================
def get_videos():
    log("Fetching videos from Cloudinary...")
    videos, cursor = [], None

    while True:
        params = {"type": "upload", "max_results": 100}
        if cursor:
            params["next_cursor"] = cursor

        r = requests.get(
            f"https://api.cloudinary.com/v1_1/{CLOUD_NAME}/resources/video",
            params=params,
            auth=HTTPBasicAuth(API_KEY, API_SECRET),
            timeout=30
        )
        r.raise_for_status()
        data = r.json()

        videos.extend(data.get("resources", []))
        cursor = data.get("next_cursor")
        if not cursor:
            break

    log(f"Total videos found: {len(videos)}")
    return videos

# ================= INSTAGRAM =================
def upload_instagram(video_url):
    log("Uploading to Instagram...")
    for attempt in range(3):
        r = requests.post(
            f"https://graph.facebook.com/v19.0/{IG_USER_ID}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": ig_caption(),
                "access_token": ACCESS_TOKEN
            }
        ).json()

        if "id" not in r:
            log(f"IG upload failed (attempt {attempt+1})")
            time.sleep(60)
            continue

        creation_id = r["id"]
        log("IG processing...")

        for _ in range(12):
            s = requests.get(
                f"https://graph.facebook.com/v19.0/{creation_id}",
                params={
                    "fields": "status_code",
                    "access_token": ACCESS_TOKEN
                }
            ).json()

            if s.get("status_code") == "FINISHED":
                break
            time.sleep(20)
        else:
            log("IG processing timeout")
            return False

        pub = requests.post(
            f"https://graph.facebook.com/v19.0/{IG_USER_ID}/media_publish",
            data={
                "creation_id": creation_id,
                "access_token": ACCESS_TOKEN
            }
        ).json()

        if "id" in pub:
            log("Instagram upload SUCCESS")
            return True

        time.sleep(90)

    log("Instagram upload FAILED")
    return False

# ================= YOUTUBE =================
def upload_youtube(video_path, title, retries=3):
    log("Uploading to YouTube...")
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.oauth2.credentials import Credentials

    SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    else:
        flow = InstalledAppFlow.from_client_secrets_file(
            "client_secret.json", SCOPES
        )
        creds = flow.run_local_server(port=0)
        with open("token.json", "w") as f:
            f.write(creds.to_json())

    youtube = build("youtube", "v3", credentials=creds)

    for attempt in range(retries):
        try:
            request = youtube.videos().insert(
                part="snippet,status",
                body={
                    "snippet": {
                        "title": title[:100],
                        "description": "#shorts",
                        "tags": ["shorts", "cartoon", "animation"],
                        "categoryId": "23"
                    },
                    "status": {"privacyStatus": "public"}
                },
                media_body=MediaFileUpload(video_path, resumable=True)
            )
            request.execute()
            log("YouTube upload SUCCESS")
            return True
        except Exception as e:
            log(f"YouTube error (attempt {attempt+1}): {e}")
            time.sleep(30)

    log("YouTube upload FAILED")
    return False

# ================= MAIN =================
log("BOT STARTED")

ig_uploaded = read_file(IG_LOG)
yt_uploaded = read_file(YT_LOG)

videos = get_videos()

for v in videos:
    url = v.get("secure_url")
    if not url:
        continue

    if url in ig_uploaded and url in yt_uploaded:
        continue

    log("Selected new video")

    ig_done = url in ig_uploaded
    yt_done = url in yt_uploaded

    if not ig_done:
        ig_done = upload_instagram(url)

    if not yt_done:
        log("Downloading video for YouTube...")
        with open("video.mp4", "wb") as f:
            f.write(requests.get(url).content)
        yt_done = upload_youtube("video.mp4", yt_caption())

    if ig_done:
        write_file(IG_LOG, url)
        log("IG log updated")

    if yt_done:
        write_file(YT_LOG, url)
        log("YT log updated")

    if ig_done and yt_done:
        log("Video fully processed")
    else:
        log("Partial failure – will retry next run")

    break

subprocess.run(["git", "add", IG_LOG, YT_LOG])
subprocess.run(["git", "commit", "-m", "update upload logs"], check=False)
subprocess.run(["git", "push"], check=False)

log("BOT FINISHED")
