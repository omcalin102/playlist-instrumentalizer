import json
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# We need read + write access to YouTube playlists.
SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]

ROOT = Path(__file__).resolve().parents[1]
TOKEN_FILE = ROOT / "token.json"
CREDENTIALS_FILE = ROOT / "credentials.json"
OUTPUT_DIR = ROOT / "output"


def get_youtube_client():
    """
    Authenticate the user locally and return an authorized YouTube API client.
    The first run opens a browser consent screen. Later runs reuse token.json.
    """
    creds = None

    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CREDENTIALS_FILE.exists():
                raise FileNotFoundError(
                    "credentials.json not found. Download your Desktop OAuth client file "
                    "from Google Cloud Console and place it in the repo root."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(CREDENTIALS_FILE), SCOPES
            )
            creds = flow.run_local_server(port=0)

        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")

    return build("youtube", "v3", credentials=creds)


def extract_playlist_id(url_or_id: str) -> str:
    """
    Accept either a raw playlist ID or a YouTube playlist URL.
    """
    if "youtube.com" in url_or_id or "youtu.be" in url_or_id:
        parsed = urlparse(url_or_id)
        qs = parse_qs(parsed.query)
        if "list" in qs and qs["list"]:
            return qs["list"][0]
        raise ValueError("Could not find playlist ID in the provided URL.")
    return url_or_id.strip()


