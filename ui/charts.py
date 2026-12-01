"""
Plotly chart construction module.

Reads: DataFrames prepared by queries and measures.
Returns: Configured Plotly Figure objects.
"""

from typing import Optional
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import config


def _apply_theme(fig: go.Figure) -> go.Figure:
    """Apply consistent styling and layout parameters to any Plotly figure."""
    fig.update_layout(
        template="plotly_white",
        margin=dict(l=40, r=24, t=60, b=40),
        font=dict(family="Inter, -apple-system, sans-serif", color=config.THEME_COLORS["text"], size=12),
        legend=dict(orientation="h", yanchor="bottom", y=1.06, xanchor="right", x=1, font=dict(size=11)),
        hoverlabel=dict(bgcolor="white", font_size=12, bordercolor="#E2E8F0"),
        plot_bgcolor="#FAFBFC",
        paper_bgcolor="#FFFFFF",
        colorway=[
            config.THEME_COLORS["primary"], config.THEME_COLORS["secondary"],
            config.THEME_COLORS["accent"], config.THEME_COLORS["warning"],
            config.THEME_COLORS["danger"], config.THEME_COLORS["success"],
            "#8B5CF6", "#EC4899",
        ],
    )
    fig.update_xaxes(gridcolor="#F1F5F9", linecolor="#E2E8F0")
    fig.update_yaxes(gridcolor="#F1F5F9", linecolor="#E2E8F0")
    return fig


def fig_daily_trend(df_daily: pd.DataFrame) -> go.Figure:
    """Create a dual-axis chart: daily captured/refunded amounts and anomaly findings count."""
    fig = make_subplots(specs=[[{"secondary_y": True}]])

    if not df_daily.empty:
        fig.add_trace(
            go.Scatter(
                x=df_daily["date"],
                y=df_daily["captured_rupees"],
                name="Captured (₹)",
                line=dict(color=config.THEME_COLORS["primary"], width=2.4),
                fill="tozeroy",
                fillcolor="rgba(30, 58, 138, 0.06)",
                mode="lines+markers",
                marker=dict(size=5),
                hovertemplate="Date: %{x}<br>Captured: ₹%{y:,.2f}<extra></extra>",
            ),
            secondary_y=False,
        )

        fig.add_trace(
            go.Scatter(
                x=df_daily["date"],
                y=df_daily["refunded_rupees"],
                name="Refunded (₹)",
                line=dict(color=config.THEME_COLORS["warning"], width=2.2),
                mode="lines+markers",
                marker=dict(size=5),
                hovertemplate="Date: %{x}<br>Refunded: ₹%{y:,.2f}<extra></extra>",
            ),
            secondary_y=False,
        )

        if "anomaly_count" in df_daily.columns:
            fig.add_trace(
                go.Bar(
                    x=df_daily["date"],
                    y=df_daily["anomaly_count"],
                    name="Anomalies",
                    marker_color=config.THEME_COLORS["danger"],
                    opacity=0.35,
                    hovertemplate="Date: %{x}<br>Anomalies: %{y}<extra></extra>",
                ),
                secondary_y=True,
            )

    fig.update_xaxes(title_text="Date")
    fig.update_yaxes(title_text="Amount (₹)", secondary_y=False)
    fig.update_yaxes(title_text="Anomaly Count", secondary_y=True, showgrid=False)
    fig.update_layout(title="Daily Transaction Value & Anomaly Count", hovermode="x unified")
    return _apply_theme(fig)


def fig_lifecycle_distribution(df_lifecycle: pd.DataFrame) -> go.Figure:
    """Create a side-by-side bar chart of expected vs reported lifecycle states."""
    if df_lifecycle.empty:
        fig = go.Figure()
        fig.update_layout(title="Lifecycle State Distribution")
        return _apply_theme(fig)

    fig = go.Figure(
        data=[
            go.Bar(
                name="Expected State",
                x=df_lifecycle["state"],
                y=df_lifecycle["expected_count"],
                marker_color=config.THEME_COLORS["primary"],
                hovertemplate="State: %{x}<br>Expected: %{y}<extra></extra>",
            ),
            go.Bar(
                name="Reported Status",
                x=df_lifecycle["state"],
                y=df_lifecycle["reported_count"],
                marker_color=config.THEME_COLORS["secondary"],
                hovertemplate="Status: %{x}<br>Reported: %{y}<extra></extra>",
            ),
        ]
    )
    fig.update_layout(
        barmode="group",
        title="Expected Lifecycle State vs Reported Status Distribution",
        xaxis_title="State / Status",
        yaxis_title="Payment Count",
    )
    return _apply_theme(fig)


