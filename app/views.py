"""The five pages of the web dashboard, one function each."""
import altair as alt
import pandas as pd
import streamlit as st

import dashboard_data as data

BLUE, ORANGE, AQUA, VIOLET, GREY = "#257de0", "#f47230", "#00b894", "#6a4ce2", "#c2c2c2"
# One colour per strategy on every page, checked for colour-blind separation on white.
COLOURS = {
    "Fixed clock rule": "#f2a600",
    "Copy last week": AQUA,
    "28-day average": ORANGE,
    "Linear model": "#9a3fb5",
    "LightGBM": BLUE,
    data.CEILING: "#666666",
}
NOTE = ("Simulation, not a business case. Price is the market index, a stand-in for the auction price. "
        "Contains BMRS data © Elexon Limited copyright and database right 2026.")


@st.cache_data(ttl=3600)
def tables() -> dict[str, pd.DataFrame]:
    return data.load()


def money(value, places: int = 0) -> str:
    if value is None or pd.isna(value):
        return "–"
    return f"{'-' if value < 0 else ''}£{abs(value):,.{places}f}"


def cards(*items: tuple[str, str]) -> None:
    for column, (label, value) in zip(st.columns(len(items)), items):
        column.metric(label, value, border=True)


def table(frame: pd.DataFrame) -> None:
    st.dataframe(frame, hide_index=True, width="stretch")


def hover_rule(chart: alt.Chart, field: str, x: alt.X, tooltip: list) -> alt.Chart:
    """A vertical line under the pointer, with one tooltip that lists every value at that point."""
    nearest = alt.selection_point(fields=[field], nearest=True, on="pointerover", empty=False, clear="pointerout")
    return chart.mark_rule(color=GREY).encode(
        x=x, opacity=alt.condition(nearest, alt.value(1), alt.value(0)), tooltip=tooltip).add_params(nearest)


def monthly_lines(frame: pd.DataFrame, names: list[str], y_title: str, value_format: str) -> alt.LayerChart:
    """One line per strategy over months. Perfect hindsight is dashed: it is a ceiling, not a competitor."""
    x = alt.X("month:T", title=None, axis=alt.Axis(format="%b %Y"))
    lines = alt.Chart(frame).mark_line(strokeWidth=2).encode(
        x=x,
        y=alt.Y("value:Q", title=y_title),
        color=alt.Color("strategy:N", scale=alt.Scale(domain=names, range=[COLOURS[name] for name in names]),
                        legend=alt.Legend(orient="top", title=None)),
        strokeDash=alt.condition(alt.datum.strategy == data.CEILING, alt.value([5, 4]), alt.value([1, 0])),
    )
    tooltip = [alt.Tooltip("month:T", title="Month", format="%b %Y"),
               *(alt.Tooltip(f"{name}:Q", format=value_format) for name in names)]
    wide = alt.Chart(frame).transform_pivot("strategy", value="value", groupby=["month"])
    return (lines + hover_rule(wide, "month", x, tooltip)).properties(height=340)


def summary() -> None:
    all_tables = tables()
    order = list(all_tables["strategies"]["strategy"])
    results = data.strategy_table(all_tables["daily"], order)
    worth = all_tables["value"]
    gain = worth.set_index("comparison").loc["LightGBM minus 28-day average"]

    st.header("What can a 1 MW / 2 MWh battery earn, and what is a better forecast worth?")
    st.caption("Test period: January 2024 onwards. Every schedule is fixed at 09:15 the day before, "
               "then paid at the price that happened.")
    cards(("LightGBM, per MW per year", money(results.loc["LightGBM", "per_year"])),
          ("Gain over 28-day average", money(gain["gbp_per_mw_year"])),
          ("Share of the perfect-hindsight ceiling", f"{results.loc['LightGBM', 'share']:.1%}"),
          ("Days scored", f"{data.days_scored(all_tables['daily']):,}"))
    st.caption(f"95% range of the gain: {money(gain['low_95'])} to {money(gain['high_95'])} per MW per year.")

    st.subheader("£ per MW per year by strategy")
    st.caption("Perfect hindsight is impossible: it is the ceiling.")
    frame = results.reset_index(names="strategy")
    base = alt.Chart(frame).encode(
        y=alt.Y("strategy:N", sort=order, title=None, axis=alt.Axis(labelLimit=200)),
        x=alt.X("per_year:Q", title="£ per MW per year",
                scale=alt.Scale(domain=[0, frame["per_year"].max() * 1.12])),
    )
    bars = base.mark_bar(cornerRadiusEnd=4).encode(
        color=alt.condition(alt.datum.strategy == data.CEILING, alt.value(GREY), alt.value(BLUE)),
        tooltip=[alt.Tooltip("strategy:N", title="Strategy"),
                 alt.Tooltip("per_year:Q", title="£ per MW per year", format=",.0f")])
    labels = base.mark_text(align="left", dx=6).encode(text=alt.Text("per_year:Q", format=",.0f"))
    st.altair_chart((bars + labels).properties(height=300), width="stretch")

    st.subheader("Money earned so far")
    st.caption("To the end of each month. LightGBM cautious is left out here and shown in the table below.")
    names = [name for name in order if name in COLOURS]
    monthly = data.cumulative_by_month(all_tables["daily"])
    st.altair_chart(monthly_lines(monthly[monthly["strategy"].isin(names)], names, "£, 1 MW battery", ",.0f"),
                    width="stretch")

    st.subheader("Test period against 2023")
    st.caption("Settings were chosen on 2023, so only the test column is a fair result.")
    table(pd.DataFrame({
        "Strategy": order,
        "Test, £ per MW per year": [money(v) for v in results["per_year"]],
        "2023, £ per MW per year": [money(v) for v in results["per_year_2023"]],
        "Share of ceiling": [f"{v:.1%}" for v in results["share"]],
        "Days that lost money": [f"{v:.1%}" for v in results["lost_days"]],
    }))

    st.subheader("Is the difference reliable?")
    st.caption("If the 95% range includes zero, there is no reliable difference.")
    table(pd.DataFrame({
        "Comparison": worth["comparison"],
        "Difference, £ per MW per year": worth["gbp_per_mw_year"].map(money),
        "95% range, low": worth["low_95"].map(money),
        "95% range, high": worth["high_95"].map(money),
        "Reliable difference?": worth["reliable"],
    }))


