"""Interface Streamlit de démonstration du modèle.

Lancement ::

    uv run streamlit run src/taxi_fare/app.py
"""

import datetime as dt
import math

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from taxi_fare.config import PROJECT_DIR
from taxi_fare.data import DataValidationError
from taxi_fare.predict import load_model, predict

REFERENCES = PROJECT_DIR.parent / "references"
ZONES_CSV = REFERENCES / "taxi_zone_lookup.csv"
CENTROIDS_CSV = REFERENCES / "taxi_zone_centroids.csv"
# Distance routière / distance à vol d'oiseau : médiane mesurée sur les
# 2,9 M courses de janvier 2025 (zones de départ et d'arrivée différentes).
DETOUR_FACTOR = 1.25
NAVY = "#1f3a63"
YELLOW = "#f5b700"
RATE_CODES = {
    1: "Tarif standard",
    2: "JFK (forfait)",
    3: "Newark",
    4: "Nassau / Westchester",
    5: "Prix négocié",
    6: "Course partagée",
}
PAYMENT_TYPES = {1: "Carte bancaire", 2: "Espèces", 0: "Flex Fare"}
VENDORS = {2: "Curb Mobility", 1: "Creative Mobile Technologies"}

TAXI_ICON = (
    '<svg viewBox="0 0 24 24" width="34" height="34" fill="#f5b700" '
    'style="vertical-align:-5px;margin-right:12px">'
    '<path d="M18.92 6.01C18.72 5.42 18.16 5 17.5 5H15V3H9v2H6.5c-.66 0'
    '-1.21.42-1.42 1.01L3 12v8c0 .55.45 1 1 1h1c.55 0 1-.45 1-1v-1h12v1'
    'c0 .55.45 1 1 1h1c.55 0 1-.45 1-1v-8l-2.08-5.99zM6.5 16c-.83 0-1.5'
    '-.67-1.5-1.5S5.67 13 6.5 13s1.5.67 1.5 1.5S7.33 16 6.5 16zm11 0c'
    '-.83 0-1.5-.67-1.5-1.5s.67-1.5 1.5-1.5 1.5.67 1.5 1.5-.67 1.5-1.5'
    ' 1.5zM5 11l1.5-4.5h11L19 11H5z"/></svg>'
)  # icône Material « local_taxi »

CSS = """
<style>
.block-container {padding-top: 3.2rem; padding-bottom: 3rem;}
.hero {
  background: linear-gradient(120deg, #111c33 0%, #1f3a63 100%);
  border-bottom: 6px solid #f5b700; border-radius: 18px;
  padding: 24px 32px 20px; margin-bottom: 1.2rem; color: #fff;
}
.hero h1 {color: #fff; margin: 0; padding: 0; font-size: 2rem;}
.hero p {color: #c9d3e6; margin: .35rem 0 0; font-size: .95rem;}
.badges {display: flex; gap: .5rem; flex-wrap: wrap; margin-top: .8rem;}
.badges span {
  background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.22);
  border-radius: 999px; padding: 3px 12px; font-size: .8rem; color: #fff;
}
.badges b {color: #f5b700;}
.price-card {
  background: #fff; border: 1px solid #e6e9f0; border-radius: 18px;
  border-top: 6px solid #f5b700; padding: 18px 24px; text-align: center;
  box-shadow: 0 1px 3px rgba(16, 24, 40, .06);
}
.price-card .label {color: #667085; font-size: .9rem;}
.price-card .price {
  font-size: 3.4rem; font-weight: 800; color: #1b2433; line-height: 1.1;
}
.price-card .range {color: #667085; font-size: .85rem;}
.trip-line {font-size: .95rem; margin-top: .6rem; color: #1b2433;}
.note {color: #667085; font-size: .85rem;}
</style>
"""


@st.cache_resource
def get_model():
    """Charge le modèle une seule fois par session Streamlit.

    Returns
    -------
    dict
        Modèle et métriques sauvegardés par l'entraînement.
    """
    return load_model()


@st.cache_data
def get_zones():
    """Charge les zones de taxi et leurs coordonnées.

    Returns
    -------
    pandas.DataFrame
        Indexé par ``LocationID`` : ``Borough``, ``Zone``, ``label``,
        ``lat`` et ``lon``. Les zones inconnues (264, 265) sont exclues.
    """
    zones = pd.read_csv(ZONES_CSV)
    zones = zones[zones["LocationID"] <= 263]
    zones["label"] = zones["Borough"] + " - " + zones["Zone"]
    coords = pd.read_csv(CENTROIDS_CSV)
    zones = zones.merge(coords, on="LocationID", how="left")
    return zones.set_index("LocationID").sort_values("label")


def haversine_miles(lat1, lon1, lat2, lon2):
    """Distance à vol d'oiseau entre deux points, en miles.

    Parameters
    ----------
    lat1, lon1, lat2, lon2 : float
        Coordonnées en degrés.

    Returns
    -------
    float
        Distance en miles.
    """
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    )
    return 2 * 3958.8 * math.asin(math.sqrt(a))


