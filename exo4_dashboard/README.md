# Exercice 4 — Tableau de bord (Streamlit)

Projet Python géré avec **uv** (obligatoire). Le tableau de bord est **connecté directement au Data Warehouse PostgreSQL** (`nyc_dwh`, modèle en flocon de l'exercice 3), qui joue ici le rôle de datamart.

## Lancement
```bash
docker compose up -d postgres        # depuis la racine du projet
uv sync
uv run streamlit run src/dashboard/app.py
```
Ouvrir ensuite http://localhost:8501.
La connexion se configure avec la variable `DWH_URL`. Par défaut : `postgresql+psycopg://dwh:dwh@localhost:5433/nyc_dwh`.

## Contenu
- **Barre latérale :** filtres (période : un mois ou toute la période ; arrondissement de départ) et rappel de la chaîne de données.
- **Indicateurs :** nombre de courses, chiffre d'affaires, prix moyen, distance moyenne, taux de pourboire (paiements par carte). Quand un mois est sélectionné, chaque indicateur affiche son évolution par rapport au mois précédent.
- **Onglet Activité :** courses par jour avec moyenne mobile sur 7 jours, heatmap jour × heure (`dim_date` × `dim_time`).
- **Onglet Géographie :** carte interactive des zones de départ (taille = nombre de courses, couleur = prix moyen), top 10 des zones de départ, top 10 des trajets, prix moyen par arrondissement (chemin `fact_trip → dim_location → dim_borough`, la branche « flocon » du modèle).
- **Onglet Prix & paiements :** répartition des moyens de paiement, prix moyen selon l'heure de départ.
- **Onglet Trafic :** vitesse moyenne heure par heure et par moment de la journée (`dim_time`).

Chaque graphique a une infobulle au survol et un bloc « Voir les données » qui affiche le tableau correspondant.
Les requêtes SQL sont regroupées dans `src/dashboard/queries.py`. Leurs résultats sont mis en cache 10 minutes.

La carte utilise `references/taxi_zone_centroids.csv` : un point intérieur à chaque zone de taxi, calculé une fois pour toutes à partir du shapefile officiel NYC TLC (`taxi_zones.zip`, projection EPSG:2263 convertie en latitude/longitude). Le fond de carte (Carto) ne demande pas de clé d'API.

Captures d'écran : `reports/figures/dashboard_*.png`.
