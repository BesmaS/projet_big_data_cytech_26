"""Tableau de bord des courses de taxis jaunes NYC (exercice 4).

Lancement ::

    uv run streamlit run src/dashboard/app.py
"""

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

import queries

ROOT = Path(__file__).resolve().parents[3]
CENTROIDS_CSV = ROOT / "references" / "taxi_zone_centroids.csv"

NAVY = "#1f3a63"  # couleur des séries
YELLOW = "#f5b700"  # accent « taxi jaune »
SEQUENTIAL = [  # rampe claire -> foncée pour les intensités
    "#e3ecf7",
    "#b9cfe9",
    "#8aaed8",
    "#5b8bc4",
    "#3a6aa8",
    "#264d84",
    "#15305a",
]
DAYS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]
MONTHS_FR = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]
PAYMENTS_FR = {
    "Credit card": "Carte bancaire",
    "Cash": "Espèces",
    "Flex Fare trip": "Flex Fare",
    "Dispute": "Litige",
    "No charge": "Gratuit",
    "Unknown": "Inconnu",
    "Voided trip": "Annulée",
}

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
  padding: 26px 32px 22px; margin-bottom: 1.2rem; color: #fff;
}
.hero h1 {color: #fff; margin: 0; padding: 0; font-size: 2.1rem;}
.hero p {color: #c9d3e6; margin: .35rem 0 .9rem; font-size: .95rem;}
.chips {display: flex; flex-wrap: wrap; gap: .4rem; align-items: center;}
.chips span.chip {
  background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.22);
  border-radius: 999px; padding: 3px 12px; font-size: .78rem; color: #fff;
}
.chips span.arrow {color: #f5b700; font-weight: 700;}
[data-testid="stMetric"] {
  background: #fff; border: 1px solid #e6e9f0; border-left: 5px solid #f5b700;
  border-radius: 14px; padding: 14px 18px;
  box-shadow: 0 1px 3px rgba(16, 24, 40, .06);
}
[data-testid="stMetricValue"] {font-weight: 700; color: #1b2433;}
.stTabs [data-baseweb="tab"] {font-weight: 600; font-size: 1rem;}
.section-note {color: #667085; font-size: .85rem; margin-top: -.4rem;}
section[data-testid="stSidebar"] {border-right: 1px solid #e6e9f0;}
.side-title {font-weight: 700; font-size: 1.15rem; margin-bottom: .2rem;}
.pipeline li {margin-bottom: .2rem; font-size: .85rem;}
</style>
"""


@st.cache_resource
def engine():
    """Connexion partagée au Data Warehouse.

    Returns
    -------
    sqlalchemy.engine.Engine
        Moteur SQLAlchemy.
    """
    return queries.get_engine()


@st.cache_data(ttl=600, show_spinner=False)
def load(name, d_from, d_to, borough):
    """Exécute une requête en la mettant en cache 10 minutes.

    Parameters
    ----------
    name : str
        Clé de ``queries.QUERIES``.
    d_from, d_to : int
        Période (clés AAAAMMJJ).
    borough : str or None
        Arrondissement de départ.

    Returns
    -------
    pandas.DataFrame
        Résultat de la requête.
    """
    return queries.run(engine(), name, d_from, d_to, borough)


@st.cache_data
def centroids():
    """Coordonnées (lat, lon) d'un point intérieur à chaque zone de taxi.

    Calculées une fois pour toutes à partir du shapefile officiel NYC TLC
    (``taxi_zones.zip``) et stockées dans ``references/``.

    Returns
    -------
    pandas.DataFrame
        Colonnes ``LocationID``, ``lat`` et ``lon``.
    """
    return pd.read_csv(CENTROIDS_CSV)


def style(fig, height=340):
    """Applique la mise en forme commune (fond transparent, grille discrète).

    Parameters
    ----------
    fig : plotly.graph_objects.Figure
        Graphique à styler.
    height : int, optional
        Hauteur en pixels.

    Returns
    -------
    plotly.graph_objects.Figure
        Le même graphique.
    """
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=8, b=8),
        hoverlabel=dict(font_size=13),
        bargap=0.4,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#1b2433"),
        legend=dict(orientation="h", y=1.08, x=0, title=None),
    )
    fig.update_xaxes(showgrid=False, title=None)
    fig.update_yaxes(gridcolor="#e6e9f0", gridwidth=0.5, title=None)
    return fig


def table(df, label="Voir les données"):
    """Affiche les données du graphique précédent (alternative accessible).

    Parameters
    ----------
    df : pandas.DataFrame
        Données affichées.
    label : str, optional
        Libellé du bloc dépliable.
    """
    with st.expander(label):
        st.dataframe(df, hide_index=True, width="stretch")


def fmt_int(x):
    """Formate un entier à la française (espaces).

    Parameters
    ----------
    x : float
        Valeur.

    Returns
    -------
    str
        Valeur formatée, ex. ``3 328 607``.
    """
    return f"{x:,.0f}".replace(",", " ")


def delta(cur, prev):
    """Variation relative entre deux valeurs, prête pour ``st.metric``.

    Parameters
    ----------
    cur, prev : float or None
        Valeur courante et valeur de référence.

    Returns
    -------
    str or None
        Ex. ``"+3.2 % vs mois préc."``, ou None sans référence.
    """
    if prev is None or not prev or pd.isna(prev):
        return None
    return f"{cur / prev - 1:+.1%} vs mois préc."


def bar_h(df, x, y, hover, height=340, color=NAVY):
    """Barres horizontales triées, une seule couleur.

    Parameters
    ----------
    df : pandas.DataFrame
        Données (déjà triées, la plus grande valeur en premier).
    x, y : str
        Colonnes de la valeur et de la catégorie.
    hover : str
        Gabarit de l'infobulle Plotly.
    height : int, optional
        Hauteur en pixels.
    color : str, optional
        Couleur des barres.

    Returns
    -------
    plotly.graph_objects.Figure
        Graphique en barres.
    """
    fig = px.bar(df.iloc[::-1], x=x, y=y, orientation="h")
    fig.update_traces(
        marker_color=color, marker_cornerradius=5, hovertemplate=hover
    )
    return style(fig, height)


def header():
    """Bandeau de titre avec le rappel de la chaîne de données."""
    steps = [
        "NYC TLC",
        "RustFS (Data Lake)",
        "Spark (validation)",
        "PostgreSQL · flocon",
        "Streamlit",
    ]
    chips = '<span class="arrow">→</span>'.join(
        f'<span class="chip">{s}</span>' for s in steps
    )
    st.markdown(
        f'<div class="hero"><h1>{TAXI_ICON}Taxis jaunes de New York</h1>'
        "<p>Tableau de bord connecté au Data Warehouse <b>nyc_dwh</b> "
        "(modèle en flocon) — courses validées par le job Spark de "
        "l'exercice 2.</p>"
        f'<div class="chips">{chips}</div></div>',
        unsafe_allow_html=True,
    )


def sidebar(months, borough_list):
    """Filtres et informations dans la barre latérale.

    Parameters
    ----------
    months : pandas.DataFrame
        Mois disponibles (sortie de ``queries.months``).
    borough_list : list of str
        Arrondissements proposés.

    Returns
    -------
    tuple
        ``(d_from, d_to, borough, prev)`` où ``prev`` contient les bornes
        du mois précédent (ou None).
    """
    labels = {"Toute la période": (months.d_from.min(), months.d_to.max())}
    prev_of = {"Toute la période": None}
    previous = None
    for r in months.itertuples():
        name = f"{MONTHS_FR[r.month - 1].capitalize()} {r.year}"
        labels[name] = (r.d_from, r.d_to)
        prev_of[name] = previous
        previous = (r.d_from, r.d_to)

    with st.sidebar:
        st.markdown(
            '<div class="side-title">NYC Taxi Analytics</div>',
            unsafe_allow_html=True,
        )
        st.caption("Exercice 4 · Data Engineering pour l'IA")
        st.divider()
        period = st.selectbox(
            ":material/calendar_month: Période", list(labels)
        )
        borough = st.selectbox(
            ":material/location_on: Arrondissement de départ",
            ["Tous"] + borough_list,
        )
        st.divider()
        st.markdown("**D'où viennent les données ?**")
        st.markdown(
            '<ol class="pipeline">'
            "<li>Parquet mensuels NYC TLC</li>"
            "<li>Stockés bruts dans RustFS <code>nyc_raw/</code></li>"
            "<li>Validés par Spark (contrat NYC TLC)</li>"
            "<li>Chargés dans <code>fact_trip</code> + 8 dimensions</li>"
            "</ol>",
            unsafe_allow_html=True,
        )
        st.caption("Requêtes SQL mises en cache 10 minutes.")

    d_from, d_to = (int(v) for v in labels[period])
    prev = prev_of[period]
    prev = tuple(int(v) for v in prev) if prev else None
    return d_from, d_to, (None if borough == "Tous" else borough), prev


def kpi_row(args, prev):
    """Ligne d'indicateurs clés, comparés au mois précédent si possible.

    Parameters
    ----------
    args : tuple
        ``(d_from, d_to, borough)``.
    prev : tuple or None
        Bornes du mois précédent.

    Returns
    -------
    bool
        False s'il n'y a aucune course pour ces filtres.
    """
    k = load("kpis", *args).iloc[0]
    if not k.trips:
        st.info("Aucune course pour ces filtres.")
        return False
    p = load("kpis", *prev, args[2]).iloc[0] if prev else None

    def d(col):
        return delta(k[col], p[col]) if p is not None else None

    c = st.columns(5)
    c[0].metric("Courses", fmt_int(k.trips), d("trips"))
    c[1].metric(
        "Chiffre d'affaires", f"{k.revenue / 1e6:,.1f} M$", d("revenue")
    )
    c[2].metric("Prix moyen", f"{k.avg_amount:.2f} $", d("avg_amount"))
    c[3].metric(
        "Distance moyenne", f"{k.avg_distance:.2f} mi", d("avg_distance")
    )
    c[4].metric(
        "Pourboire (carte)",
        f"{k.tip_rate:.1%}",
        d("tip_rate"),
        help="Pourboire / prix de la course, paiements par carte uniquement "
        "(les pourboires en espèces ne sont pas enregistrés).",
    )
    return True


def tab_activity(args):
    """Onglet Activité : évolution quotidienne et rythme de la semaine.

    Parameters
    ----------
    args : tuple
        ``(d_from, d_to, borough)``.
    """
    with st.container(border=True):
        st.markdown("#### Courses par jour")
        daily = load("daily", *args)
        daily["ma7"] = daily.trips.rolling(7, center=True).mean()
        fig = px.line(daily, x="day", y=["trips", "ma7"])
        names = {"trips": "Courses", "ma7": "Moyenne mobile 7 jours"}
        fig.for_each_trace(lambda t: t.update(name=names[t.name]))
        fig.update_traces(
            selector=dict(name="Courses"),
            line=dict(color=NAVY, width=1.5),
            hovertemplate="%{x|%a %d %b}<br><b>%{y:,} courses</b>"
            "<extra></extra>",
        )
        fig.update_traces(
            selector=dict(name="Moyenne mobile 7 jours"),
            line=dict(color=YELLOW, width=3.5),
            hovertemplate="Moy. 7 j : <b>%{y:,.0f}</b><extra></extra>",
        )
        fig.update_layout(hovermode="x unified")
        st.plotly_chart(style(fig, 320), width="stretch")
        st.markdown(
            '<p class="section-note">Le cycle hebdomadaire est très net : '
            "creux le dimanche et le lundi, pic en fin de semaine.</p>",
            unsafe_allow_html=True,
        )
        table(
            daily.rename(
                columns={
                    "day": "Jour",
                    "trips": "Courses",
                    "avg_amount": "Prix moyen ($)",
                }
            )
            .drop(columns="ma7")
            .round(2)
        )

    with st.container(border=True):
        st.markdown("#### Quand roulent les taxis ?")
        hd = load("hour_dow", *args)
        grid = hd.pivot(index="dow", columns="hour", values="trips")
        grid = grid.reindex(index=range(1, 8), columns=range(24)).fillna(0)
        fig = px.imshow(
            grid.values,
            x=[f"{h}h" for h in range(24)],
            y=DAYS,
            color_continuous_scale=SEQUENTIAL,
            aspect="auto",
        )
        fig.update_traces(
            hovertemplate="%{y} %{x}<br><b>%{z:,.0f} courses</b>"
            "<extra></extra>",
            xgap=2,
            ygap=2,
        )
        fig.update_coloraxes(colorbar=dict(title="Courses", thickness=10))
        st.plotly_chart(style(fig, 330), width="stretch")
        st.markdown(
            '<p class="section-note">Pic de 17 h à 19 h en semaine ; '
            "le week-end, l'activité se prolonge tard dans la nuit.</p>",
            unsafe_allow_html=True,
        )
        table(
            grid.set_axis(DAYS)
            .set_axis([f"{h}h" for h in range(24)], axis=1)
            .rename_axis("Jour")
            .reset_index()
        )


def tab_geo(args, borough):
    """Onglet Géographie : carte, zones, trajets et arrondissements.

    Parameters
    ----------
    args : tuple
        ``(d_from, d_to, borough)``.
    borough : str or None
        Arrondissement filtré.
    """
    with st.container(border=True):
        st.markdown("#### Carte des départs")
        zm = load("zones_map", *args).merge(
            centroids(), left_on="location_id", right_on="LocationID"
        )
        fig = px.scatter_map(
            zm,
            lat="lat",
            lon="lon",
            size="trips",
            color="avg_amount",
            hover_name="zone",
            custom_data=["borough", "trips", "avg_amount"],
            color_continuous_scale=SEQUENTIAL[1:],
            range_color=(15, 75),
            opacity=0.8,
            size_max=26,
            zoom=10.2 if borough else 10,
            center=dict(
                lat=zm.lat.mean() if borough else 40.735,
                lon=zm.lon.mean() if borough else -73.90,
            ),
            map_style="carto-positron",
        )
        fig.update_traces(
            hovertemplate="<b>%{hovertext}</b> (%{customdata[0]})<br>"
            "%{customdata[1]:,} courses<br>"
            "Prix moyen : %{customdata[2]:.2f} $<extra></extra>",
        )
        fig.update_coloraxes(
            colorbar=dict(title="Prix moyen ($)", thickness=10)
        )
        st.plotly_chart(style(fig, 520), width="stretch")
        st.markdown(
            '<p class="section-note">Taille du cercle = nombre de courses, '
            "couleur = prix moyen. Les aéroports (JFK, LaGuardia, Newark) "
            "ressortent nettement par leur prix.</p>",
            unsafe_allow_html=True,
        )

    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("#### Top 10 des zones de départ")
        top = load("top_zones", *args)
        top["label"] = top.zone + " (" + top.borough + ")"
        st.plotly_chart(
            bar_h(
                top,
                "trips",
                "label",
                "%{y}<br><b>%{x:,} courses</b><extra></extra>",
            ),
            width="stretch",
        )
        table(
            top[["zone", "borough", "trips", "avg_amount"]]
            .rename(
                columns={
                    "zone": "Zone",
                    "borough": "Arrondissement",
                    "trips": "Courses",
                    "avg_amount": "Prix moyen ($)",
                }
            )
            .round(2)
        )

    with right, st.container(border=True):
        st.markdown("#### Top 10 des trajets")
        routes = load("top_routes", *args)
        routes["label"] = routes.pickup + " → " + routes.dropoff
        st.plotly_chart(
            bar_h(
                routes,
                "trips",
                "label",
                "%{y}<br><b>%{x:,} courses</b><extra></extra>",
                color=YELLOW,
            ),
            width="stretch",
        )
        table(
            routes[["pickup", "dropoff", "trips", "avg_amount"]]
            .rename(
                columns={
                    "pickup": "Départ",
                    "dropoff": "Arrivée",
                    "trips": "Courses",
                    "avg_amount": "Prix moyen ($)",
                }
            )
            .round(2)
        )

    with st.container(border=True):
        st.markdown("#### Prix moyen selon l'arrondissement de départ")
        bb = load("by_borough", *args)
        st.plotly_chart(
            bar_h(
                bb,
                "avg_amount",
                "borough",
                "%{y}<br><b>%{x:.2f} $</b> en moyenne<extra></extra>",
                height=280,
            ),
            width="stretch",
        )
        if borough is None:
            st.markdown(
                '<p class="section-note">Chemin <code>fact_trip → '
                "dim_location → dim_borough</code> : la branche « flocon » "
                "du modèle. Les départs du Queens (JFK, LaGuardia) coûtent "
                "environ trois fois plus cher que ceux de Manhattan.</p>",
                unsafe_allow_html=True,
            )
        table(
            bb.rename(
                columns={
                    "borough": "Arrondissement",
                    "trips": "Courses",
                    "avg_amount": "Prix moyen ($)",
                    "avg_distance": "Distance moyenne (mi)",
                }
            ).round(2)
        )


def tab_money(args):
    """Onglet Paiements : moyens de paiement et prix selon l'heure.

    Parameters
    ----------
    args : tuple
        ``(d_from, d_to, borough)``.
    """
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.markdown("#### Moyens de paiement")
        pay = load("payment", *args)
        pay["payment"] = pay.payment.map(PAYMENTS_FR).fillna(pay.payment)
        pay["share"] = pay.trips / pay.trips.sum()
        fig = px.pie(pay, values="trips", names="payment", hole=0.62)
        fig.update_traces(
            marker=dict(
                colors=[NAVY, YELLOW, "#8aaed8", "#c9d3e6", "#e6e9f0"]
                + ["#f2f4f7"] * 3,
                line=dict(color="#fff", width=2),
            ),
            # étiquette seulement sur les parts lisibles (>= 5 %)
            text=[
                f"{s:.0%}" if s >= 0.05 else "" for s in pay.share
            ],
            textinfo="text",
            textfont=dict(size=13, color="#fff"),
            sort=False,
            hovertemplate="%{label}<br><b>%{value:,} courses</b> "
            "(%{percent})<extra></extra>",
        )
        fig.update_layout(
            annotations=[
                dict(
                    text=f"<b>{pay.share.iloc[0]:.0%}</b><br>"
                    f"{pay.payment.iloc[0].lower()}",
                    showarrow=False,
                    font_size=18,
                )
            ]
        )
        style(fig, 330).update_layout(
            legend=dict(orientation="v", x=1.02, y=0.5, yanchor="middle")
        )
        st.plotly_chart(fig, width="stretch")
        table(
            pay.rename(
                columns={
                    "payment": "Paiement",
                    "trips": "Courses",
                    "share": "Part",
                }
            ).round(4)
        )

    with right, st.container(border=True):
        st.markdown("#### Prix moyen selon l'heure de départ")
        bh = load("by_hour", *args)
        fig = px.bar(bh, x="hour", y="avg_amount")
        fig.update_traces(
            marker_color=NAVY,
            marker_cornerradius=4,
            hovertemplate="%{x}h<br><b>%{y:.2f} $</b> en moyenne"
            "<extra></extra>",
        )
        fig.update_xaxes(dtick=2, ticksuffix="h")
        st.plotly_chart(style(fig, 330), width="stretch")
        st.markdown(
            '<p class="section-note">Les courses de 5 h du matin sont les '
            "plus chères : peu de trafic urbain, beaucoup de trajets vers "
            "les aéroports.</p>",
            unsafe_allow_html=True,
        )
        table(
            bh[["hour", "trips", "avg_amount"]]
            .rename(
                columns={
                    "hour": "Heure",
                    "trips": "Courses",
                    "avg_amount": "Prix moyen ($)",
                }
            )
            .round(2)
        )


def tab_traffic(args):
    """Onglet Trafic : vitesse moyenne heure par heure et par période.

    Parameters
    ----------
    args : tuple
        ``(d_from, d_to, borough)``.
    """
    bh = load("by_hour", *args)
    bh["speed_kmh"] = bh.avg_speed_mph * 1.609
    per = load("by_period", *args)
    per["speed_kmh"] = per.avg_speed_mph * 1.609

    with st.container(border=True):
        st.markdown("#### Vitesse moyenne heure par heure")
        fig = px.area(bh, x="hour", y="speed_kmh")
        fig.update_traces(
            line=dict(color=NAVY, width=2.5),
            fillcolor="rgba(31, 58, 99, .12)",
            hovertemplate="%{x}h<br><b>%{y:.1f} km/h</b><extra></extra>",
        )
        fig.update_xaxes(dtick=1, ticksuffix="h")
        st.plotly_chart(style(fig, 320), width="stretch")
        slow = bh.loc[bh.speed_kmh.idxmin()]
        fast = bh.loc[bh.speed_kmh.idxmax()]
        st.markdown(
            f'<p class="section-note">De <b>{fast.speed_kmh:.0f} km/h</b> à '
            f"{int(fast.hour)} h à <b>{slow.speed_kmh:.0f} km/h</b> à "
            f"{int(slow.hour)} h : la congestion divise la vitesse par "
            f"{fast.speed_kmh / slow.speed_kmh:.1f}. "
            "Vitesse = distance / durée.</p>",
            unsafe_allow_html=True,
        )

    with st.container(border=True):
        st.markdown("#### Par moment de la journée (dimension dim_time)")
        cols = st.columns(len(per))
        for col, r in zip(cols, per.itertuples()):
            col.metric(
                r.period,
                f"{r.speed_kmh:.0f} km/h",
                help=f"{fmt_int(r.trips)} courses",
            )
        table(
            per[["period", "trips", "speed_kmh"]]
            .rename(
                columns={
                    "period": "Période",
                    "trips": "Courses",
                    "speed_kmh": "km/h",
                }
            )
            .round(1)
        )


def main():
    """Construit la page du tableau de bord."""
    st.set_page_config(
        page_title="Taxis jaunes NYC",
        page_icon=":material/local_taxi:",
        layout="wide",
    )
    st.markdown(CSS, unsafe_allow_html=True)
    header()

    try:
        months = queries.months(engine())
        borough_list = queries.boroughs(engine())
    except Exception as exc:  # base arrêtée, mauvaise URL...
        st.error(f"Connexion au Data Warehouse impossible : {exc}")
        st.stop()
    if months.empty:
        st.warning("La table fact_trip est vide : lancer l'exercice 2.")
        st.stop()

    d_from, d_to, borough, prev = sidebar(months, borough_list)
    args = (d_from, d_to, borough)

    if not kpi_row(args, prev):
        st.stop()

    t1, t2, t3, t4 = st.tabs(
        [
            ":material/show_chart: Activité",
            ":material/map: Géographie",
            ":material/payments: Prix & paiements",
            ":material/traffic: Trafic",
        ]
    )
    with t1:
        tab_activity(args)
    with t2:
        tab_geo(args, borough)
    with t3:
        tab_money(args)
    with t4:
        tab_traffic(args)


main()
