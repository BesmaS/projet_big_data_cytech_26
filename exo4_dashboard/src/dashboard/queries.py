"""Requêtes SQL sur le modèle en flocon du Data Warehouse (PostgreSQL)."""

import os

import pandas as pd
from sqlalchemy import create_engine, text

DEFAULT_URL = "postgresql+psycopg://dwh:dwh@localhost:5433/nyc_dwh"


def get_engine(url=None):
    """Crée la connexion au Data Warehouse.

    Parameters
    ----------
    url : str, optional
        URL SQLAlchemy ; par défaut la variable ``DWH_URL`` ou ``DEFAULT_URL``.

    Returns
    -------
    sqlalchemy.engine.Engine
        Moteur de connexion.
    """
    return create_engine(url or os.getenv("DWH_URL", DEFAULT_URL))


def _filters(borough):
    """Construit la clause WHERE commune à toutes les requêtes.

    Parameters
    ----------
    borough : str or None
        Arrondissement de départ, ou None pour tous.

    Returns
    -------
    str
        Fragment SQL (paramètres ``:d_from``, ``:d_to`` et ``:borough``).
    """
    clause = "f.pickup_date_id BETWEEN :d_from AND :d_to"
    if borough:
        clause += " AND b.borough_name = :borough"
    return clause


BASE_FROM = """
FROM fact_trip f
JOIN dim_location l ON l.location_id = f.pu_location_id
JOIN dim_borough b ON b.borough_id = l.borough_id
"""


def months(engine):
    """Liste les mois présents dans la table de faits.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Connexion au Data Warehouse.

    Returns
    -------
    pandas.DataFrame
        Colonnes ``year``, ``month``, ``d_from`` et ``d_to`` (clés AAAAMMJJ).
    """
    sql = """
        SELECT d.year, d.month,
               MIN(d.date_id) AS d_from, MAX(d.date_id) AS d_to
        FROM dim_date d
        WHERE d.date_id IN (SELECT DISTINCT pickup_date_id FROM fact_trip)
        GROUP BY d.year, d.month ORDER BY d.year, d.month
    """
    return pd.read_sql(text(sql), engine)


def boroughs(engine):
    """Liste les arrondissements de la dimension géographique.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Connexion au Data Warehouse.

    Returns
    -------
    list of str
        Noms des arrondissements (hors valeurs inconnues).
    """
    sql = """SELECT borough_name FROM dim_borough
             WHERE borough_name NOT IN ('Unknown', 'N/A')
             ORDER BY borough_name"""
    return pd.read_sql(text(sql), engine)["borough_name"].tolist()


QUERIES = {
    "kpis": """
        SELECT COUNT(*) AS trips,
               SUM(f.total_amount) AS revenue,
               AVG(f.total_amount) AS avg_amount,
               AVG(f.trip_distance) AS avg_distance,
               AVG(f.trip_duration_min) AS avg_duration,
               SUM(f.tip_amount) FILTER (WHERE f.payment_type_id = 1)
                 / NULLIF(SUM(f.fare_amount)
                          FILTER (WHERE f.payment_type_id = 1), 0)
                 AS tip_rate
        {from_} WHERE {where}""",
    "daily": """
        SELECT d.full_date AS day, COUNT(*) AS trips,
               AVG(f.total_amount) AS avg_amount
        {from_} JOIN dim_date d ON d.date_id = f.pickup_date_id
        WHERE {where} GROUP BY d.full_date ORDER BY d.full_date""",
    "hour_dow": """
        SELECT d.day_of_week AS dow, f.pickup_hour_id AS hour,
               COUNT(*) AS trips
        {from_} JOIN dim_date d ON d.date_id = f.pickup_date_id
        WHERE {where} GROUP BY 1, 2""",
    "top_zones": """
        SELECT l.zone_name AS zone, b.borough_name AS borough,
               COUNT(*) AS trips, AVG(f.total_amount) AS avg_amount
        {from_} WHERE {where}
        GROUP BY l.zone_name, b.borough_name
        ORDER BY trips DESC LIMIT 10""",
    "by_borough": """
        SELECT b.borough_name AS borough, COUNT(*) AS trips,
               AVG(f.total_amount) AS avg_amount,
               AVG(f.trip_distance) AS avg_distance
        {from_} WHERE {where} AND b.borough_name NOT IN ('Unknown', 'N/A')
        GROUP BY b.borough_name ORDER BY avg_amount DESC""",
    "payment": """
        SELECT p.payment_type_name AS payment, COUNT(*) AS trips
        {from_} JOIN dim_payment_type p
             ON p.payment_type_id = f.payment_type_id
        WHERE {where} GROUP BY p.payment_type_name ORDER BY trips DESC""",
    "zones_map": """
        SELECT l.location_id, l.zone_name AS zone, b.borough_name AS borough,
               COUNT(*) AS trips, AVG(f.total_amount) AS avg_amount
        {from_} WHERE {where}
        GROUP BY l.location_id, l.zone_name, b.borough_name""",
    "top_routes": """
        SELECT l.zone_name AS pickup, l2.zone_name AS dropoff,
               COUNT(*) AS trips, AVG(f.total_amount) AS avg_amount,
               AVG(f.trip_distance) AS avg_distance
        {from_} JOIN dim_location l2 ON l2.location_id = f.do_location_id
        WHERE {where} AND f.pu_location_id <> f.do_location_id
        GROUP BY l.zone_name, l2.zone_name
        ORDER BY trips DESC LIMIT 10""",
    "by_hour": """
        SELECT f.pickup_hour_id AS hour, COUNT(*) AS trips,
               AVG(f.total_amount) AS avg_amount,
               AVG(f.trip_distance / NULLIF(f.trip_duration_min, 0) * 60)
                 FILTER (WHERE f.trip_duration_min >= 1) AS avg_speed_mph
        {from_} WHERE {where} GROUP BY 1 ORDER BY 1""",
    "by_period": """
        SELECT t.day_period AS period, MIN(t.hour_id) AS first_hour,
               COUNT(*) AS trips, AVG(f.total_amount) AS avg_amount,
               AVG(f.trip_distance / NULLIF(f.trip_duration_min, 0) * 60)
                 FILTER (WHERE f.trip_duration_min >= 1) AS avg_speed_mph
        {from_} JOIN dim_time t ON t.hour_id = f.pickup_hour_id
        WHERE {where} GROUP BY t.day_period ORDER BY first_hour""",
}


def run(engine, name, d_from, d_to, borough=None):
    """Exécute une requête analytique avec les filtres du tableau de bord.

    Parameters
    ----------
    engine : sqlalchemy.engine.Engine
        Connexion au Data Warehouse.
    name : str
        Clé de ``QUERIES``.
    d_from, d_to : int
        Bornes de la période (clés AAAAMMJJ incluses).
    borough : str, optional
        Arrondissement de départ.

    Returns
    -------
    pandas.DataFrame
        Résultat de la requête.
    """
    sql = QUERIES[name].format(from_=BASE_FROM, where=_filters(borough))
    params = {"d_from": d_from, "d_to": d_to, "borough": borough}
    return pd.read_sql(text(sql), engine, params=params)