def estimate_distance(zones, pu, do):
    """Distance routière estimée entre deux zones (pour pré-remplir).

    Parameters
    ----------
    zones : pandas.DataFrame
        Sortie de :func:`get_zones`.
    pu, do : int
        Zones de départ et d'arrivée.

    Returns
    -------
    float
        Distance en miles (1 mile minimum, arrondie au dixième).
    """
    a, b = zones.loc[pu], zones.loc[do]
    if pd.isna(a.lat) or pd.isna(b.lat):
        return 2.0
    crow = haversine_miles(a.lat, a.lon, b.lat, b.lon)
    return round(max(1.0, crow * DETOUR_FACTOR), 1)


def header(metrics):
    """Bandeau de titre avec les performances du modèle.

    Parameters
    ----------
    metrics : dict
        Métriques sauvegardées par l'entraînement.
    """
    m = metrics["model"]
    st.markdown(
        f'<div class="hero"><h1>{TAXI_ICON}Combien va coûter ma course ?</h1>'
        "<p>Estimation du prix total d'une course de taxi jaune à New York "
        "(tarif, taxes, péages et pourboire), par un modèle "
        "HistGradientBoosting entraîné sur les données nettoyées du Data "
        "Lake.</p>"
        '<div class="badges">'
        f"<span>Entraîné sur <b>{', '.join(metrics['train_months'])}</b>"
        "</span>"
        f"<span>Testé sur <b>{', '.join(metrics['test_months'])}</b></span>"
        f"<span>RMSE <b>{m['rmse']:.2f} $</b></span>"
        f"<span>MAE <b>{m['mae']:.2f} $</b></span>"
        f"<span>R² <b>{m['r2']:.3f}</b></span>"
        "</div></div>",
        unsafe_allow_html=True,
    )


