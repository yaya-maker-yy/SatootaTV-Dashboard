from __future__ import annotations

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import os
from datetime import datetime, timedelta
from typing import Optional
from dotenv import load_dotenv

from youtube_client import YouTubeDataClient, YouTubeAnalyticsClient
from data_cache import (
    save_channel_snapshot,
    save_video_stats,
    get_channel_history,
    cache_get,
    cache_set,
    make_cache_key,
)
from insights_engine import generate_insights

load_dotenv()

# Plotly config for touch/iPad compatibility
PLOTLY_CONFIG = {
    "displayModeBar": True,
    "scrollZoom": False,
    "responsive": True,
    "modeBarButtonsToRemove": ["lasso2d", "select2d"],
}

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="SatootaTV Dashboard",
    page_icon="📺",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Custom CSS (iPad/Safari compatible) ──────────────────────────────────────
st.markdown(
    """
<style>
    /* Base layout */
    .main .block-container {
        padding-top: 1.5rem;
        padding-bottom: 1rem;
        max-width: 100%;
    }

    /* KPI cards */
    div[data-testid="stMetric"] {
        background-color: #0f2a52;
        padding: 12px 16px;
        border-radius: 10px;
        border-left: 4px solid #d4af37;
        color: white;
    }
    div[data-testid="stMetric"] label { color: #ccc !important; font-size: 0.8rem !important; }
    div[data-testid="stMetric"] div[data-testid="stMetricValue"] { color: white !important; font-size: 1.4rem !important; }
    div[data-testid="stMetric"] div[data-testid="stMetricDelta"] { font-size: 0.8rem !important; }

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 4px;
        overflow-x: auto;
        -webkit-overflow-scrolling: touch;
        flex-wrap: nowrap;
    }
    .stTabs [data-baseweb="tab"] {
        background-color: #f0f2f6;
        border-radius: 6px 6px 0 0;
        padding: 8px 14px;
        font-weight: 600;
        white-space: nowrap;
        flex-shrink: 0;
    }
    .stTabs [aria-selected="true"] {
        background-color: #0f2a52 !important;
        color: white !important;
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background-color: #0f2a52;
    }
    section[data-testid="stSidebar"] * { color: white !important; }
    section[data-testid="stSidebar"] .stMultiSelect div[data-baseweb="tag"] { background-color: #d4af37; }
    section[data-testid="stSidebar"] hr { border-color: rgba(255,255,255,0.2); }

    /* Fix iframe/plotly rendering on iPad */
    iframe { max-width: 100% !important; }
    .stPlotlyChart { overflow: hidden !important; }

    /* Responsive */
    @media (max-width: 1024px) {
        div[data-testid="stMetric"] { padding: 10px 12px; }
        div[data-testid="stMetric"] div[data-testid="stMetricValue"] { font-size: 1.1rem !important; }
        .stTabs [data-baseweb="tab"] { padding: 6px 10px; font-size: 0.85rem; }
    }

    /* Insight cards */
    .insight-card {
        background: #f8f9fa;
        border-radius: 10px;
        padding: 16px 20px;
        margin-bottom: 12px;
        border-left: 4px solid #d4af37;
    }
    .insight-card.high { border-left-color: #e74c3c; }
    .insight-card.medium { border-left-color: #f39c12; }
    .insight-card.low { border-left-color: #27ae60; }
    .priority-badge {
        display: inline-block;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        color: white;
    }
    .priority-badge.high { background: #e74c3c; }
    .priority-badge.medium { background: #f39c12; }
    .priority-badge.low { background: #27ae60; }
</style>
""",
    unsafe_allow_html=True,
)

# ── Password protection ──────────────────────────────────────────────────────
def check_password() -> bool:
    """Simple password gate. Password from st.secrets (cloud) or .env (local)."""
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if st.session_state.authenticated:
        return True

    # Get password from secrets (cloud) or env (local)
    try:
        correct_password = st.secrets["app"]["password"]
    except (KeyError, FileNotFoundError):
        correct_password = os.getenv("APP_PASSWORD", "")

    # If no password is configured, skip the gate (local dev convenience)
    if not correct_password:
        return True

    st.markdown(
        f"<h2 style='text-align:center; color:#0f2a52;'>📺 SatootaTV Dashboard</h2>"
        f"<p style='text-align:center; color:#888;'>Enter password to access the dashboard</p>",
        unsafe_allow_html=True,
    )
    password = st.text_input("Password", type="password", label_visibility="collapsed",
                             placeholder="Enter password...")
    if password == correct_password:
        st.session_state.authenticated = True
        st.rerun()
    elif password:
        st.error("Incorrect password")
    st.stop()
    return False


