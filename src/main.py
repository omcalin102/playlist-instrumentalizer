import json
import re
import sys
import html
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]

ROOT = Path(__file__).resolve().parents[1]
TOKEN_FILE = ROOT / "token.json"
CREDENTIALS_FILE = ROOT / "credentials.json"
OUTPUT_DIR = ROOT / "output"
STATE_FILE = OUTPUT_DIR / "run_state.json"


def get_youtube_client():
    """
    Authenticate the user and return an authorized YouTube API client.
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
                    "credentials.json not found. Download your Desktop OAuth client "
                    "from Google Cloud Console and place it in the repo root."
                )

            flow = InstalledAppFlow.from_client_secrets_file(
                str(CREDENTIALS_FILE), SCOPES
            )

            creds = flow.run_local_server(
                host="localhost",
                port=8080,
                open_browser=False,
                success_message=(
                    "Authentication complete. You can close this tab and return to PowerShell."
                ),
                authorization_prompt_message=(
                    "\nOpen this URL in your browser and complete login:\n{url}\n"
                ),
            )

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

        raise ValueError("Could not find a playlist ID in the provided URL.")

    return url_or_id.strip()


def clean_title(raw: str) -> str:
    """
    Strip common YouTube title clutter to improve search quality.
    """
    text = html.unescape(raw)

    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(r"\([^)]*\)", " ", text)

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

    text = re.sub(r"[|/]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" -–—")
    return text.strip()


def fetch_playlist_items(youtube, playlist_id: str):
    """
    Read all usable videos from the source playlist.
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
            title = snippet.get("title", "")

            if not video_id or title in ("Deleted video", "Private video"):
                continue

            items.append(
                {
                    "source_video_id": video_id,
                    "source_title": html.unescape(title),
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
    Score a YouTube search result for how likely it is to be a good instrumental match.
    """
    title = html.unescape(candidate_title).lower()
    channel = html.unescape(candidate_channel).lower()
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

    query_words = {
        w
        for w in re.findall(r"[a-z0-9]+", query)
        if len(w) > 2 and w not in {"the", "and", "for", "with"}
    }
    title_words = set(re.findall(r"[a-z0-9]+", title))

    overlap = len(query_words & title_words)
    score += overlap * 5

    known_channel_signals = ["karaoke", "instrumental", "backing track"]
    if any(sig in channel for sig in known_channel_signals):
        score += 10

    # Mild penalty for "cover", but not too harsh because some instrumentals are covers
    if "cover" in title:
        score -= 10

    return score


def is_quota_error(error: HttpError) -> bool:
    """
    Detect whether a Google API error is a quota exhaustion error.
    """
    try:
        return error.resp.status == 403 and b"quotaExceeded" in error.content
    except Exception:
        return False


def search_best_instrumental(youtube, track_title: str):
    """
    Search YouTube for likely instrumental versions and choose the highest-scoring result.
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
        title = html.unescape(snippet.get("title", ""))
        channel = html.unescape(snippet.get("channelTitle", ""))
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

    if best["score"] < 20:
        return None

    return best


def create_playlist(
    youtube,
    title: str,
    description: str = "",
    privacy_status: str = "private",
) -> str:
    """
    Create the destination playlist.
    """
    body = {
        "snippet": {
            "title": title,
            "description": description,
        },
        "status": {
            "privacyStatus": privacy_status,
        },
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
    Add a single video to the destination playlist.
    """
    body = {
        "snippet": {
            "playlistId": playlist_id,
            "resourceId": {
                "kind": "youtube#video",
                "videoId": video_id,
            },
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


def ensure_output_dir():
    OUTPUT_DIR.mkdir(exist_ok=True)


def load_state():
    """
    Load prior run state if it exists.
    """
    ensure_output_dir()

    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))

    return None


def save_state(state: dict):
    """
    Persist run state after each processed track.
    """
    ensure_output_dir()
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def save_report(report: dict, filename: str):
    """
    Save a JSON report for review after the run.
    """
    ensure_output_dir()
    path = OUTPUT_DIR / filename
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def initialize_or_resume_state(youtube, source_playlist_id: str, new_playlist_title: str, source_items: list):
    """
    Resume an existing run if the source playlist matches, otherwise start a fresh one.
    """
    state = load_state()

    if state and state.get("source_playlist_id") == source_playlist_id:
        print("\nResuming previous run from saved state.")
        return state

    destination_playlist_id = create_playlist(
        youtube,
        title=new_playlist_title,
        description="Auto-generated instrumental playlist.",
        privacy_status="private",
    )

    state = {
        "source_playlist_id": source_playlist_id,
        "destination_playlist_id": destination_playlist_id,
        "next_index": 0,
        "total_tracks": len(source_items),
        "matched": [],
        "unmatched": [],
        "quota_hit": False,
    }

    save_state(state)
    print("\nStarted a fresh run.")
    return state


def already_processed_source_titles(state: dict):
    processed = set()
    for item in state.get("matched", []):
        processed.add(item["source_title"])
    for item in state.get("unmatched", []):
        processed.add(item["source_title"])
    return processed


def run(source_playlist_url_or_id: str, new_playlist_title: str):
    """
    Main orchestration function.
    """
    youtube = get_youtube_client()

    source_playlist_id = extract_playlist_id(source_playlist_url_or_id)
    source_items = fetch_playlist_items(youtube, source_playlist_id)

    if not source_items:
        raise RuntimeError("No usable videos found in the source playlist.")

    state = initialize_or_resume_state(
        youtube,
        source_playlist_id=source_playlist_id,
        new_playlist_title=new_playlist_title,
        source_items=source_items,
    )

    destination_playlist_id = state["destination_playlist_id"]
    processed_titles = already_processed_source_titles(state)

    total = len(source_items)
    start_index = state.get("next_index", 0)

    for idx in range(start_index, total):
        item = source_items[idx]

        # Secondary protection against accidental duplicates
        if item["source_title"] in processed_titles:
            state["next_index"] = idx + 1
            save_state(state)
            continue

        query_title = item["clean_title"] or item["source_title"]
        print(f"[{idx + 1}/{total}] Searching: {query_title}")

        try:
            best = search_best_instrumental(youtube, query_title)

            if best:
                add_video_to_playlist(youtube, destination_playlist_id, best["video_id"])

                state["matched"].append(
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
                state["unmatched"].append(
                    {
                        "source_title": item["source_title"],
                        "query_title": query_title,
                    }
                )

                print("  -> No confident match found")

            state["next_index"] = idx + 1
            state["quota_hit"] = False
            save_state(state)

        except HttpError as error:
            if is_quota_error(error):
                state["quota_hit"] = True
                save_state(state)

                print("\nQuota exceeded for today.")
                print(f"Saved progress. Re-run tomorrow to continue from track {idx + 1}.")
                break

            raise

    report = {
        "source_playlist_id": state["source_playlist_id"],
        "destination_playlist_id": state["destination_playlist_id"],
        "matched_count": len(state["matched"]),
        "unmatched_count": len(state["unmatched"]),
        "next_index": state["next_index"],
        "total_tracks": state["total_tracks"],
        "quota_hit": state["quota_hit"],
        "matched": state["matched"],
        "unmatched": state["unmatched"],
    }

    report_path = save_report(report, "last_run_report.json")

    print("\nRun summary:")
    print(f"Destination playlist ID: {state['destination_playlist_id']}")
    print(f"Matched so far: {len(state['matched'])}")
    print(f"Unmatched so far: {len(state['unmatched'])}")
    print(f"Next index: {state['next_index']} / {state['total_tracks']}")
    print(f"Quota hit: {state['quota_hit']}")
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