def fig_findings_by_rule(df_rules: pd.DataFrame) -> go.Figure:
    """Create a horizontal bar chart of findings by rule sorted by frequency."""
    if df_rules.empty:
        fig = go.Figure()
        fig.update_layout(title="Findings by Rule")
        return _apply_theme(fig)

    sorted_df = df_rules.sort_values(by="count", ascending=True)
    fig = go.Figure(
        go.Bar(
            x=sorted_df["count"],
            y=sorted_df["rule_name"],
            orientation="h",
            marker_color=config.THEME_COLORS["accent"],
            text=sorted_df["count"],
            textposition="auto",
            hovertemplate="Rule: %{y}<br>Findings: %{x}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Anomaly Findings by Rule",
        xaxis_title="Count of Findings",
        yaxis_title="Rule Name",
    )
    return _apply_theme(fig)


def fig_merchant_exposure(df_merchants: pd.DataFrame) -> go.Figure:
    """Create a bar chart of top 10 merchants by money at risk."""
    if df_merchants.empty:
        fig = go.Figure()
        fig.update_layout(title="Top Merchants by Money at Risk")
        return _apply_theme(fig)

    top_df = df_merchants.head(10)
    fig = go.Figure(
        go.Bar(
            x=top_df["merchant_name"],
            y=top_df["exposure_rupees"],
            marker_color=config.THEME_COLORS["danger"],
            hovertemplate="Merchant: %{x}<br>At Risk: ₹%{y:,.2f}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Top 10 Merchants by Money at Risk (₹)",
        xaxis_title="Merchant",
        yaxis_title="Money at Risk (₹)",
        xaxis_tickangle=-45,
    )
    return _apply_theme(fig)


def fig_severity_donut(df_severity: pd.DataFrame) -> go.Figure:
    """Create a donut chart of review queue severity levels."""
    if df_severity.empty:
        fig = go.Figure()
        fig.update_layout(title="Queue Severity Breakdown")
        return _apply_theme(fig)

    if "count" not in df_severity.columns and "severity" in df_severity.columns:
        df_severity = df_severity["severity"].value_counts().reset_index()
        if "count" not in df_severity.columns:
            df_severity.columns = ["severity", "count"]

    color_map = [config.SEVERITY_COLORS.get(s, "#64748B") for s in df_severity["severity"]]
    fig = go.Figure(
        data=[
            go.Pie(
                labels=df_severity["severity"],
                values=df_severity["count"],
                hole=0.55,
                marker=dict(colors=color_map),
                hovertemplate="Severity: %{label}<br>Count: %{value} (%{percent})<extra></extra>",
            )
        ]
    )
    fig.update_layout(title="Queue Severity Distribution")
    return _apply_theme(fig)


def fig_time_heatmap(df_heatmap: pd.DataFrame) -> go.Figure:
    """Create a heatmap of hour-of-day vs day-of-week for anomaly events."""
    if df_heatmap.empty:
        fig = go.Figure()
        fig.update_layout(title="Anomaly Finding Heatmap (Day × Hour)")
        return _apply_theme(fig)

    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    hours = [f"{h:02d}:00" for h in range(24)]

    # Pivot into matrix
    pivot = df_heatmap.pivot(index="weekday", columns="hour", values="count").fillna(0)
    # Reindex to ensure all days and hours exist
    pivot = pivot.reindex(index=days, columns=list(range(24)), fill_value=0)

    fig = go.Figure(
        data=go.Heatmap(
            z=pivot.values,
            x=hours,
            y=days,
            colorscale="Viridis",
            hoverongaps=False,
            hovertemplate="Day: %{y}<br>Hour: %{x}<br>Findings: %{z}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Anomaly Temporal Heatmap (Weekday × Hour)",
        xaxis_title="Hour of Day (UTC)",
        yaxis_title="Day of Week",
    )
    return _apply_theme(fig)


def fig_case_timeline(df_events: pd.DataFrame, df_refunds: Optional[pd.DataFrame] = None) -> go.Figure:
    """Create a detailed interactive event and refund timeline for a single payment."""
    fig = go.Figure()
    if df_refunds is None:
        df_refunds = pd.DataFrame()

    if not df_events.empty:
        fig.add_trace(
            go.Scatter(
                x=pd.to_datetime(df_events["event_ts"]),
                y=[1] * len(df_events),
                mode="markers+text",
                name="Payment Events",
                text=df_events["event_type"]
                + " (₹"
                + (df_events["amount_minor"] / 100).apply(lambda x: f"{x:,.2f}")
                + ")",
                textposition="top center",
                marker=dict(
                    size=14,
                    color=[
                        config.THEME_COLORS["primary"]
                        if t in ("AUTH", "CAPTURE")
                        else config.THEME_COLORS["danger"]
                        for t in df_events["event_type"]
                    ],
                    symbol="diamond",
                ),
                customdata=df_events[
                    ["event_id", "attempt_no", "idempotency_key", "channel"]
                ].values,
                hovertemplate="<b>%{text}</b><br>Time: %{x}<br>Event ID: %{customdata[0]}<br>Attempt: %{customdata[1]}<br>Idempotency: %{customdata[2]}<br>Channel: %{customdata[3]}<extra></extra>",
            )
        )

    if not df_refunds.empty:
        fig.add_trace(
            go.Scatter(
                x=pd.to_datetime(df_refunds["refund_ts"]),
                y=[0.8] * len(df_refunds),
                mode="markers+text",
                name="Refund Events",
                text="REFUND ("
                + df_refunds["refund_status"]
                + " ₹"
                + (df_refunds["refund_amount_minor"] / 100).apply(lambda x: f"{x:,.2f}")
                + ")",
                textposition="bottom center",
                marker=dict(size=14, color=config.THEME_COLORS["warning"], symbol="square"),
                customdata=df_refunds[
                    ["refund_id", "reason_code", "initiated_by", "refund_status"]
                ].values,
                hovertemplate="<b>%{text}</b><br>Time: %{x}<br>Refund ID: %{customdata[0]}<br>Reason: %{customdata[1]}<br>Initiated By: %{customdata[2]}<br>Status: %{customdata[3]}<extra></extra>",
            )
        )

    fig.update_layout(
        title="Payment Lifecycle Event Timeline",
        xaxis_title="Timestamp (UTC)",
        yaxis=dict(
            showticklabels=False,
            range=[0.5, 1.5],
            showgrid=False,
            zeroline=False,
        ),
        height=320,
    )
    return _apply_theme(fig)


def fig_data_waterfall(df_waterfall: pd.DataFrame) -> go.Figure:
    """Create a waterfall/stacked bar chart of row preservation across ingestion stages."""
    if df_waterfall.empty:
        fig = go.Figure()
        fig.update_layout(title="Data Ingestion & Cleaning Funnel")
        return _apply_theme(fig)

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Kept Valid Rows",
            x=df_waterfall["file"],
            y=df_waterfall["kept_rows"],
            marker_color=config.THEME_COLORS["success"],
        )
    )
    fig.add_trace(
        go.Bar(
            name="L1 Exact Duplicates",
            x=df_waterfall["file"],
            y=df_waterfall["l1_exact_dupes"],
            marker_color=config.THEME_COLORS["muted"],
        )
    )
    fig.add_trace(
        go.Bar(
            name="L2 Idempotent Redeliveries",
            x=df_waterfall["file"],
            y=df_waterfall["l2_idempotent_dupes"],
            marker_color=config.THEME_COLORS["accent"],
        )
    )
    fig.add_trace(
        go.Bar(
            name="Rejected / Invalid",
            x=df_waterfall["file"],
            y=df_waterfall["rejected_rows"],
            marker_color=config.THEME_COLORS["danger"],
        )
    )
    fig.update_layout(
        barmode="stack",
        title="Row Conservation Funnel by File",
        xaxis_title="File",
        yaxis_title="Row Count",
    )
    return _apply_theme(fig)


def fig_merchant_refund_trend(
    df_merchant_daily: pd.DataFrame, portfolio_median_rate: float = 0.05
) -> go.Figure:
    """Create a line chart showing a merchant's daily refund rate vs portfolio median."""
    fig = go.Figure()

    if not df_merchant_daily.empty:
        df = df_merchant_daily.copy()
        if "date" not in df.columns:
            fig.update_layout(title="Daily Refund Rate Trend (No Date Data)")
            return _apply_theme(fig)

        if "refund_rate" not in df.columns:
            if "captured_rupees" in df.columns and "refunded_rupees" in df.columns:
                df["refund_rate"] = np.where(df["captured_rupees"] > 0, df["refunded_rupees"] / df["captured_rupees"], 0.0)
            else:
                df["refund_rate"] = 0.0

        fig.add_trace(
            go.Scatter(
                x=df["date"],
                y=df["refund_rate"] * 100,
                name="Merchant Refund Rate (%)",
                line=dict(color=config.THEME_COLORS["danger"], width=2),
                mode="lines+markers",
                hovertemplate="Date: %{x}<br>Merchant Rate: %{y:.2f}%<extra></extra>",
            )
        )

        fig.add_trace(
            go.Scatter(
                x=df["date"],
                y=[portfolio_median_rate * 100] * len(df),
                name="Portfolio Median (%)",
                line=dict(color=config.THEME_COLORS["muted"], width=2, dash="dash"),
                mode="lines",
                hovertemplate="Portfolio Median: %{y:.2f}%<extra></extra>",
            )
        )

    fig.update_layout(
        title="Daily Refund Rate vs Portfolio Median",
        xaxis_title="Date",
        yaxis_title="Refund Rate (%)",
    )
    return _apply_theme(fig)