check_password()

# ── Chart colors ─────────────────────────────────────────────────────────────
COLORS = {
    "primary": "#0f2a52",
    "gold": "#d4af37",
    "blue": "#2E86AB",
    "teal": "#1B998B",
    "orange": "#E8963E",
    "red": "#C73E1D",
    "purple": "#5C4D7D",
    "green": "#8EAF3E",
}


# ── Helper functions ─────────────────────────────────────────────────────────
def format_number(n: int) -> str:
    """Format number with K/M suffixes."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def filter_videos_by_date(videos: list[dict], days: int | None) -> list[dict]:
    """Filter videos by publication date within the given number of days."""
    if days is None:
        return videos
    cutoff = datetime.now(tz=videos[0]["published_date"].tzinfo if videos else None) - timedelta(days=days)
    return [v for v in videos if v["published_date"] >= cutoff]


def filter_videos_by_type(videos: list[dict], content_type: str) -> list[dict]:
    """Filter by Shorts / Long-form / All."""
    if content_type == "Shorts":
        return [v for v in videos if v["is_short"]]
    elif content_type == "Long-form":
        return [v for v in videos if not v["is_short"]]
    return videos


# ── Setup check ──────────────────────────────────────────────────────────────
# Try st.secrets first (Streamlit Cloud), fall back to .env (local dev)
try:
    api_key = st.secrets["youtube"]["api_key"]
except (KeyError, FileNotFoundError):
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()

try:
    channel_id = st.secrets["youtube"]["channel_id"]
except (KeyError, FileNotFoundError):
    channel_id = os.getenv("CHANNEL_ID", "").strip()

if not api_key or api_key == "your_api_key_here":
    st.title("📺 SatootaTV Dashboard — Setup Required")
    st.markdown("---")
    st.markdown("### Step 1: Get a YouTube Data API Key")
    st.markdown(
        """
    1. Go to [Google Cloud Console](https://console.cloud.google.com/)
    2. Create a new project (or select an existing one)
    3. Go to **APIs & Services** > **Library**
    4. Search for **YouTube Data API v3** and click **Enable**
    5. Go to **APIs & Services** > **Credentials**
    6. Click **Create Credentials** > **API Key**
    7. Copy the API key
    """
    )
    st.markdown("### Step 2: Find Your Channel ID")
    st.markdown(
        """
    1. Go to [YouTube](https://www.youtube.com) and navigate to your channel
    2. The URL will look like `youtube.com/channel/UCxxxxxxxxxx` — copy the `UC...` part
    3. Or use a tool like [Comment Picker](https://commentpicker.com/youtube-channel-id.php)
    """
    )
    st.markdown("### Step 3: Configure")
    st.markdown(
        """
    Create a `.env` file in the SatootaTV folder:
    ```
    YOUTUBE_API_KEY=your_actual_api_key
    CHANNEL_ID=your_channel_id
    ```
    Then restart the dashboard.
    """
    )
    st.stop()


# ── Load data ────────────────────────────────────────────────────────────────
@st.cache_data(ttl=3600)
def load_channel_data(_api_key: str, _channel_id: str):
    """Load channel stats and all videos from YouTube Data API."""
    client = YouTubeDataClient(_api_key)
    stats = client.get_channel_stats(_channel_id)
    videos = client.get_all_videos(stats["uploads_playlist_id"])

    # Save snapshots for historical tracking
    save_channel_snapshot(_channel_id, stats)
    save_video_stats(videos)

    return stats, videos


try:
    channel_stats, all_videos = load_channel_data(api_key, channel_id)
except Exception as e:
    st.error(f"Failed to load data from YouTube API: {e}")
    st.info("Check your API key and Channel ID in the .env file.")
    st.stop()

# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    # Channel info
    st.image(channel_stats["thumbnail_url"], width=80)
    st.markdown(f"### {channel_stats['channel_title']}")
    st.markdown("---")

    # Time range
    st.markdown("**Time Range**")
    time_range = st.radio(
        "Select period",
        ["Last 7 days", "Last 28 days", "Last 90 days", "Lifetime", "Custom"],
        index=1,
        label_visibility="collapsed",
    )

    days_filter = None
    if time_range == "Last 7 days":
        days_filter = 7
    elif time_range == "Last 28 days":
        days_filter = 28
    elif time_range == "Last 90 days":
        days_filter = 90
    elif time_range == "Custom":
        col1, col2 = st.columns(2)
        start_date = col1.date_input("From", value=datetime.now() - timedelta(days=30))
        end_date = col2.date_input("To", value=datetime.now())
        days_filter = (end_date - start_date).days

    st.markdown("---")

    # Content type filter
    st.markdown("**Content Type**")
    content_type = st.radio(
        "Filter content",
        ["All", "Shorts", "Long-form"],
        index=0,
        label_visibility="collapsed",
    )

    st.markdown("---")

    # API status
    st.markdown("**API Status**")
    st.success("Data API: Connected")

    analytics_client = YouTubeAnalyticsClient()
    if analytics_client.is_connected:
        st.success("Analytics API: Connected")
    else:
        st.warning("Analytics API: Not connected")

# ── Apply filters ────────────────────────────────────────────────────────────
filtered_videos = filter_videos_by_date(all_videos, days_filter)
filtered_videos = filter_videos_by_type(filtered_videos, content_type)

if not filtered_videos:
    st.warning("No videos found for the selected filters. Try adjusting the time range or content type.")
    filtered_videos = all_videos  # Fallback to all

df = pd.DataFrame(filtered_videos)

# ── Header ───────────────────────────────────────────────────────────────────
st.markdown(
    f"<h2 style='color: {COLORS['primary']}; margin-bottom: 0;'>📺 {channel_stats['channel_title']} — Dashboard</h2>",
    unsafe_allow_html=True,
)
st.markdown(
    f"<p style='color: #888; margin-top: 0;'>Last updated: {datetime.now().strftime('%B %d, %Y %H:%M')}</p>",
    unsafe_allow_html=True,
)

# ── Tabs ─────────────────────────────────────────────────────────────────────
tab_overview, tab_videos, tab_growth, tab_engagement, tab_revenue, tab_insights = st.tabs(
    ["Overview", "Videos", "Growth", "Engagement", "Revenue", "Insights & Actions"]
)

# ═══════════════════════════════════════════════════════════════════════════════
# TAB: OVERVIEW
# ═══════════════════════════════════════════════════════════════════════════════
with tab_overview:
    # KPI Row
    k1, k2, k3, k4, k5 = st.columns(5)

    total_views_period = df["views"].sum()
    total_likes_period = df["likes"].sum()
    avg_views = int(df["views"].mean()) if len(df) > 0 else 0

    k1.metric("Subscribers", format_number(channel_stats["subscriber_count"]))
    k2.metric("Total Views", format_number(channel_stats["total_views"]))
    k3.metric("Watch Hours", "N/A", help="Connect YouTube Analytics API for watch time data")
    k4.metric("Est. Revenue", "N/A", help="Connect YouTube Analytics API for revenue data")
    k5.metric("Avg Views/Video", format_number(avg_views))

    st.markdown("---")

    # Charts row
    col1, col2 = st.columns(2)

    with col1:
        # Views over time
        if "published_date" in df.columns and len(df) > 0:
            views_df = df.copy()
            views_df["date"] = views_df["published_date"].dt.date
            daily_views = views_df.groupby("date")["views"].sum().reset_index()
            daily_views.columns = ["Date", "Views"]

            fig = px.line(
                daily_views,
                x="Date",
                y="Views",
                title="Views by Publish Date",
                color_discrete_sequence=[COLORS["blue"]],
            )
            fig.update_layout(
                plot_bgcolor="white",
                paper_bgcolor="white",
                font_color=COLORS["primary"],
                title_font_size=16,
            )
            st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)

    with col2:
        # Shorts vs Long-form distribution
        shorts_count = len(df[df["is_short"]])
        longform_count = len(df[~df["is_short"]])
        shorts_views = df[df["is_short"]]["views"].sum()
        longform_views = df[~df["is_short"]]["views"].sum()

        type_df = pd.DataFrame(
            {
                "Type": ["Shorts", "Long-form"],
                "Videos": [shorts_count, longform_count],
                "Views": [shorts_views, longform_views],
            }
        )

        fig = px.pie(
            type_df,
            values="Views",
            names="Type",
            title="Views: Shorts vs Long-form",
            color_discrete_sequence=[COLORS["gold"], COLORS["primary"]],
            hole=0.4,
        )
        fig.update_layout(
            paper_bgcolor="white",
            font_color=COLORS["primary"],
            title_font_size=16,
        )
        st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)

    # Upload timeline
    if len(df) > 1:
        upload_df = df.copy()
        upload_df["month"] = upload_df["published_date"].dt.to_period("M").astype(str)
        monthly_uploads = upload_df.groupby("month").size().reset_index(name="Videos Published")

        fig = px.bar(
            monthly_uploads,
            x="month",
            y="Videos Published",
            title="Upload Frequency (Monthly)",
            color_discrete_sequence=[COLORS["teal"]],
        )
        fig.update_layout(
            plot_bgcolor="white",
            paper_bgcolor="white",
            font_color=COLORS["primary"],
            xaxis_title="Month",
            title_font_size=16,
        )
        st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB: VIDEOS
# ═══════════════════════════════════════════════════════════════════════════════
with tab_videos:
    st.subheader("Top Performing Videos")

    # Sortable table
    display_df = df[["title", "views", "likes", "comments", "engagement_rate", "duration_formatted", "is_short", "published_date"]].copy()
    display_df.columns = ["Title", "Views", "Likes", "Comments", "Engagement Rate", "Duration", "Is Short", "Published"]
    display_df["Published"] = display_df["Published"].dt.strftime("%Y-%m-%d")
    display_df["Engagement Rate"] = (display_df["Engagement Rate"] * 100).round(2).astype(str) + "%"
    display_df = display_df.sort_values("Views", ascending=False).reset_index(drop=True)
    display_df.index += 1  # 1-based ranking

    st.dataframe(display_df, use_container_width=True, height=400)

    st.markdown("---")

    col1, col2 = st.columns(2)

    with col1:
        # Scatter: Views vs Engagement
        if len(df) > 0:
            fig = px.scatter(
                df,
                x="views",
                y="engagement_rate",
                size="comments",
                hover_name="title",
                title="Views vs Engagement Rate",
                color="is_short",
                color_discrete_map={True: COLORS["gold"], False: COLORS["primary"]},
                labels={"is_short": "Is Short", "views": "Views", "engagement_rate": "Engagement Rate"},
                size_max=30,
            )
            fig.update_layout(
                plot_bgcolor="white",
                paper_bgcolor="white",
                font_color=COLORS["primary"],
                title_font_size=16,
            )
            st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)

    with col2:
        # Top 10 by views
        top10 = df.nlargest(10, "views")
        fig = px.bar(
            top10,
            x="views",
            y="title",
            orientation="h",
            title="Top 10 Videos by Views",
            color_discrete_sequence=[COLORS["blue"]],
        )
        fig.update_layout(
            plot_bgcolor="white",
            paper_bgcolor="white",
            font_color=COLORS["primary"],
            yaxis={"categoryorder": "total ascending"},
            yaxis_title="",
            xaxis_title="Views",
            title_font_size=16,
            height=400,
        )
        st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB: GROWTH
# ═══════════════════════════════════════════════════════════════════════════════
with tab_growth:
    st.subheader("Channel Growth")

    # Historical data from cache
    history = get_channel_history(channel_id)

    if len(history) > 1:
        hist_df = pd.DataFrame(history)
        hist_df["date"] = pd.to_datetime(hist_df["date"])

        col1, col2 = st.columns(2)

        with col1:
            fig = px.line(
                hist_df,
                x="date",
                y="subscriber_count",
                title="Subscriber Growth",
                color_discrete_sequence=[COLORS["gold"]],
            )
            fig.update_layout(
                plot_bgcolor="white",
                paper_bgcolor="white",
                font_color=COLORS["primary"],
                xaxis_title="Date",
                yaxis_title="Subscribers",
                title_font_size=16,
            )
            st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)

        with col2:
            fig = px.line(
                hist_df,
                x="date",
                y="total_views",
                title="Total Views Growth",
                color_discrete_sequence=[COLORS["blue"]],
            )
            fig.update_layout(
                plot_bgcolor="white",
                paper_bgcolor="white",
                font_color=COLORS["primary"],
                xaxis_title="Date",
                yaxis_title="Total Views",
                title_font_size=16,
            )
            st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)

        # Growth rate
        if len(hist_df) >= 7:
            latest = hist_df.iloc[-1]
            week_ago = hist_df[hist_df["date"] <= (latest["date"] - timedelta(days=7))].iloc[-1] if len(hist_df[hist_df["date"] <= (latest["date"] - timedelta(days=7))]) > 0 else hist_df.iloc[0]

            wow_subs = latest["subscriber_count"] - week_ago["subscriber_count"]
            wow_views = latest["total_views"] - week_ago["total_views"]

            g1, g2 = st.columns(2)
            g1.metric("Subscribers (WoW)", f"+{format_number(wow_subs)}")
            g2.metric("Views (WoW)", f"+{format_number(wow_views)}")
    else:
        st.info(
            "Growth tracking starts from your first dashboard visit. "
            "Come back tomorrow to see growth trends! "
            "Historical data will accumulate automatically with each visit."
        )

    # Milestone tracker
    st.markdown("---")
    st.subheader("Milestone Tracker")
    milestones = [100, 500, 1_000, 5_000, 10_000, 50_000, 100_000, 500_000, 1_000_000]
    subs = channel_stats["subscriber_count"]

    cols = st.columns(min(len(milestones), 5))
    for i, milestone in enumerate(milestones):
        col = cols[i % len(cols)]
        if subs >= milestone:
            col.markdown(f"✅ **{format_number(milestone)}**")
        else:
            remaining = milestone - subs
            col.markdown(f"⬜ {format_number(milestone)} ({format_number(remaining)} to go)")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB: ENGAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════
with tab_engagement:
    st.subheader("Engagement Analysis")

    # KPIs
    e1, e2, e3, e4 = st.columns(4)
    avg_engagement = df["engagement_rate"].mean() * 100 if len(df) > 0 else 0
    total_comments = df["comments"].sum()
    total_likes = df["likes"].sum()
    like_view_ratio = (total_likes / df["views"].sum() * 100) if df["views"].sum() > 0 else 0

    e1.metric("Avg Engagement Rate", f"{avg_engagement:.2f}%")
    e2.metric("Total Likes", format_number(total_likes))
    e3.metric("Total Comments", format_number(total_comments))
    e4.metric("Like/View Ratio", f"{like_view_ratio:.2f}%")

    st.markdown("---")

    col1, col2 = st.columns(2)

    with col1:
        # Engagement rate by video (top 15)
        top_engage = df.nlargest(15, "engagement_rate")
        fig = px.bar(
            top_engage,
            x="engagement_rate",
            y="title",
            orientation="h",
            title="Top 15 Videos by Engagement Rate",
            color_discrete_sequence=[COLORS["teal"]],
        )
        fig.update_layout(
            plot_bgcolor="white",
            paper_bgcolor="white",
            font_color=COLORS["primary"],
            yaxis={"categoryorder": "total ascending"},
            xaxis_title="Engagement Rate",
            yaxis_title="",
            title_font_size=16,
            height=500,
        )
        fig.update_xaxes(tickformat=".1%")
        st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)

    with col2:
        # Comments per video (top 15)
        top_comments = df.nlargest(15, "comments")
        fig = px.bar(
            top_comments,
            x="comments",
            y="title",
            orientation="h",
            title="Top 15 Videos by Comments",
            color_discrete_sequence=[COLORS["orange"]],
        )
        fig.update_layout(
            plot_bgcolor="white",
            paper_bgcolor="white",
            font_color=COLORS["primary"],
            yaxis={"categoryorder": "total ascending"},
            xaxis_title="Comments",
            yaxis_title="",
            title_font_size=16,
            height=500,
        )
        st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)

    # Best posting time heatmap
    st.markdown("---")
    st.subheader("Best Posting Time")

    if len(df) > 0 and "published_date" in df.columns:
        heatmap_df = df.copy()
        heatmap_df["day_of_week"] = heatmap_df["published_date"].dt.day_name()
        heatmap_df["hour"] = heatmap_df["published_date"].dt.hour

        day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        pivot = heatmap_df.pivot_table(
            values="views", index="day_of_week", columns="hour", aggfunc="mean"
        ).reindex(day_order)

        fig = px.imshow(
            pivot,
            title="Average Views by Publish Day & Hour (UTC)",
            labels={"x": "Hour (UTC)", "y": "Day of Week", "color": "Avg Views"},
            color_continuous_scale=["#f0f2f6", COLORS["gold"], COLORS["red"]],
            aspect="auto",
        )
        fig.update_layout(
            paper_bgcolor="white",
            font_color=COLORS["primary"],
            title_font_size=16,
        )
        st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB: REVENUE (Analytics API)
# ═══════════════════════════════════════════════════════════════════════════════
with tab_revenue:
    st.subheader("Revenue & Monetization")

    if not analytics_client.is_connected:
        st.markdown("### Connect YouTube Analytics API")
        st.markdown(
            """
        To see revenue, watch time, and audience data, you need to connect the YouTube Analytics API.
        This requires OAuth 2.0 authentication (a one-time setup).

        **Setup Steps:**
        1. Go to [Google Cloud Console](https://console.cloud.google.com/)
        2. Enable the **YouTube Analytics API**
        3. Go to **Credentials** > **Create Credentials** > **OAuth 2.0 Client ID**
        4. Download the client secrets JSON file
        5. Save it as `client_secrets.json` in the SatootaTV folder
        6. Restart the dashboard and click "Connect" below
        """
        )
        st.markdown("---")
        st.markdown("**Once connected, you'll see:**")
        col1, col2 = st.columns(2)
        col1.markdown("- Total estimated revenue\n- RPM and CPM trends\n- Revenue by video")
        col2.markdown("- Ad impressions\n- Traffic source performance\n- Revenue trend charts")
    else:
        # Show revenue data
        end = datetime.now().strftime("%Y-%m-%d")
        start = (datetime.now() - timedelta(days=days_filter or 28)).strftime("%Y-%m-%d")

        revenue_data = analytics_client.get_revenue_data(start, end)
        if revenue_data:
            rev_df = pd.DataFrame(revenue_data)
            total_revenue = rev_df["estimatedRevenue"].sum()
            total_ad_revenue = rev_df["estimatedAdRevenue"].sum()

            r1, r2, r3 = st.columns(3)
            r1.metric("Estimated Revenue", f"${total_revenue:,.2f}")
            r2.metric("Ad Revenue", f"${total_ad_revenue:,.2f}")
            r3.metric("Avg Daily Revenue", f"${total_revenue / max(len(rev_df), 1):,.2f}")

            fig = px.line(
                rev_df,
                x="day",
                y="estimatedRevenue",
                title="Revenue Trend",
                color_discrete_sequence=[COLORS["gold"]],
            )
            fig.update_layout(
                plot_bgcolor="white",
                paper_bgcolor="white",
                font_color=COLORS["primary"],
                title_font_size=16,
            )
            st.plotly_chart(fig, use_container_width=True, config=PLOTLY_CONFIG)
        else:
            st.info("No revenue data available for the selected period.")


# ═══════════════════════════════════════════════════════════════════════════════
# TAB: INSIGHTS & ACTION PLANS
# ═══════════════════════════════════════════════════════════════════════════════
with tab_insights:
    st.subheader("AI-Generated Insights & Action Plans")

    # Generate insights
    insights = generate_insights(all_videos, channel_stats, analytics_client)

    if not insights:
        st.info("Not enough data to generate insights yet. Upload more videos and check back!")
    else:
        # Category filter
        categories = sorted(set(i.category for i in insights))
        selected_cats = st.multiselect(
            "Filter by category",
            categories,
            default=categories,
        )

        filtered_insights = [i for i in insights if i.category in selected_cats]

        if st.button("🔄 Refresh Insights"):
            st.cache_data.clear()
            st.rerun()

        for insight in filtered_insights:
            priority_class = insight.priority
            st.markdown(
                f"""
                <div class="insight-card {priority_class}">
                    <span class="priority-badge {priority_class}">{insight.priority}</span>
                    &nbsp; <strong style="color: {COLORS['primary']}; font-size: 1.1rem;">{insight.title}</strong>
                    <p style="color: #555; margin-top: 8px;">{insight.description}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if insight.metric_impact:
                st.markdown(f"**Potential Impact:** {insight.metric_impact}")

            with st.expander("📋 Action Plan", expanded=False):
                for j, action in enumerate(insight.action_plan, 1):
                    st.markdown(f"{j}. {action}")

            st.markdown("")
