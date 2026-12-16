"""Interface Streamlit de démonstration du modèle.

Lancement ::

    uv run streamlit run src/taxi_fare/app.py
"""

import datetime as dt

import pandas as pd
import streamlit as st

from taxi_fare.config import PROJECT_DIR
from taxi_fare.data import DataValidationError
from taxi_fare.predict import load_model, predict

ZONES_CSV = PROJECT_DIR.parent / "references" / "taxi_zone_lookup.csv"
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
    """Charge la liste des zones de taxi pour les listes déroulantes.

    Returns
    -------
    dict
        ``{LocationID: "Arrondissement - Zone"}`` trié par libellé.
    """
    zones = pd.read_csv(ZONES_CSV)
    zones = zones[zones["LocationID"] <= 263]
    labels = zones["Borough"] + " - " + zones["Zone"]
    return dict(sorted(zip(zones["LocationID"], labels), key=lambda x: x[1]))


def main():
    """Affiche le formulaire et la prédiction."""
    st.set_page_config(page_title="Prix taxi NYC", page_icon="🚕")
    st.title("🚕 Estimation du prix d'une course de taxi jaune")

    bundle = get_model()
    zones = get_zones()
    metrics = bundle["metrics"]["model"]
    st.caption(
        f"Modèle HistGradientBoosting — test sur "
        f"{', '.join(bundle['metrics']['test_months'])} : "
        f"RMSE {metrics['rmse']:.2f} $ · MAE {metrics['mae']:.2f} $ · "
        f"R² {metrics['r2']:.3f}"
    )

    ids = list(zones)
    col1, col2 = st.columns(2)
    pu = col1.selectbox(
        "Départ", ids, index=ids.index(132), format_func=zones.get
    )
    do = col2.selectbox(
        "Arrivée", ids, index=ids.index(236), format_func=zones.get
    )
    day = col1.date_input("Date", dt.date(2025, 3, 14))
    time = col2.time_input("Heure", dt.time(18, 30))
    distance = col1.number_input("Distance (miles)", 0.1, 200.0, 17.5, 0.1)
    passengers = col2.number_input("Passagers", 0, 9, 1)
    rate = col1.selectbox(
        "Tarif", list(RATE_CODES), index=1, format_func=RATE_CODES.get
    )
    payment = col2.selectbox(
        "Paiement", list(PAYMENT_TYPES), format_func=PAYMENT_TYPES.get
    )
    vendor = col1.selectbox(
        "Compagnie", list(VENDORS), format_func=VENDORS.get
    )

    trip = pd.DataFrame(
        [
            {
                "vendor_id": vendor,
                "pickup_datetime": dt.datetime.combine(day, time),
                "passenger_count": passengers,
                "trip_distance": distance,
                "rate_code_id": rate,
                "pu_location_id": pu,
                "do_location_id": do,
                "payment_type": payment,
            }
        ]
    )

    if st.button("Estimer le prix", type="primary"):
        try:
            price = predict(bundle, trip)[0]
        except DataValidationError as exc:
            st.error(f"Données invalides : {exc}")
        else:
            st.metric(
                "Prix total estimé (taxes et pourboire inclus)",
                f"{price:.2f} $",
            )


main()