def forecast() -> None:
    accuracy = tables()["accuracy"]
    errors = data.average_errors(accuracy)
    months = data.test_months(accuracy)

    st.header("How good are the price forecasts?")
    st.caption("Test period: January 2024 onwards. Error is the average gap between forecast and price, in £ per MWh.")
    cards(("LightGBM error per MWh (average of months)", money(errors["LightGBM"], 2)),
          ("28-day average error per MWh (average of months)", money(errors["28-day average"], 2)),
          ("Prices inside the 80% range (average of months)", f"{data.share_inside_range(accuracy):.1%}"))

    st.subheader("Average forecast error by month")
    st.caption("£ per MWh. Lower is better.")
    frame = months[months["strategy"].isin(data.MODELS)].rename(columns={"mae": "value"})
    st.altair_chart(monthly_lines(frame, data.MODELS, "£ per MWh", ",.2f"), width="stretch")

    st.subheader("Share of prices inside the LightGBM range")
    st.caption("Below the dashed line, the range was too narrow.")
    inside = months[months["strategy"] == "LightGBM"]
    x = alt.X("month:T", title=None, axis=alt.Axis(format="%b %Y"))
    line = alt.Chart(inside).mark_line(strokeWidth=2, color=BLUE, point=True).encode(
        x=x,
        y=alt.Y("inside_range:Q", title="Share of half hours", scale=alt.Scale(zero=False),
                axis=alt.Axis(format="%")),
        tooltip=[alt.Tooltip("month:T", title="Month", format="%b %Y"),
                 alt.Tooltip("inside_range:Q", title="Inside the range", format=".1%")])
    target = alt.Chart(pd.DataFrame({"target": [0.8]})).mark_rule(strokeDash=[5, 4], color="#666666").encode(
        y="target:Q")
    st.altair_chart((line + target).properties(height=280), width="stretch")

    with st.expander("Show the monthly numbers"):
        wide = frame.pivot_table(index="month", columns="strategy", values="value")[data.MODELS].round(2)
        wide["LightGBM, inside range"] = inside.set_index("month")["inside_range"].map("{:.1%}".format)
        wide.index = wide.index.strftime("%b %Y")
        st.dataframe(wide.rename_axis("Month"), width="stretch")


