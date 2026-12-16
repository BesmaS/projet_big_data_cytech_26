"""Tableau de bord des courses de taxis jaunes NYC (exercice 4).

Lancement ::

    uv run streamlit run src/dashboard/app.py
"""

import plotly.express as px
import streamlit as st

import queries

SERIES = "#257de0"  # couleur unique des séries (une seule série par graphique)
SEQUENTIAL = [  # rampe bleue claire -> foncée pour les intensités
    "#cce3fd",
    "#9dc8f7",
    "#6aabf1",
    "#338ced",
    "#2370cd",
    "#1757ac",
    "#0e3d7e",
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


def style(fig, height=340):
    """Applique la mise en forme commune (grille discrète, marges serrées).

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
        bargap=0.45,
    )
    fig.update_xaxes(showgrid=False, title=None)
    fig.update_yaxes(gridwidth=0.5, title=None)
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
    """Formate un entier à la française (espaces fines).

    Parameters
    ----------
    x : float
        Valeur.

    Returns
    -------
    str
        Valeur formatée, ex. ``3 328 607``.
    """
    return f"{x:,.0f}".replace(",", " ")


def bar_h(df, x, y, hover, height=340):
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

    Returns
    -------
    plotly.graph_objects.Figure
        Graphique en barres.
    """
    fig = px.bar(df.iloc[::-1], x=x, y=y, orientation="h")
    fig.update_traces(
        marker_color=SERIES, marker_cornerradius=4, hovertemplate=hover
    )
    return style(fig, height)


def main():
    """Construit la page du tableau de bord."""
    st.set_page_config(
        page_title="Taxis jaunes NYC", page_icon="🚕", layout="wide"
    )
    st.title("🚕 Taxis jaunes de New York")
    st.caption(
        "Source : Data Warehouse PostgreSQL `nyc_dwh` (modèle en flocon), "
        "alimenté par le job Spark de l'exercice 2. Courses validées."
    )

    try:
        months = queries.months(engine())
        borough_list = queries.boroughs(engine())
    except Exception as exc:  # base arrêtée, mauvaise URL...
        st.error(f"Connexion au Data Warehouse impossible : {exc}")
        st.stop()
    if months.empty:
        st.warning("La table fact_trip est vide : lancer l'exercice 2.")
        st.stop()

    # ---------------------------------------------------------------- filtres
    labels = {"Toute la période": (months.d_from.min(), months.d_to.max())}
    for r in months.itertuples():
        labels[f"{MONTHS_FR[r.month - 1].capitalize()} {r.year}"] = (
            r.d_from,
            r.d_to,
        )
    f1, f2, _ = st.columns([1, 1, 2])
    period = f1.selectbox("Période", list(labels))
    borough = f2.selectbox("Arrondissement de départ", ["Tous"] + borough_list)
    d_from, d_to = (int(v) for v in labels[period])
    borough = None if borough == "Tous" else borough
    args = (d_from, d_to, borough)

    # ------------------------------------------------------------- indicateurs
    k = load("kpis", *args).iloc[0]
    if not k.trips:
        st.info("Aucune course pour ces filtres.")
        st.stop()
    c = st.columns(5)
    c[0].metric("Courses", fmt_int(k.trips))
    c[1].metric("Chiffre d'affaires", f"{k.revenue / 1e6:,.1f} M$")
    c[2].metric("Prix moyen", f"{k.avg_amount:.2f} $")
    c[3].metric("Distance moyenne", f"{k.avg_distance:.2f} mi")
    c[4].metric(
        "Pourboire (carte)",
        f"{k.tip_rate:.1%}",
        help="Pourboire / prix de la course, paiements par carte uniquement "
        "(les pourboires en espèces ne sont pas enregistrés).",
    )

    # ----------------------------------------------------- courses par jour
    st.subheader("Courses par jour")
    daily = load("daily", *args)
    fig = px.line(daily, x="day", y="trips")
    fig.update_traces(
        line=dict(color=SERIES, width=2),
        hovertemplate="%{x|%a %d %b %Y}<br><b>%{y:,} courses</b>"
        "<extra></extra>",
    )
    fig.update_layout(hovermode="x")
    fig.update_xaxes(showspikes=True, spikethickness=1, spikedash="dot")
    st.plotly_chart(style(fig, 300), width="stretch")
    table(
        daily.rename(
            columns={
                "day": "Jour",
                "trips": "Courses",
                "avg_amount": "Prix moyen ($)",
            }
        ).round(2)
    )

    # --------------------------------------------- rythme de la semaine
    left, right = st.columns(2)
    with left:
        st.subheader("Quand roulent les taxis ?")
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
        st.plotly_chart(style(fig), width="stretch")
        st.caption(
            "Nombre de courses par jour de la semaine et heure "
            "de prise en charge."
        )
        table(
            grid.set_axis(DAYS)
            .set_axis([f"{h}h" for h in range(24)], axis=1)
            .rename_axis("Jour")
            .reset_index()
        )

    with right:
        st.subheader("Top 10 des zones de départ")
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

    # ------------------------------------------------------ prix et paiement
    left, right = st.columns(2)
    with left:
        st.subheader("Prix moyen selon l'arrondissement de départ")
        bb = load("by_borough", *args)
        st.plotly_chart(
            bar_h(
                bb,
                "avg_amount",
                "borough",
                "%{y}<br><b>%{x:.2f} $</b> en moyenne<extra></extra>",
                height=300,
            ),
            width="stretch",
        )
        st.caption(
            "Les départs du Queens (aéroports JFK et LaGuardia) "
            "coûtent en moyenne trois fois plus cher que ceux de "
            "Manhattan."
            if borough is None
            else ""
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

    with right:
        st.subheader("Moyens de paiement")
        pay = load("payment", *args)
        pay["payment"] = pay.payment.map(PAYMENTS_FR).fillna(pay.payment)
        pay["share"] = pay.trips / pay.trips.sum()
        st.plotly_chart(
            bar_h(
                pay,
                "share",
                "payment",
                "%{y}<br><b>%{x:.1%}</b> des courses<extra></extra>",
                height=300,
            ).update_xaxes(tickformat=".0%"),
            width="stretch",
        )
        table(
            pay.rename(
                columns={
                    "payment": "Paiement",
                    "trips": "Courses",
                    "share": "Part",
                }
            ).round(4)
        )

    # ------------------------------------------------------- vitesse
    st.subheader("Vitesse moyenne selon le moment de la journée")
    per = load("by_period", *args)
    per["speed_kmh"] = per.avg_speed_mph * 1.609
    fig = px.bar(per, x="period", y="speed_kmh")
    fig.update_traces(
        marker_color=SERIES,
        marker_cornerradius=4,
        hovertemplate="%{x}<br><b>%{y:.1f} km/h</b><extra></extra>",
    )
    st.plotly_chart(style(fig, 280), width="stretch")
    st.caption(
        "Vitesse = distance / durée, en km/h. Plus le trafic est "
        "dense, plus la course est lente."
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


main()
