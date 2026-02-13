"""
YouTube API client for SatootaTV Dashboard.
Supports YouTube Data API v3 (API key) and optionally YouTube Analytics API (OAuth 2.0).
"""

from __future__ import annotations

import os
import re
import isodate
from datetime import datetime, timedelta
from typing import List, Dict
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

# Data API v3 scopes (no OAuth needed, just API key)
# Analytics API scopes (OAuth needed)
ANALYTICS_SCOPES = ["https://www.googleapis.com/auth/yt-analytics.readonly"]


class YouTubeDataClient:
    """Wrapper for YouTube Data API v3 (API key authentication)."""

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.youtube = build("youtube", "v3", developerKey=api_key)

    def get_channel_stats(self, channel_id: str) -> dict:
        """Get channel-level statistics."""
        response = (
            self.youtube.channels()
            .list(
                part="snippet,statistics,contentDetails",
                id=channel_id,
                fields="items(snippet(title,thumbnails/default/url,publishedAt),"
                "statistics,contentDetails/relatedPlaylists/uploads)",
            )
            .execute()
        )
        if not response.get("items"):
            raise ValueError(f"Channel not found: {channel_id}")

        item = response["items"][0]
        stats = item["statistics"]
        snippet = item["snippet"]
        uploads_playlist = item["contentDetails"]["relatedPlaylists"]["uploads"]

        return {
            "channel_title": snippet["title"],
            "thumbnail_url": snippet["thumbnails"]["default"]["url"],
            "published_at": snippet["publishedAt"],
            "subscriber_count": int(stats.get("subscriberCount", 0)),
            "total_views": int(stats.get("viewCount", 0)),
            "video_count": int(stats.get("videoCount", 0)),
            "uploads_playlist_id": uploads_playlist,
        }

    def get_all_videos(self, uploads_playlist_id: str) -> list[dict]:
        """
        Fetch all videos from the uploads playlist.
        Uses playlistItems.list (1 quota unit/page) instead of search.list (100 units).
        Then batches videos.list calls for full statistics.
        """
        video_ids = []
        next_page_token = None

        # Step 1: Get all video IDs from uploads playlist
        while True:
            response = (
                self.youtube.playlistItems()
                .list(
                    part="contentDetails",
                    playlistId=uploads_playlist_id,
                    maxResults=50,
                    pageToken=next_page_token,
                    fields="nextPageToken,items/contentDetails/videoId",
                )
                .execute()
            )
            for item in response.get("items", []):
                video_ids.append(item["contentDetails"]["videoId"])

            next_page_token = response.get("nextPageToken")
            if not next_page_token:
                break

        # Step 2: Batch fetch video details (50 at a time)
        videos = []
        for i in range(0, len(video_ids), 50):
            batch_ids = video_ids[i : i + 50]
            response = (
                self.youtube.videos()
                .list(
                    part="snippet,statistics,contentDetails",
                    id=",".join(batch_ids),
                    fields="items(id,snippet(title,publishedAt,thumbnails/medium/url,"
                    "tags,categoryId),statistics,contentDetails/duration)",
                )
                .execute()
            )
            for item in response.get("items", []):
                videos.append(self._parse_video(item))

        return videos

    def _parse_video(self, item: dict) -> dict:
        """Parse a video API response into a clean dict."""
        snippet = item["snippet"]
        stats = item.get("statistics", {})
        duration_iso = item["contentDetails"]["duration"]

        # Parse ISO 8601 duration to seconds
        try:
            duration_seconds = int(isodate.parse_duration(duration_iso).total_seconds())
        except Exception:
            duration_seconds = 0

        # Detect Shorts: duration <= 60s
        is_short = duration_seconds <= 60 and duration_seconds > 0

        views = int(stats.get("viewCount", 0))
        likes = int(stats.get("likeCount", 0))
        comments = int(stats.get("commentCount", 0))

        # Engagement rate: (likes + comments) / views
        engagement_rate = (likes + comments) / views if views > 0 else 0

        return {
            "video_id": item["id"],
            "title": snippet["title"],
            "published_at": snippet["publishedAt"],
            "published_date": datetime.fromisoformat(
                snippet["publishedAt"].replace("Z", "+00:00")
            ),
            "thumbnail_url": snippet.get("thumbnails", {})
            .get("medium", {})
            .get("url", ""),
            "tags": snippet.get("tags", []),
            "category_id": snippet.get("categoryId", ""),
            "duration_seconds": duration_seconds,
            "duration_formatted": self._format_duration(duration_seconds),
            "is_short": is_short,
            "views": views,
            "likes": likes,
            "comments": comments,
            "engagement_rate": round(engagement_rate, 4),
        }

    @staticmethod
    def _format_duration(seconds: int) -> str:
        """Format seconds into HH:MM:SS or MM:SS."""
        if seconds <= 0:
            return "0:00"
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60
        if hours > 0:
            return f"{hours}:{minutes:02d}:{secs:02d}"
        return f"{minutes}:{secs:02d}"


