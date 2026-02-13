"""
AI-Generated Insights Engine for SatootaTV Dashboard.
Analyzes video data patterns and generates actionable insights with step-by-step action plans.
All rule-based — no external AI API required.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import Counter
from typing import List, Optional
import statistics


@dataclass
class Insight:
    title: str
    description: str
    action_plan: list[str]
    priority: str  # "high", "medium", "low"
    category: str  # "content", "growth", "engagement", "revenue", "timing"
    metric_impact: str = ""


def generate_insights(
    videos: list[dict],
    channel_stats: dict,
    analytics_client=None,
) -> list[Insight]:
    """
    Generate all insights from available data.
    Returns a list of Insight objects sorted by priority (high first).
    """
    if not videos:
        return []

    insights = []

    insights.extend(_content_type_analysis(videos))
    insights.extend(_upload_frequency_analysis(videos))
    insights.extend(_best_performing_topics(videos))
    insights.extend(_engagement_anomalies(videos))
    insights.extend(_optimal_posting_time(videos))
    insights.extend(_growth_velocity(videos, channel_stats))
    insights.extend(_title_patterns(videos))
    insights.extend(_consistency_analysis(videos))

    # Sort: high > medium > low
    priority_order = {"high": 0, "medium": 1, "low": 2}
    insights.sort(key=lambda i: priority_order.get(i.priority, 3))

    return insights


# ── Rule 1: Content Type Analysis ────────────────────────────────────────────

def _content_type_analysis(videos: list[dict]) -> list[Insight]:
    """Compare Shorts vs long-form performance."""
    shorts = [v for v in videos if v["is_short"]]
    longform = [v for v in videos if not v["is_short"]]

    if not shorts or not longform:
        if not shorts and longform:
            return [
                Insight(
                    title="You're Not Making Shorts",
                    description=(
                        f"You have {len(longform)} long-form videos but zero Shorts. "
                        "YouTube Shorts can significantly boost channel discovery and subscriber growth."
                    ),
                    action_plan=[
                        "Identify your top 3 performing long-form videos",
                        "Extract 1-2 key moments from each (under 60 seconds)",
                        "Upload them as Shorts with a strong hook in the first 2 seconds",
                        "Track performance over 2 weeks and compare to long-form upload days",
                        "Aim for 2-3 Shorts per week alongside your regular uploads",
                    ],
                    priority="high",
                    category="content",
                    metric_impact="Shorts can drive 2-5x more impressions for channel discovery",
                )
            ]
        return []

    avg_views_shorts = statistics.mean([v["views"] for v in shorts])
    avg_views_longform = statistics.mean([v["views"] for v in longform])
    avg_engage_shorts = statistics.mean([v["engagement_rate"] for v in shorts])
    avg_engage_longform = statistics.mean([v["engagement_rate"] for v in longform])

    ratio = avg_views_shorts / avg_views_longform if avg_views_longform > 0 else 0
    insights = []

    if ratio > 2:
        insights.append(
            Insight(
                title=f"Shorts Outperform Long-form {ratio:.1f}x",
                description=(
                    f"Your Shorts average {avg_views_shorts:,.0f} views vs "
                    f"{avg_views_longform:,.0f} for long-form ({ratio:.1f}x more). "
                    f"You have {len(shorts)} Shorts and {len(longform)} long-form videos."
                ),
                action_plan=[
                    "Increase Shorts production to at least 3 per week",
                    "Repurpose your best long-form content into Shorts",
                    "Focus Shorts on your most viral topics/formats",
                    "Use trending sounds and hashtags on Shorts",
                    "Test different Shorts formats: tips, reactions, behind-the-scenes",
                ],
                priority="high",
                category="content",
                metric_impact=f"+{int((ratio - 1) * 100)}% more views potential by shifting to more Shorts",
            )
        )
    elif ratio < 0.5:
        insights.append(
            Insight(
                title="Long-form Videos Outperform Your Shorts",
                description=(
                    f"Your long-form videos average {avg_views_longform:,.0f} views vs "
                    f"{avg_views_shorts:,.0f} for Shorts. Your audience prefers deeper content."
                ),
                action_plan=[
                    "Prioritize long-form content in your upload schedule",
                    "Invest more time in long-form production quality",
                    "Use Shorts as teasers/trailers for long-form videos",
                    "Optimize Shorts hooks — first 2 seconds must grab attention",
                    "Analyze which Shorts topics performed best and double down",
                ],
                priority="medium",
                category="content",
                metric_impact="Focus on long-form to maximize total watch time",
            )
        )
    else:
        pct_shorts = len(shorts) / (len(shorts) + len(longform)) * 100
        insights.append(
            Insight(
                title="Balanced Content Mix",
                description=(
                    f"Shorts and long-form perform similarly. "
                    f"Shorts: {avg_views_shorts:,.0f} avg views, Long-form: {avg_views_longform:,.0f}. "
                    f"Your mix is {pct_shorts:.0f}% Shorts / {100 - pct_shorts:.0f}% long-form."
                ),
                action_plan=[
                    "Maintain your current mix — it's working well",
                    "Experiment with increasing one format for 2 weeks to see if total views grow",
                    "Track which format drives more subscribers (not just views)",
                ],
                priority="low",
                category="content",
                metric_impact="Stable performance — optimize within current mix",
            )
        )

    return insights


# ── Rule 2: Upload Frequency Impact ──────────────────────────────────────────

def _upload_frequency_analysis(videos: list[dict]) -> list[Insight]:
    """Analyze how upload frequency correlates with view velocity."""
    if len(videos) < 5:
        return []

    # Group by week
    weekly = {}
    for v in videos:
        week = v["published_date"].isocalendar()[:2]  # (year, week)
        weekly.setdefault(week, []).append(v)

    if len(weekly) < 3:
        return []

    # Calculate avg views per video for weeks with different upload counts
    freq_performance = {}
    for week, vids in weekly.items():
        count = len(vids)
        avg_views = statistics.mean([v["views"] for v in vids])
        freq_performance.setdefault(count, []).append(avg_views)

    # Find optimal upload frequency
    freq_avg = {freq: statistics.mean(views) for freq, views in freq_performance.items()}
    if not freq_avg:
        return []

    best_freq = max(freq_avg, key=freq_avg.get)
    current_freq = len(videos) / max(len(weekly), 1)

    # Recent frequency (last 4 weeks)
    recent_videos = [v for v in videos if v["published_date"] >= datetime.now(tz=v["published_date"].tzinfo) - timedelta(days=28)]
    recent_weekly = len(recent_videos) / 4 if recent_videos else 0

    insights = []

    if best_freq > current_freq * 1.3:
        insights.append(
            Insight(
                title=f"Upload More: {best_freq} Videos/Week is Your Sweet Spot",
                description=(
                    f"Weeks with {best_freq} uploads average {freq_avg[best_freq]:,.0f} views per video, "
                    f"but you're currently posting ~{recent_weekly:.1f} per week. "
                    f"Higher frequency weeks correlate with better per-video performance."
                ),
                action_plan=[
                    f"Increase upload frequency to {best_freq} videos per week",
                    "Batch record content on 1-2 days to build a content buffer",
                    "Create a content calendar with topics planned 2 weeks ahead",
                    "Repurpose existing content (Shorts from long-form, updates to popular topics)",
                    "Track if increasing frequency maintains per-video quality over 4 weeks",
                ],
                priority="high",
                category="timing",
                metric_impact=f"Weeks with {best_freq} uploads get {freq_avg[best_freq]:,.0f} avg views/video",
            )
        )

    return insights


# ── Rule 3: Best Performing Topics ───────────────────────────────────────────

def _best_performing_topics(videos: list[dict]) -> list[Insight]:
    """Identify which video topics/tags get the most views."""
    if len(videos) < 5:
        return []

    # Collect all tags and their associated views
    tag_views = {}
    tag_counts = Counter()
    for v in videos:
        for tag in v.get("tags", []):
            tag_lower = tag.lower()
            tag_views.setdefault(tag_lower, []).append(v["views"])
            tag_counts[tag_lower] += 1

    # Only consider tags used in 2+ videos
    recurring_tags = {tag: views for tag, views in tag_views.items() if len(views) >= 2}
    if not recurring_tags:
        return []

    # Rank by average views
    tag_avg = {tag: statistics.mean(views) for tag, views in recurring_tags.items()}
    overall_avg = statistics.mean([v["views"] for v in videos])

    top_tags = sorted(tag_avg.items(), key=lambda x: x[1], reverse=True)[:5]
    outperformers = [(tag, avg) for tag, avg in top_tags if avg > overall_avg * 1.3]

    insights = []
    if outperformers:
        tag_list = ", ".join([f'"{tag}" ({avg:,.0f} avg views)' for tag, avg in outperformers[:3]])
        insights.append(
            Insight(
                title="High-Performing Topics Identified",
                description=(
                    f"Videos tagged with these topics significantly outperform your average ({overall_avg:,.0f} views): {tag_list}."
                ),
                action_plan=[
                    f'Create more content around your top topics: {", ".join([t for t, _ in outperformers[:3]])}',
                    "Build video series around these topics to create binge-watching",
                    "Use these successful tags consistently on related videos",
                    "Research what sub-topics within these areas your audience wants",
                    "Create pillar content (comprehensive guides) for your top topics",
                ],
                priority="high",
                category="content",
                metric_impact=f"Top topics average {outperformers[0][1]:,.0f} views vs {overall_avg:,.0f} channel average",
            )
        )

    return insights


# ── Rule 4: Engagement Anomalies ─────────────────────────────────────────────

def _engagement_anomalies(videos: list[dict]) -> list[Insight]:
    """Flag videos with unusually high or low engagement."""
    if len(videos) < 5:
        return []

    engagement_rates = [v["engagement_rate"] for v in videos if v["views"] > 0]
    if not engagement_rates:
        return []

    avg_engage = statistics.mean(engagement_rates)
    std_engage = statistics.stdev(engagement_rates) if len(engagement_rates) > 1 else 0

    high_threshold = avg_engage + 1.5 * std_engage
    low_threshold = max(avg_engage - 1.5 * std_engage, 0)

    # High engagement outliers (min 100 views to be meaningful)
    high_engage = [v for v in videos if v["engagement_rate"] > high_threshold and v["views"] >= 100]
    high_engage.sort(key=lambda v: v["engagement_rate"], reverse=True)

    insights = []

    if high_engage:
        top3 = high_engage[:3]
        titles = ", ".join([f'"{v["title"]}"' for v in top3])
        insights.append(
            Insight(
                title=f"{len(high_engage)} Videos Have Exceptional Engagement",
                description=(
                    f"These videos have engagement rates well above your average ({avg_engage * 100:.2f}%): {titles}. "
                    f"Study what makes them special — topic, thumbnail, title, or format."
                ),
                action_plan=[
                    "Review these high-engagement videos for common patterns (format, length, topic)",
                    "Check if specific thumbnail styles or title formats drove more engagement",
                    "Create follow-up or sequel content for your most-engaging videos",
                    "Pin the top comment with a question to further boost engagement",
                    "Reply to comments on these videos to encourage more discussion",
                ],
                priority="medium",
                category="engagement",
                metric_impact=f"Top engaged videos have {top3[0]['engagement_rate'] * 100:.1f}% engagement vs {avg_engage * 100:.1f}% average",
            )
        )

    return insights


# ── Rule 5: Optimal Posting Time ─────────────────────────────────────────────

def _optimal_posting_time(videos: list[dict]) -> list[Insight]:
    """Analyze publish time vs performance to recommend best time/day."""
    if len(videos) < 10:
        return []

    # Group by day of week
    day_performance = {}
    for v in videos:
        day = v["published_date"].strftime("%A")
        day_performance.setdefault(day, []).append(v["views"])

    # Only consider days with 2+ uploads
    day_avg = {day: statistics.mean(views) for day, views in day_performance.items() if len(views) >= 2}
    if not day_avg:
        return []

    best_day = max(day_avg, key=day_avg.get)
    worst_day = min(day_avg, key=day_avg.get)
    overall_avg = statistics.mean([v["views"] for v in videos])

    # Group by hour
    hour_performance = {}
    for v in videos:
        hour = v["published_date"].hour
        hour_performance.setdefault(hour, []).append(v["views"])

    hour_avg = {h: statistics.mean(views) for h, views in hour_performance.items() if len(views) >= 2}
    best_hour = max(hour_avg, key=hour_avg.get) if hour_avg else None

    insights = []

    if day_avg[best_day] > overall_avg * 1.2:
        hour_str = f" around {best_hour}:00 UTC" if best_hour is not None else ""
        insights.append(
            Insight(
                title=f"Best Day to Post: {best_day}",
                description=(
                    f"Videos published on {best_day} average {day_avg[best_day]:,.0f} views, "
                    f"which is {((day_avg[best_day] / overall_avg) - 1) * 100:.0f}% above your average. "
                    f"Worst day: {worst_day} ({day_avg[worst_day]:,.0f} avg views)."
                ),
                action_plan=[
                    f"Schedule your most important uploads for {best_day}{hour_str}",
                    f"Avoid uploading key content on {worst_day} when possible",
                    "Use YouTube Studio's scheduling feature to publish at optimal times",
                    "Test this pattern for 4 weeks and measure if it holds",
                    "Consider your audience's timezone — adjust hour based on audience location",
                ],
                priority="medium",
                category="timing",
                metric_impact=f"{best_day} uploads average {day_avg[best_day]:,.0f} views (+{((day_avg[best_day] / overall_avg) - 1) * 100:.0f}%)",
            )
        )

    return insights


# ── Rule 6: Growth Velocity ──────────────────────────────────────────────────

def _growth_velocity(videos: list[dict], channel_stats: dict) -> list[Insight]:
    """Detect acceleration or deceleration in channel growth."""
    if len(videos) < 10:
        return []

    # Compare recent videos (last 10) to older videos
    sorted_videos = sorted(videos, key=lambda v: v["published_date"], reverse=True)
    recent = sorted_videos[:10]
    older = sorted_videos[10:20] if len(sorted_videos) > 20 else sorted_videos[10:]

    if not older:
        return []

    avg_recent = statistics.mean([v["views"] for v in recent])
    avg_older = statistics.mean([v["views"] for v in older])

    change_pct = ((avg_recent - avg_older) / avg_older) * 100 if avg_older > 0 else 0

    insights = []

    if change_pct > 30:
        insights.append(
            Insight(
                title=f"Channel is Growing! +{change_pct:.0f}% View Velocity",
                description=(
                    f"Your last 10 videos average {avg_recent:,.0f} views, "
                    f"up from {avg_older:,.0f} for the previous 10 (+{change_pct:.0f}%). "
                    "Your channel is picking up momentum!"
                ),
                action_plan=[
                    "Maintain your current upload schedule and quality — momentum is building",
                    "Double down on the content formats/topics driving this growth",
                    "Engage with new viewers by responding to comments within the first 24 hours",
                    "Create community posts to keep your growing audience engaged between uploads",
                    "Consider collaborations to accelerate this growth phase",
                ],
                priority="high",
                category="growth",
                metric_impact=f"+{change_pct:.0f}% view velocity trend",
            )
        )
    elif change_pct < -30:
        insights.append(
            Insight(
                title=f"View Velocity Declining ({change_pct:.0f}%)",
                description=(
                    f"Your last 10 videos average {avg_recent:,.0f} views, "
                    f"down from {avg_older:,.0f} for the previous 10 ({change_pct:.0f}%). "
                    "Time to experiment and re-engage your audience."
                ),
                action_plan=[
                    "Review what changed: topic, thumbnail style, title format, upload time?",
                    "Ask your audience directly (community post or poll) what they want to see",
                    "Experiment with a new content format or series to re-engage viewers",
                    "Revisit your highest-performing videos and create updated/sequel versions",
                    "Optimize older declining videos: update titles, thumbnails, end screens",
                ],
                priority="high",
                category="growth",
                metric_impact=f"Views trending down {change_pct:.0f}% — action needed",
            )
        )

    return insights


# ── Rule 7: Title Patterns ───────────────────────────────────────────────────

def _title_patterns(videos: list[dict]) -> list[Insight]:
    """Analyze title characteristics of top performers."""
    if len(videos) < 10:
        return []

    # Split into top and bottom performers
    sorted_by_views = sorted(videos, key=lambda v: v["views"], reverse=True)
    top_quarter = sorted_by_views[: max(len(sorted_by_views) // 4, 3)]
    bottom_quarter = sorted_by_views[-max(len(sorted_by_views) // 4, 3) :]

    avg_len_top = statistics.mean([len(v["title"]) for v in top_quarter])
    avg_len_bottom = statistics.mean([len(v["title"]) for v in bottom_quarter])

    # Check for patterns: questions, numbers, emotional words
    patterns = {
        "question": lambda t: "?" in t,
        "number": lambda t: any(c.isdigit() for c in t),
        "emoji": lambda t: any(ord(c) > 127 for c in t),
    }

    insights = []
    findings = []

    for pattern_name, check_fn in patterns.items():
        top_pct = sum(1 for v in top_quarter if check_fn(v["title"])) / len(top_quarter) * 100
        bottom_pct = sum(1 for v in bottom_quarter if check_fn(v["title"])) / len(bottom_quarter) * 100
        if top_pct > bottom_pct + 20:
            findings.append(f"{pattern_name}s ({top_pct:.0f}% of top videos vs {bottom_pct:.0f}% of bottom)")

    if abs(avg_len_top - avg_len_bottom) > 10:
        if avg_len_top < avg_len_bottom:
            findings.append(f"shorter titles (avg {avg_len_top:.0f} chars vs {avg_len_bottom:.0f})")
        else:
            findings.append(f"longer titles (avg {avg_len_top:.0f} chars vs {avg_len_bottom:.0f})")

    if findings:
        insights.append(
            Insight(
                title="Title Patterns That Drive Views",
                description=(
                    f"Your top-performing videos tend to use: {', '.join(findings)}. "
                    f"Top titles average {avg_len_top:.0f} characters."
                ),
                action_plan=[
                    f"Keep titles around {avg_len_top:.0f} characters",
                    "A/B test titles: try the winning patterns on your next 5 uploads",
                    "Use power words that create curiosity or urgency",
                    "Front-load the most important keyword in the first 50 characters",
                    "Study titles from top creators in your niche for inspiration",
                ],
                priority="medium",
                category="content",
                metric_impact="Optimized titles can improve CTR by 10-30%",
            )
        )

    return insights


# ── Rule 8: Consistency Analysis ─────────────────────────────────────────────

def _consistency_analysis(videos: list[dict]) -> list[Insight]:
    """Track upload regularity and flag gaps."""
    if len(videos) < 5:
        return []

    sorted_videos = sorted(videos, key=lambda v: v["published_date"])

    # Calculate gaps between uploads
    gaps = []
    for i in range(1, len(sorted_videos)):
        gap = (sorted_videos[i]["published_date"] - sorted_videos[i - 1]["published_date"]).days
        gaps.append(gap)

    if not gaps:
        return []

    avg_gap = statistics.mean(gaps)
    max_gap = max(gaps)
    recent_gap = gaps[-1] if gaps else 0

    # Check consistency (standard deviation of gaps)
    gap_std = statistics.stdev(gaps) if len(gaps) > 1 else 0
    consistency_score = max(0, 100 - (gap_std / avg_gap * 100)) if avg_gap > 0 else 0

    insights = []

    if consistency_score < 50:
        insights.append(
            Insight(
                title=f"Inconsistent Upload Schedule (Score: {consistency_score:.0f}/100)",
                description=(
                    f"Your uploads are irregular: average gap is {avg_gap:.1f} days but ranges "
                    f"from {min(gaps)} to {max_gap} days. YouTube's algorithm rewards consistency."
                ),
                action_plan=[
                    f"Set a fixed schedule: upload every {max(int(avg_gap), 1)} days",
                    "Use YouTube Studio's scheduler to queue videos ahead of time",
                    "Batch record 2-4 videos in one session to build a buffer",
                    "Create a content calendar and stick to it for at least 8 weeks",
                    "If you need a break, use community posts to stay visible",
                ],
                priority="high",
                category="timing",
                metric_impact="Consistent uploaders see 20-40% better algorithmic reach",
            )
        )
    elif recent_gap > avg_gap * 2:
        insights.append(
            Insight(
                title=f"Upload Gap Alert: {recent_gap} Days Since Last Video",
                description=(
                    f"Your last video was {recent_gap} days ago, more than double your average gap "
                    f"of {avg_gap:.1f} days. Extended breaks can reduce algorithmic momentum."
                ),
                action_plan=[
                    "Upload a video as soon as possible to re-engage the algorithm",
                    "Post a community update explaining the gap to retain subscribers",
                    "Prepare 2-3 videos in advance to prevent future gaps",
                    "Consider a shorter/simpler video format to fill gaps quickly",
                ],
                priority="high",
                category="timing",
                metric_impact="Returning from a gap typically sees 30-50% lower initial views",
            )
        )

    return insights