def clean_title(raw: str) -> str:
    """
    Remove a lot of YouTube title noise so our search queries are cleaner.
    """
    text = raw

    # Remove bracketed clutter like [Official Video], (Lyrics), etc.
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(r"\([^)]*\)", " ", text)

    # Remove common noisy tags.
    noise_patterns = [
        r"\bofficial\b",
        r"\bvideo\b",
        r"\blyrics?\b",
        r"\baudio\b",
        r"\bvisuali[sz]er\b",
        r"\bremaster(?:ed)?\b",
        r"\bhd\b",
        r"\b4k\b",
        r"\bfeat\.?\b",
        r"\bft\.?\b",
        r"\bmv\b",
    ]
    for pattern in noise_patterns:
        text = re.sub(pattern, " ", text, flags=re.IGNORECASE)

    # Strip punctuation noise but keep enough for meaningful titles.
    text = re.sub(r"[|/]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" -–—")

    return text.strip()


def fetch_playlist_items(youtube, playlist_id: str):
    """
    Get all videos in the source playlist.
    """
    items = []
    next_page_token = None

    while True:
        response = (
            youtube.playlistItems()
            .list(
                part="snippet,contentDetails",
                playlistId=playlist_id,
                maxResults=50,
                pageToken=next_page_token,
            )
            .execute()
        )

        for item in response.get("items", []):
            snippet = item.get("snippet", {})
            resource = snippet.get("resourceId", {})
            video_id = resource.get("videoId")

            # Skip deleted/private placeholders
            title = snippet.get("title", "")
            if not video_id or title in ("Deleted video", "Private video"):
                continue

            items.append(
                {
                    "source_video_id": video_id,
                    "source_title": title,
                    "clean_title": clean_title(title),
                    "channel_title": snippet.get("videoOwnerChannelTitle")
                    or snippet.get("channelTitle", ""),
                }
            )

        next_page_token = response.get("nextPageToken")
        if not next_page_token:
            break

    return items


def score_candidate(track_query: str, candidate_title: str, candidate_channel: str) -> int:
    """
    Very simple scoring. Good enough for v1.
    We strongly prefer titles that explicitly say instrumental / karaoke / backing track,
    and we penalise lyric videos, live clips, and shorts.
    """
    title = candidate_title.lower()
    channel = candidate_channel.lower()
    query = track_query.lower()

    score = 0

    positives = {
        "instrumental": 50,
        "karaoke": 40,
        "backing track": 35,
        "no vocals": 30,
        "minus one": 25,
    }
    negatives = {
        "live": -25,
        "lyrics": -30,
        "shorts": -30,
        "cover": -10,   # mild penalty, because many instrumentals are covers
        "reaction": -40,
        "slowed": -25,
        "reverb": -25,
        "8d": -25,
    }

    for word, value in positives.items():
        if word in title:
            score += value

    for word, value in negatives.items():
        if word in title:
            score += value

    # Reward overlap between cleaned source title words and candidate title.
    query_words = {
        w for w in re.findall(r"[a-z0-9]+", query)
        if len(w) > 2 and w not in {"the", "and", "for", "with"}
    }
    title_words = set(re.findall(r"[a-z0-9]+", title))

    overlap = len(query_words & title_words)
    score += overlap * 5

    # Small bonus for known karaoke/instrumental channels.
    known_channel_signals = ["karaoke", "instrumental", "backing track"]
    if any(sig in channel for sig in known_channel_signals):
        score += 10

    return score


def search_best_instrumental(youtube, track_title: str):
    """
    Search YouTube for likely instrumental versions and pick the best-scoring result.
    """
    search_query = f"{track_title} instrumental OR karaoke OR backing track"

    response = (
        youtube.search()
        .list(
            part="snippet",
            q=search_query,
            type="video",
            maxResults=10,
            videoEmbeddable="true",
            safeSearch="none",
        )
        .execute()
    )

    candidates = []

    for item in response.get("items", []):
        video_id = item["id"]["videoId"]
        snippet = item["snippet"]
        title = snippet.get("title", "")
        channel = snippet.get("channelTitle", "")
        score = score_candidate(track_title, title, channel)

        candidates.append(
            {
                "video_id": video_id,
                "title": title,
                "channel": channel,
                "score": score,
            }
        )

    if not candidates:
        return None

    candidates.sort(key=lambda x: x["score"], reverse=True)
    best = candidates[0]

    # Basic safety threshold so we do not dump nonsense into the playlist.
    if best["score"] < 20:
        return None

    return best


def create_playlist(youtube, title: str, description: str = "", privacy_status: str = "private") -> str:
    """
    Create the destination playlist.
    """
    body = {
        "snippet": {
            "title": title,
            "description": description,
        },
        "status": {
            "privacyStatus": privacy_status
        }
    }

    response = (
        youtube.playlists()
        .insert(
            part="snippet,status",
            body=body,
        )
        .execute()
    )
    return response["id"]


def add_video_to_playlist(youtube, playlist_id: str, video_id: str):
    """
    Insert a video into the playlist.
    """
    body = {
        "snippet": {
            "playlistId": playlist_id,
            "resourceId": {
                "kind": "youtube#video",
                "videoId": video_id,
            }
        }
    }

    (
        youtube.playlistItems()
        .insert(
            part="snippet",
            body=body,
        )
        .execute()
    )


def save_report(report: dict, filename: str):
    OUTPUT_DIR.mkdir(exist_ok=True)
    path = OUTPUT_DIR / filename
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def run(source_playlist_url_or_id: str, new_playlist_title: str):
    youtube = get_youtube_client()

    source_playlist_id = extract_playlist_id(source_playlist_url_or_id)
    source_items = fetch_playlist_items(youtube, source_playlist_id)

    if not source_items:
        raise RuntimeError("No usable videos found in the source playlist.")

    destination_playlist_id = create_playlist(
        youtube,
        title=new_playlist_title,
        description="Auto-generated instrumental playlist.",
        privacy_status="private",
    )

    matched = []
    unmatched = []

    total = len(source_items)
    for idx, item in enumerate(source_items, start=1):
        query_title = item["clean_title"] or item["source_title"]
        print(f"[{idx}/{total}] Searching: {query_title}")

        best = search_best_instrumental(youtube, query_title)

        if best:
            add_video_to_playlist(youtube, destination_playlist_id, best["video_id"])
            matched.append(
                {
                    "source_title": item["source_title"],
                    "query_title": query_title,
                    "matched_video_id": best["video_id"],
                    "matched_title": best["title"],
                    "matched_channel": best["channel"],
                    "score": best["score"],
                }
            )
            print(f"  -> Added: {best['title']} [{best['score']}]")
        else:
            unmatched.append(
                {
                    "source_title": item["source_title"],
                    "query_title": query_title,
                }
            )
            print("  -> No confident match found")

    report = {
        "source_playlist_id": source_playlist_id,
        "destination_playlist_id": destination_playlist_id,
        "matched_count": len(matched),
        "unmatched_count": len(unmatched),
        "matched": matched,
        "unmatched": unmatched,
    }

    report_path = save_report(report, "last_run_report.json")

    print("\nDone.")
    print(f"Destination playlist ID: {destination_playlist_id}")
    print(f"Matched: {len(matched)}")
    print(f"Unmatched: {len(unmatched)}")
    print(f"Report saved to: {report_path}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(
            "Usage:\n"
            "  python src/main.py <source_playlist_url_or_id> <new_playlist_title>\n\n"
            "Example:\n"
            '  python src/main.py "https://www.youtube.com/playlist?list=PLxxxx" "Study Instrumentals"'
        )
        sys.exit(1)

    source = sys.argv[1]
    title = sys.argv[2]
    run(source, title)