def day() -> None:
    all_tables = tables()
    half_hours = all_tables["half_hours"]
    first, last = half_hours["date"].min().date(), half_hours["date"].max().date()

    st.header("One battery day: the plan against what happened")
    st.caption("Pick a delivery date. The latest day is shown first. 2023 days belong to the development year.")
    picked = pd.Timestamp(st.date_input("Delivery date", value=last, min_value=first, max_value=last))
    frame = data.one_day(half_hours, picked)
    if frame.empty:
        st.info("There is no result for this date. Pick another one.")
        return
    values = data.day_values(all_tables["daily"], picked)
    cards(("Expected when decided", money(values["expected"], 2)),
          ("Actually earned", money(values["actual"], 2)),
          ("Perfect hindsight", money(values["ceiling"], 2)))

    times = list(frame["time"])
    ticks = [time for time in times if time.endswith(":00") and int(time[:2]) % 3 == 0]
    x = alt.X("time:N", sort=times, title="UK time", axis=alt.Axis(values=ticks, labelAngle=0))

    st.subheader("Price, forecast and 80% range")
    st.caption("£ per MWh. The shaded area is the range.")
    band = alt.Chart(frame).mark_area(opacity=0.35, color=GREY).encode(
        x=x, y=alt.Y("low:Q", title="£ per MWh"), y2="high:Q")
    prices = frame.rename(columns={"price": "Actual price", "f_lightgbm": "Forecast"}).melt(
        id_vars="time", value_vars=["Actual price", "Forecast"], var_name="series", value_name="value")
    lines = alt.Chart(prices).mark_line(strokeWidth=2).encode(
        x=x, y="value:Q",
        color=alt.Color("series:N", scale=alt.Scale(domain=["Actual price", "Forecast"], range=[BLUE, ORANGE]),
                        legend=alt.Legend(orient="top", title=None)))
    tooltip = [alt.Tooltip("time:N", title="UK time"),
               alt.Tooltip("price:Q", title="Actual price", format=",.2f"),
               alt.Tooltip("f_lightgbm:Q", title="Forecast", format=",.2f"),
               alt.Tooltip("low:Q", title="Range low", format=",.2f"),
               alt.Tooltip("high:Q", title="Range high", format=",.2f")]
    st.altair_chart((band + lines + hover_rule(alt.Chart(frame), "time", x, tooltip)).properties(height=320),
                    width="stretch")

    st.subheader("Battery schedule")
    st.caption("MW. Charging is below zero, discharging above.")
    schedule = pd.concat([
        frame[["time"]].assign(series="Charging (buy)", mw=-frame["charge_mw"]),
        frame[["time"]].assign(series="Discharging (sell)", mw=frame["discharge_mw"]),
    ])
    st.altair_chart(alt.Chart(schedule).mark_bar().encode(
        x=x,
        y=alt.Y("mw:Q", title="MW", scale=alt.Scale(domain=[-1, 1])),
        color=alt.Color("series:N",
                        scale=alt.Scale(domain=["Charging (buy)", "Discharging (sell)"], range=[AQUA, VIOLET]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=[alt.Tooltip("time:N", title="UK time"), alt.Tooltip("series:N", title="Action"),
                 alt.Tooltip("mw:Q", title="MW", format=".2f")],
    ).properties(height=240), width="stretch")


def assumptions() -> None:
    st.header("Does the answer depend on the battery?")
    st.caption("Yearly value on the test period for other efficiencies and wear costs. "
               "The main result uses 85% efficiency and £5 wear.")
    cycles = st.radio("Full cycles allowed per day", [1, 2], horizontal=True)
    if cycles == 2:
        st.caption("Two cycles a day was only run for the main setting (85%, £5), so the rest of the grid is empty.")
    value, lead = data.sensitivity_grid(tables()["sensitivity"], cycles)
    for title, grid in (("LightGBM, £ per MW per year", value),
                        ("LightGBM lead over the 28-day average, £ per MW per year", lead)):
        st.subheader(title)
        st.caption("Rows: round-trip efficiency. Columns: wear cost per MWh delivered.")
        shown = pd.DataFrame({f"£{wear:.0f} wear": grid[wear].map(money) for wear in grid.columns})
        shown.insert(0, "Efficiency", [f"{efficiency:.0%}" for efficiency in grid.index])
        table(shown)


def live() -> None:
    log = tables()["log"]
    figures = data.live_figures(log)

    st.header("Live forward test: decided before the auction, scored afterwards")
    st.caption("Only decisions marked pre_auction count in the figures. Missed days are left out, never filled in "
               "later. The 28-day comparison starts with days logged after 26 December 2026. A few days prove little.")
    cards(("Decisions made before the auction", f"{figures['decisions']:,}"),
          ("Of these, days scored so far", f"{figures['scored']:,}"),
          ("Earned on scored days", money(figures["earned"], 2)),
          ("Gain over 28-day average", money(figures["gain"], 2)))

    st.subheader("Every logged decision, £ per day")
    st.caption("Result columns stay empty until the day's prices are published. Times are UTC.")
    amounts = {"expected_gbp": "Expected", "realised_gbp": "Realised", "last_week_gbp": "Copy last week",
               "avg28_gbp": "28-day average", "fixed_rule_gbp": "Fixed clock rule", "perfect_gbp": "Perfect hindsight"}
    shown = pd.DataFrame({
        "Delivery date": log["delivery_date"],
        "Decided at": log["generated_at_utc"],
        "Status": log["status"],
        **{title: log[column].map(lambda v: money(v, 2)) for column, title in amounts.items()},
        "Scored at": log["scored_at_utc"].fillna("–"),
        "Model version": log["model_version"],
    })
    table(shown.sort_values("Delivery date", ascending=False))