def route_map(zones, pu, do):
    """Carte du trajet : départ, arrivée et ligne droite entre les deux.

    Parameters
    ----------
    zones : pandas.DataFrame
        Sortie de :func:`get_zones`.
    pu, do : int
        Zones de départ et d'arrivée.

    Returns
    -------
    plotly.graph_objects.Figure
        Carte MapLibre (fond Carto, sans clé d'API).
    """
    a, b = zones.loc[pu], zones.loc[do]
    fig = go.Figure()
    fig.add_trace(
        go.Scattermap(
            lat=[a.lat, b.lat],
            lon=[a.lon, b.lon],
            mode="lines",
            line=dict(width=4, color=NAVY),
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scattermap(
            lat=[a.lat, b.lat],
            lon=[a.lon, b.lon],
            mode="markers+text",
            marker=dict(size=18, color=[YELLOW, NAVY]),
            text=["Départ", "Arrivée"],
            textposition="top center",
            textfont=dict(size=13, color="#1b2433"),
            hovertext=[a.label, b.label],
            hoverinfo="text",
        )
    )
    span = max(abs(a.lat - b.lat), abs(a.lon - b.lon))
    zoom = next(
        (z for z, s in ((12, 0.02), (11, 0.06), (10, 0.15)) if span < s), 9
    )
    fig.update_layout(
        map=dict(
            style="carto-positron",
            center=dict(lat=(a.lat + b.lat) / 2, lon=(a.lon + b.lon) / 2),
            zoom=zoom,
        ),
        height=330,
        margin=dict(l=0, r=0, t=0, b=0),
        showlegend=False,
    )
    return fig


def hourly_curve(bundle, trip, hour):
    """Prix estimé de la même course pour chaque heure de départ.

    Parameters
    ----------
    bundle : dict
        Modèle chargé.
    trip : pandas.DataFrame
        Course saisie (une ligne).
    hour : int
        Heure choisie, mise en évidence.

    Returns
    -------
    plotly.graph_objects.Figure
        Courbe du prix selon l'heure.
    """
    day = trip["pickup_datetime"].iloc[0].normalize()
    trips = pd.concat([trip] * 24, ignore_index=True)
    trips["pickup_datetime"] = [day + pd.Timedelta(hours=h) for h in range(24)]
    curve = pd.DataFrame({"hour": range(24), "price": predict(bundle, trips)})
    fig = px.line(curve, x="hour", y="price", markers=True)
    fig.update_traces(
        line=dict(color=NAVY, width=2.5),
        marker=dict(size=6, color=NAVY),
        hovertemplate="Départ à %{x}h<br><b>%{y:.2f} $</b><extra></extra>",
    )
    fig.add_trace(
        go.Scatter(
            x=[hour],
            y=[curve.price[hour]],
            mode="markers",
            marker=dict(size=16, color=YELLOW, line=dict(color=NAVY, width=2)),
            hovertemplate="Votre heure<br><b>%{y:.2f} $</b><extra></extra>",
        )
    )
    fig.update_layout(
        height=280,
        margin=dict(l=8, r=8, t=8, b=8),
        showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(dtick=2, ticksuffix="h", showgrid=False, title=None)
    pad = max(2.0, (curve.price.max() - curve.price.min()) * 0.3)
    fig.update_yaxes(
        gridcolor="#e6e9f0",
        tickprefix="$",
        title=None,
        range=[curve.price.min() - pad, curve.price.max() + pad],
    )
    return fig, curve


def form(zones):
    """Formulaire de saisie de la course.

    Parameters
    ----------
    zones : pandas.DataFrame
        Sortie de :func:`get_zones`.

    Returns
    -------
    pandas.DataFrame
        La course saisie, au format attendu par ``predict``.
    """
    ids = list(zones.index)
    labels = zones["label"].to_dict()
    st.markdown("#### :material/route: Trajet")
    c1, c2 = st.columns(2)
    pu = c1.selectbox(
        "Départ", ids, index=ids.index(132), format_func=labels.get
    )
    do = c2.selectbox(
        "Arrivée", ids, index=ids.index(236), format_func=labels.get
    )
    guess = estimate_distance(zones, pu, do)
    distance = st.number_input(
        "Distance (miles)",
        0.1,
        200.0,
        guess,
        0.1,
        key=f"dist_{pu}_{do}",  # se recalcule quand le trajet change
        help="Pré-remplie : distance à vol d'oiseau × "
        f"{DETOUR_FACTOR} (rapport médian observé sur les courses "
        "réelles). Modifiable.",
    )

    st.markdown("#### :material/schedule: Quand ?")
    c1, c2, c3 = st.columns(3)
    day = c1.date_input("Date", dt.date(2025, 3, 14))
    time = c2.time_input("Heure", dt.time(18, 30))
    passengers = c3.number_input("Passagers", 0, 9, 1)

    st.markdown("#### :material/payments: Tarif et paiement")
    c1, c2, c3 = st.columns(3)
    airport = 2 if 132 in (pu, do) else 3 if 1 in (pu, do) else 1
    rate = c1.selectbox(
        "Tarif",
        list(RATE_CODES),
        index=list(RATE_CODES).index(airport),
        format_func=RATE_CODES.get,
        key=f"rate_{pu}_{do}",
    )
    payment = c2.selectbox(
        "Paiement", list(PAYMENT_TYPES), format_func=PAYMENT_TYPES.get
    )
    vendor = c3.selectbox(
        "Compagnie", list(VENDORS), format_func=VENDORS.get
    )

    pickup = pd.Timestamp(dt.datetime.combine(day, time))
    return pd.DataFrame(
        [
            {
                "vendor_id": vendor,
                "pickup_datetime": pickup,
                "passenger_count": passengers,
                "trip_distance": distance,
                "rate_code_id": rate,
                "pu_location_id": pu,
                "do_location_id": do,
                "payment_type": payment,
            }
        ]
    )


def main():
    """Affiche le formulaire, la prédiction et les visualisations."""
    st.set_page_config(
        page_title="Prix taxi NYC",
        page_icon=":material/local_taxi:",
        layout="wide",
    )
    st.markdown(CSS, unsafe_allow_html=True)

    try:
        bundle = get_model()
    except FileNotFoundError:
        st.error("Modèle introuvable : lancer d'abord `uv run taxi-train`.")
        st.stop()
    zones = get_zones()
    metrics = bundle["metrics"]
    header(metrics)

    left, right = st.columns([1, 1.15], gap="large")
    with left, st.container(border=True):
        trip = form(zones)

    with right:
        try:
            price = predict(bundle, trip)[0]
        except DataValidationError as exc:
            st.error(f"Données invalides : {exc}")
            st.stop()
        mae = metrics["model"]["mae"]
        r = trip.iloc[0]
        st.markdown(
            '<div class="price-card">'
            '<div class="label">Prix total estimé</div>'
            f'<div class="price">{price:.2f} $</div>'
            f'<div class="range">erreur moyenne du modèle : ± {mae:.2f} $'
            "</div>"
            f'<div class="trip-line">{zones.loc[r.pu_location_id].Zone} → '
            f"{zones.loc[r.do_location_id].Zone} · "
            f"{r.trip_distance:.1f} mi · "
            f"{r.pickup_datetime:%d/%m/%Y %H:%M}</div></div>",
            unsafe_allow_html=True,
        )
        st.write("")
        with st.container(border=True):
            st.markdown("#### :material/map: Le trajet")
            st.plotly_chart(
                route_map(zones, r.pu_location_id, r.do_location_id),
                width="stretch",
            )

    with st.container(border=True):
        st.markdown(
            "#### :material/update: Et si je partais à une autre heure ?"
        )
        fig, curve = hourly_curve(bundle, trip, r.pickup_datetime.hour)
        st.plotly_chart(fig, width="stretch")
        best = curve.loc[curve.price.idxmin()]
        st.markdown(
            f'<p class="note">Même course, même jour : le prix estimé varie '
            f"de <b>{curve.price.min():.2f} $</b> (départ à "
            f"{int(best.hour)} h) à <b>{curve.price.max():.2f} $</b>. "
            "Le modèle a appris l'effet de l'heure à partir des courses "
            "réelles : trafic aux heures de pointe, suppléments de soirée "
            "et de pointe.</p>",
            unsafe_allow_html=True,
        )


main()
