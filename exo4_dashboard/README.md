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
- **Filtres :** la période (un mois ou toute la période) et l'arrondissement de départ.
- **Indicateurs :** nombre de courses, chiffre d'affaires, prix moyen, distance moyenne, taux de pourboire (paiements par carte).
- **Courses par jour :** évolution quotidienne, qui fait ressortir le cycle hebdomadaire.
- **Heatmap jour × heure :** pic de 17 h à 19 h en semaine, activité nocturne le week-end.
- **Top 10 des zones de départ :** Midtown, Upper East Side, JFK…
- **Prix moyen par arrondissement :** chemin `fact_trip → dim_location → dim_borough`, c'est-à-dire la branche « flocon » du modèle.
- **Moyens de paiement**
- **Vitesse moyenne par moment de la journée :** dimension `dim_time`.

Chaque graphique a une infobulle au survol et un bloc « Voir les données » qui affiche le tableau correspondant.
Les requêtes SQL sont regroupées dans `src/dashboard/queries.py`. Leurs résultats sont mis en cache 10 minutes.

Capture d'écran : `reports/figures/dashboard_full.png`.