class YouTubeAnalyticsClient:
    """
    Wrapper for YouTube Analytics API (OAuth 2.0 authentication).
    Optional enhancement — provides watch time, revenue, demographics, traffic sources.
    """

    TOKEN_FILE = "token.json"
    CLIENT_SECRETS_FILE = "client_secrets.json"

    def __init__(self):
        self.credentials = None
        self.analytics = None
        self._load_credentials()

    def _load_credentials(self):
        """Load saved OAuth credentials if available."""
        if os.path.exists(self.TOKEN_FILE):
            self.credentials = Credentials.from_authorized_user_file(
                self.TOKEN_FILE, ANALYTICS_SCOPES
            )
            if self.credentials and self.credentials.valid:
                self.analytics = build(
                    "youtubeAnalytics", "v2", credentials=self.credentials
                )

    @property
    def is_connected(self) -> bool:
        return self.analytics is not None

    def authenticate(self):
        """Run OAuth consent flow (opens browser)."""
        if not os.path.exists(self.CLIENT_SECRETS_FILE):
            raise FileNotFoundError(
                f"OAuth client secrets file not found: {self.CLIENT_SECRETS_FILE}. "
                "Download it from Google Cloud Console > APIs & Services > Credentials."
            )
        flow = InstalledAppFlow.from_client_secrets_file(
            self.CLIENT_SECRETS_FILE, ANALYTICS_SCOPES
        )
        self.credentials = flow.run_local_server(port=8090)

        # Save credentials for future sessions
        with open(self.TOKEN_FILE, "w") as f:
            f.write(self.credentials.to_json())

        self.analytics = build(
            "youtubeAnalytics", "v2", credentials=self.credentials
        )

    def get_watch_time_data(
        self, start_date: str, end_date: str
    ) -> list[dict]:
        """
        Get daily watch time metrics.
        Returns list of dicts with: date, views, estimatedMinutesWatched, averageViewDuration
        """
        if not self.is_connected:
            return []

        response = (
            self.analytics.reports()
            .query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics="views,estimatedMinutesWatched,averageViewDuration",
                dimensions="day",
                sort="day",
            )
            .execute()
        )
        return self._parse_report(response)

    def get_revenue_data(self, start_date: str, end_date: str) -> list[dict]:
        """
        Get daily revenue metrics.
        Returns list of dicts with: date, estimatedRevenue, estimatedAdRevenue, rpm, cpm
        """
        if not self.is_connected:
            return []

        response = (
            self.analytics.reports()
            .query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics="estimatedRevenue,estimatedAdRevenue,grossRevenue,cpm",
                dimensions="day",
                sort="day",
            )
            .execute()
        )
        return self._parse_report(response)

    def get_traffic_sources(
        self, start_date: str, end_date: str
    ) -> list[dict]:
        """Get views by traffic source type."""
        if not self.is_connected:
            return []

        response = (
            self.analytics.reports()
            .query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics="views,estimatedMinutesWatched",
                dimensions="insightTrafficSourceType",
                sort="-views",
            )
            .execute()
        )
        return self._parse_report(response)

    def get_demographics(self, start_date: str, end_date: str) -> dict:
        """Get audience demographics (age group + gender)."""
        if not self.is_connected:
            return {"age_gender": [], "countries": []}

        # Age + gender breakdown
        age_response = (
            self.analytics.reports()
            .query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics="viewerPercentage",
                dimensions="ageGroup,gender",
                sort="ageGroup",
            )
            .execute()
        )

        # Top countries
        country_response = (
            self.analytics.reports()
            .query(
                ids="channel==MINE",
                startDate=start_date,
                endDate=end_date,
                metrics="views,estimatedMinutesWatched",
                dimensions="country",
                sort="-views",
                maxResults=20,
            )
            .execute()
        )

        return {
            "age_gender": self._parse_report(age_response),
            "countries": self._parse_report(country_response),
        }

    @staticmethod
    def _parse_report(response: dict) -> list[dict]:
        """Parse YouTube Analytics API report response into list of dicts."""
        headers = [h["name"] for h in response.get("columnHeaders", [])]
        rows = response.get("rows", [])
        return [dict(zip(headers, row)) for row in rows]
