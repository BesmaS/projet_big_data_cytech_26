# Rapport — Data Engineering pour l'Intelligence Artificielle

- **Projet :** pipeline Big Data sur les courses de taxis jaunes de New York (NYC TLC)
- **Cours :** Data Engineering pour l'IA — CY Tech, Rakib SHEIKH
- **Dépôt GitHub :** https://github.com/BesmaS/projet_big_data_cytech_26 (branche `dev`, PR vers `main`)

| Membre | Classe |
|---|---|
| _à compléter_ | _à compléter_ |

---

## Sommaire
1. [Architecture générale](#1-architecture-générale)
2. [Infrastructure](#2-infrastructure)
3. [Exercice 1 — Collecte vers le Data Lake](#3-exercice-1--collecte-vers-le-data-lake)
4. [Exercice 2 — Nettoyage et ingestion multi-branche](#4-exercice-2--nettoyage-et-ingestion-multi-branche)
5. [Exercice 3 — Data Warehouse en flocon](#5-exercice-3--data-warehouse-en-flocon)
6. [Exercice 4 — Tableau de bord](#6-exercice-4--tableau-de-bord)
7. [Exercice 5 — Modèle de prédiction du prix](#7-exercice-5--modèle-de-prédiction-du-prix)
8. [Difficultés rencontrées](#8-difficultés-rencontrées)
9. [Reproduire le projet](#9-reproduire-le-projet)

---

## 1. Architecture générale

Le projet reproduit, en local, l'architecture data d'une grande entreprise : les données brutes sont d'abord **stockées sans transformation** dans un Data Lake, puis **validées et modélisées** dans un Data Warehouse lorsqu'un usage métier apparaît. Deux consommateurs les exploitent ensuite : un tableau de bord (analyse métier) et un modèle de machine learning (prédiction).

```mermaid
flowchart LR
    SRC["🌐 NYC TLC<br/>fichiers parquet<br/>mensuels"]

    subgraph LAKE["Data Lake — RustFS (S3)"]
        RAW[("nyc_raw/<br/>données brutes")]
        CLEAN[("nyc_clean/<br/>données validées")]
    end

    subgraph DWH["Data Warehouse — PostgreSQL"]
        FACT[("fact_trip<br/>+ 8 dimensions<br/>modèle en flocon")]
    end

    DASH["📊 Exo 4<br/>Dashboard Streamlit"]
    ML["🤖 Exo 5<br/>Modèle de prix<br/>+ appli Streamlit"]

    SRC -- "Exo 1 · Scala/Spark" --> RAW
    RAW -- "Exo 2 · job Spark" --> SPARK{{"validate()"}}
    SPARK -- "Branche 1" --> CLEAN
    SPARK -- "Branche 2<br/>toFactTrip()" --> FACT
    FACT -- "SQL" --> DASH
    CLEAN -- "pyarrow S3" --> ML
```

| Couche | Technologie | Rôle |
|---|---|---|
| Collecte | Scala 2.13, Spark 4.2 (S3A), sbt | Exercice 1 |
| Data Lake | RustFS (compatible S3) | Stockage brut et nettoyé |
| Traitement | Scala, Spark 4.2 | Exercice 2 (validation + ingestion) |
| Data Warehouse | PostgreSQL 17 | Exercice 3 (modèle en flocon) |
| Visualisation | Python, Streamlit, Plotly, SQLAlchemy (uv) | Exercice 4 |
| Machine learning | Python, scikit-learn, pyarrow (uv) | Exercice 5 |

**Volumes traités** : janvier et février 2025, soit **7 052 769 courses brutes** et **6 717 780 courses validées**.

---

## 2. Infrastructure

Toute l'infrastructure est décrite dans `docker-compose.yml` et se lance avec `docker compose up -d`.

```mermaid
flowchart TB
    subgraph HOST["Machine du développeur"]
        SBT["sbt run<br/>Exos 1 & 2<br/>Spark local[*]"]
        UV["uv run<br/>Exos 4 & 5"]
    end
    subgraph DOCKER["Docker Compose — réseau spark-net"]
        R["rustfs<br/>:9000 API S3<br/>:9001 console"]
        P["postgres:17<br/>:5433 → 5432<br/>base nyc_dwh"]
        M["spark-master :8080"]
        W1["spark-worker-1"]
        W2["spark-worker-2"]
        M --- W1
        M --- W2
    end
    INIT["exo3_sql_olap/<br/>creation.sql<br/>insertion.sql"] -. "exécutés au 1er démarrage<br/>(docker-entrypoint-initdb.d)" .-> P
    SBT --> R
    SBT --> P
    UV --> P
    UV --> R
```

Choix d'infrastructure :
- **PostgreSQL ajouté au docker-compose** : il joue le rôle de Data Warehouse. Il est exposé sur le port **5433** pour ne pas entrer en conflit avec un PostgreSQL déjà installé sur le poste.
- **Initialisation automatique du schéma** : `creation.sql` et `insertion.sql` sont montés dans `/docker-entrypoint-initdb.d`, donc les tables et les données de référence existent dès le premier démarrage, avant l'ingestion (comme l'exige l'exercice 2).
- **Configuration par variables d'environnement** (`S3_ENDPOINT`, `JDBC_URL`, `DWH_URL`…) avec des valeurs par défaut pour le local : le même code peut être déployé sans modification.

---

## 3. Exercice 1 — Collecte vers le Data Lake

**Code :** `exo1_data_retrieval/src/main/scala/fr/cytech/integration/Main.scala`

Le programme propose trois modes, un par question du sujet :

```mermaid
flowchart LR
    NYC["CDN NYC TLC<br/>yellow_tripdata_AAAA-MM.parquet"]
    LOCAL[("data/raw/")]
    S3[("s3a://datalake/nyc_raw/")]
    NYC -- "① download" --> LOCAL
    LOCAL -- "② upload" --> S3
    NYC -- "③ direct (streaming,<br/>sans disque local)" --> S3
    S3 -- "contrôle : relecture Spark<br/>+ comptage" --> OK["✅ N courses"]
```

| Mode | Commande | Ce qu'il fait |
|---|---|---|
| `download` | `sbt "run download 2025-01"` | Télécharge le parquet dans `data/raw/` |
| `upload` | `sbt "run upload 2025-01"` | Envoie le fichier local vers `nyc_raw/` sur RustFS |
| `direct` | `sbt "run direct 2025-02"` | Copie le flux HTTP directement vers RustFS, sans écrire sur le disque |

Points notables :
- **Accès S3 via Hadoop S3A** (`FileSystem` Hadoop), configuré comme dans le README du template (path-style, sans SSL).
- **Création automatique du bucket** `datalake` avec le SDK AWS S3, car S3A ne sait pas créer de bucket.
- **Vérification** : après chaque envoi, le fichier est relu avec `spark.read.parquet` et le nombre de lignes est affiché.
- **Validation des arguments** : le mois doit respecter le format `AAAA-MM` et être postérieur à 2009 (début des données Yellow Taxi).
- **Tests unitaires** (`MainSpec.scala`, ScalaTest) : validation des mois, construction des URL et des chemins S3, lecture de la configuration.

Résultat dans RustFS : `nyc_raw/yellow_tripdata_2025-01.parquet` (59 Mo, 3 475 226 courses) et `nyc_raw/yellow_tripdata_2025-02.parquet` (60 Mo, 3 577 543 courses).

---

## 4. Exercice 2 — Nettoyage et ingestion multi-branche

**Code :** `exo2_data_ingestion/src/main/scala/fr/cytech/integration/` — `Main.scala` (orchestration, I/O) et `Transformations.scala` (logique métier pure, testable sans RustFS ni PostgreSQL).

### 4.1 Déroulement du job

Conformément au schéma du sujet, **un seul job Spark** lit le fichier brut et alimente deux branches. Le DataFrame validé est mis en cache (`persist(MEMORY_AND_DISK)`) pour ne pas être recalculé par chaque branche.

```mermaid
flowchart TB
    RAW[("s3a://datalake/nyc_raw/<br/>yellow_tripdata_2025-01.parquet")]
    N["normalize()<br/>noms et types canoniques"]
    V["validate()<br/>contrat de données NYC TLC"]
    C[("persist")]
    B1[("Branche 1<br/>s3a://datalake/nyc_clean/<br/>parquet nettoyé")]
    T["toFactTrip()<br/>clés de dimensions + durée"]
    D["DELETE FROM fact_trip<br/>WHERE source_file = ?"]
    B2[("Branche 2<br/>PostgreSQL fact_trip<br/>JDBC batch 10 000")]
    RAW --> N --> V --> C
    C --> B1
    C --> T --> D --> B2
```

### 4.2 Normalisation
Les fichiers NYC TLC changent de schéma selon les années (`VendorID` / `vendor_id`, colonne `cbd_congestion_fee` apparue en 2025, types `int` / `long` / `double`). `normalize()` renomme les colonnes vers un **schéma canonique**, convertit les types et crée à `null` les colonnes absentes. Le même job peut donc traiter des mois d'années différentes.

### 4.3 Contrat de données (validation)
Les règles viennent du dictionnaire de données officiel *Yellow Taxi Trip Records* :

| Règle | Rejet si… |
|---|---|
| Fournisseur | `vendor_id` ∉ {1, 2, 6, 7} |
| Dates | date de prise en charge absente ou **hors du mois** du fichier |
| Durée | ≤ 0 ou > 24 h |
| Passagers | hors de 0 à 9 (null accepté) |
| Distance | hors de 0 à 200 miles |
| Code tarifaire | ∉ {1…6, 99} (null remplacé par 99 « inconnu ») |
| `store_and_fwd_flag` | ≠ Y / N |
| Zones | `PULocationID` / `DOLocationID` hors de 1 à 265 |
| Paiement | ∉ {0…6} |
| Montants | `fare_amount`, `tip_amount`, `tolls_amount` ou `total_amount` négatifs |

Les valeurs manquantes **réparables** sont complétées au lieu de rejeter la ligne : surcharges et frais absents → 0, code tarifaire absent → 99.

**Résultats :**

| Mois | Courses brutes | Courses valides | Rejetées | Taux de rejet |
|---|---:|---:|---:|---:|
| 2025-01 | 3 475 226 | 3 328 607 | 146 619 | 4,2 % |
| 2025-02 | 3 577 543 | 3 389 173 | 188 370 | 5,3 % |
| **Total** | **7 052 769** | **6 717 780** | **334 989** | **4,7 %** |

### 4.4 Branche 1 — parquet nettoyé
Le résultat validé est écrit en parquet (compression Snappy) dans `s3a://datalake/nyc_clean/`. C'est la source de l'exercice 5 : les data scientists travaillent sur une donnée déjà conforme au contrat.

### 4.5 Branche 2 — ingestion dans le Data Warehouse
- `toFactTrip()` transforme chaque course **en mémoire** au format de `fact_trip` : clés de date `AAAAMMJJ` (vers `dim_date`), heures (vers `dim_time`), durée en minutes, montants arrondis en `NUMERIC(10,2)`, nom du fichier source.
- Écriture JDBC en mode `Append` dans une table **créée au préalable par `creation.sql`** : les contraintes (clés étrangères, `CHECK`) sont donc vérifiées par PostgreSQL à l'insertion, ce qui fait une seconde barrière de qualité.
- **Idempotence** : avant l'écriture, les lignes du même fichier source sont supprimées. Relancer un mois ne crée pas de doublons.
- Performance : 8 partitions en parallèle, lots de 10 000 lignes, `reWriteBatchedInserts=true` côté driver PostgreSQL.

### 4.6 Tests
`MainSpec.scala` crée de petits DataFrames en mémoire et vérifie : la normalisation, l'acceptation d'une course correcte, le rejet de chaque règle du contrat, la complétion des valeurs manquantes, le calcul des clés de dimensions et de la durée, la configuration.

---

## 5. Exercice 3 — Data Warehouse en flocon

**Scripts :** `exo3_sql_olap/creation.sql` (tables et contraintes) et `exo3_sql_olap/insertion.sql` (données de référence). SGBD : **PostgreSQL**.

### 5.1 Schéma

```mermaid
erDiagram
    fact_trip }o--|| dim_vendor : "vendor_id"
    fact_trip }o--|| dim_rate_code : "rate_code_id"
    fact_trip }o--|| dim_payment_type : "payment_type_id"
    fact_trip }o--|| dim_date : "pickup / dropoff_date_id"
    fact_trip }o--|| dim_time : "pickup / dropoff_hour_id"
    fact_trip }o--|| dim_location : "pu / do_location_id"
    dim_location }o--|| dim_borough : "borough_id"
    dim_location }o--|| dim_service_zone : "service_zone_id"

    fact_trip {
        bigserial trip_id PK
        smallint vendor_id FK
        int pickup_date_id FK
        smallint pickup_hour_id FK
        int dropoff_date_id FK
        smallint dropoff_hour_id FK
        smallint pu_location_id FK
        smallint do_location_id FK
        smallint rate_code_id FK
        smallint payment_type_id FK
        timestamp pickup_datetime
        timestamp dropoff_datetime
        smallint passenger_count
        numeric trip_distance
        numeric trip_duration_min
        numeric fare_amount
        numeric tip_amount
        numeric tolls_amount
        numeric total_amount
        varchar source_file
    }
    dim_vendor {
        smallint vendor_id PK
        varchar vendor_name
    }
    dim_rate_code {
        smallint rate_code_id PK
        varchar rate_code_name
    }
    dim_payment_type {
        smallint payment_type_id PK
        varchar payment_type_name
    }
    dim_date {
        int date_id PK
        date full_date
        smallint year
        smallint quarter
        smallint month
        smallint day_of_week
        boolean is_weekend
    }
    dim_time {
        smallint hour_id PK
        varchar day_period
        boolean is_rush_hour
    }
    dim_location {
        smallint location_id PK
        varchar zone_name
        smallint borough_id FK
        smallint service_zone_id FK
    }
    dim_borough {
        smallint borough_id PK
        varchar borough_name
    }
    dim_service_zone {
        smallint service_zone_id PK
        varchar service_zone_name
    }
```

*(Les autres montants de `fact_trip` — `extra`, `mta_tax`, `improvement_surcharge`, `congestion_surcharge`, `airport_fee`, `cbd_congestion_fee` — et `store_and_fwd_flag` sont omis du schéma pour la lisibilité.)*

- **Table de faits `fact_trip`** : grain = **une course**. Elle contient les mesures additives (montants, distance, durée) et les clés vers les dimensions.
- **Dimensions** : fournisseur, code tarifaire, moyen de paiement, date, heure, zone. `dim_date` et `dim_location` sont utilisées deux fois (**dimensions de rôle** : prise en charge et dépose).
- **Contraintes** : clés primaires et étrangères, `CHECK` reprenant le contrat de données (zone entre 1 et 265, passagers entre 0 et 9, montants positifs, dépose postérieure à la prise en charge…), index sur les clés étrangères les plus filtrées.

### 5.2 Justification du choix : modèle en flocon

Le passage d'une table unique orientée **OLTP** (optimisée pour insérer une course) à un modèle **OLAP** (optimisé pour agréger) était demandé. Nous avons choisi le **flocon** plutôt que l'étoile ou la constellation :

| Modèle | Analyse pour ce projet |
|---|---|
| Étoile | Toutes les dimensions dénormalisées. `dim_location` répéterait le nom d'arrondissement et de zone de service sur chacune des 265 zones. |
| **Flocon ✅** | La dimension géographique a une **vraie hiérarchie** : zone → arrondissement (borough) et zone → zone de service. La normaliser évite la redondance, garantit la cohérence (un arrondissement n'a qu'une orthographe) et permet d'agréger directement par arrondissement. |
| Constellation | Utile avec plusieurs tables de faits (par ex. taxis jaunes + verts + VTC). Nous n'avons qu'un seul processus métier, la course de taxi jaune. |

Le coût du flocon (une jointure de plus pour remonter à l'arrondissement) est faible : `dim_location` ne fait que 265 lignes. Les autres dimensions restent en étoile, car elles n'ont pas de hiérarchie : les découper n'apporterait rien.

### 5.3 Données de référence (`insertion.sql`)
Le script est **rejouable** (`TRUNCATE … RESTART IDENTITY CASCADE` puis `INSERT`) :

| Table | Lignes | Source |
|---|---:|---|
| `dim_vendor` | 4 | Dictionnaire NYC TLC |
| `dim_rate_code` | 7 | Dictionnaire NYC TLC (+ 99 inconnu) |
| `dim_payment_type` | 7 | Dictionnaire NYC TLC |
| `dim_borough` | 8 | `taxi_zone_lookup.csv` |
| `dim_service_zone` | 5 | `taxi_zone_lookup.csv` |
| `dim_location` | 265 | `taxi_zone_lookup.csv` |
| `dim_date` | 8 035 | Calendrier généré (`generate_series`) |
| `dim_time` | 24 | Heures avec période de la journée et heure de pointe |

Après ingestion, `fact_trip` contient **6 717 780 lignes** (1,7 Go avec les index).

---

## 6. Exercice 4 — Tableau de bord

**Code :** `exo4_dashboard/src/dashboard/` — `app.py` (interface) et `queries.py` (requêtes SQL). Projet géré avec **uv**.

Le sujet propose Tableau ou Power BI ; nous avons choisi **Streamlit** (option proposée « pour les plus chauds »), connecté **directement au Data Warehouse PostgreSQL** via SQLAlchemy. Toutes les agrégations sont faites en SQL par PostgreSQL : Streamlit ne reçoit que des résultats agrégés, jamais les 6,7 millions de lignes.

```mermaid
flowchart LR
    U["👤 Navigateur<br/>localhost:8501"] --> APP["app.py<br/>Streamlit + Plotly"]
    APP -- "filtres : période,<br/>arrondissement" --> Q["queries.py<br/>requêtes SQL<br/>(cache 10 min)"]
    Q -- "SQLAlchemy<br/>psycopg" --> PG[("PostgreSQL<br/>fact_trip ⋈ dimensions")]
```

**Organisation du tableau de bord :**
- **Barre latérale** : filtres (période et arrondissement de départ) et rappel de la chaîne de données.
- **Indicateurs clés** : 6 717 780 courses, 180,7 M$ de chiffre d'affaires, prix moyen 26,89 $, distance moyenne 3,07 miles, pourboire moyen 22,8 % (paiements par carte). Quand un mois est sélectionné, chaque indicateur affiche son **évolution par rapport au mois précédent** (février : +1,8 % de courses, −1,7 % sur le prix moyen).
- **Onglet Activité** :
  - courses par jour avec une moyenne mobile sur 7 jours. Le cycle hebdomadaire est net : en moyenne 91 000 courses le lundi contre 126 000 le samedi ;
  - heatmap jour × heure (`dim_date` × `dim_time`) : pic de 17 h à 19 h en semaine, activité nocturne le week-end.
- **Onglet Géographie** :
  - **carte interactive** des zones de départ (taille = nombre de courses, couleur = prix moyen) ;
  - top 10 des zones de départ, dominé par Manhattan (Midtown, Upper East Side) et JFK ;
  - top 10 des trajets ;
  - prix moyen par arrondissement. Ce graphique suit la branche « flocon » `fact_trip → dim_location → dim_borough`. Les départs du Queens (JFK, LaGuardia) coûtent environ trois fois plus cher que ceux de Manhattan.
- **Onglet Prix & paiements** :
  - moyens de paiement : la carte bancaire représente 71 % des courses ;
  - prix moyen selon l'heure de départ : maximum à 5 h (34,43 $), heure des trajets vers les aéroports.
- **Onglet Trafic** : vitesse moyenne heure par heure, de 30 km/h à 5 h à 15 km/h à 17 h. La congestion divise donc la vitesse par deux.

Pour la carte, les coordonnées des 265 zones ne sont pas dans les données de courses. Nous les avons calculées une fois pour toutes à partir du shapefile officiel NYC TLC (`taxi_zones.zip`) : un point intérieur à chaque zone, converti de la projection EPSG:2263 en latitude/longitude. Le résultat est stocké dans `references/taxi_zone_centroids.csv`.

Chaque graphique a une infobulle au survol et un bloc « Voir les données » avec le tableau correspondant.

**Captures du tableau de bord :**

![Onglet Activité](../reports/figures/dashboard_activite.png)

![Onglet Géographie](../reports/figures/dashboard_geographie.png)

![Onglet Prix et paiements](../reports/figures/dashboard_prix_paiements.png)

![Onglet Trafic](../reports/figures/dashboard_trafic.png)

---

## 7. Exercice 5 — Modèle de prédiction du prix

**Code :** `exo5_ml_prediction_service/src/taxi_fare/`. Projet géré avec **uv**. L'entraînement et l'inférence sont des **scripts Python** (commandes `taxi-train` et `taxi-predict`), pas des notebooks.

### 7.1 Chaîne de traitement

```mermaid
flowchart LR
    S3[("RustFS<br/>nyc_clean/<br/>(branche 1)")] -- "pyarrow S3" --> D["data.py<br/>chargement +<br/>validate_training_data()"]
    D --> F["features.py<br/>variables explicatives"]
    F --> T["train.py<br/>HistGradientBoosting<br/>train : 2025-01<br/>test : 2025-02"]
    T --> M[("models/<br/>modèle .joblib<br/>+ metrics.json")]
    M --> P["predict.py (CLI)<br/>validate_inference_input()"]
    M --> A["app.py<br/>Streamlit"]
```

### 7.2 Choix du modèle
- **Cible** : `total_amount`, le prix total payé par le client (tarif, taxes, péages et pourboire).
- **Variables** (13) : distance, zones de départ et d'arrivée, heure, jour de la semaine, week-end, code tarifaire, moyen de paiement, compagnie, nombre de passagers, départ ou arrivée à un aéroport, même zone.
- **Variable exclue volontairement** : la **durée** de la course. Elle améliorerait le score, mais elle n'est connue qu'à l'arrivée, alors que le service doit estimer le prix **avant** la course. L'utiliser serait une fuite de données (*data leakage*).
- **Algorithme** : `HistGradientBoostingRegressor` (scikit-learn), 300 itérations maximum, taux d'apprentissage 0,1, arrêt anticipé. Il gère nativement les variables catégorielles (zones, codes) et s'entraîne en environ 27 secondes sur 3,3 millions de lignes.
- **Validation temporelle** : entraînement sur **janvier 2025**, test sur **février 2025**. C'est plus réaliste qu'un découpage aléatoire, car le modèle est évalué sur un mois qu'il n'a jamais vu, comme en production.

### 7.3 Résultats

| Jeu de test : février 2025 (3,39 M courses) | RMSE | MAE | R² |
|---|---:|---:|---:|
| Référence naïve (prix moyen) | 19,51 $ | 12,27 $ | 0,00 |
| **HistGradientBoosting** | **5,35 $** | **2,74 $** | **0,925** |

**L'objectif du sujet (RMSE < 10) est atteint**, avec une erreur divisée par 3,6 par rapport à la référence naïve.

**Métriques :** nous gardons le **RMSE** demandé par le sujet et ajoutons la **MAE**. Le RMSE pénalise fortement les grosses erreurs, donc il est dominé par les rares courses très chères (aéroports, tarifs négociés). La MAE se lit directement comme « l'erreur moyenne en dollars » : en moyenne, le modèle se trompe de 2,74 $ sur le prix d'une course. Le R² indique que le modèle explique 92,5 % de la variance du prix.

### 7.4 Qualité du code
- **Tests unitaires** (pytest, 27 tests) sur les données d'entrée **à l'entraînement** (`validate_training_data`) et **à l'inférence** (`validate_inference_input`) : colonnes manquantes, valeurs hors du dictionnaire NYC TLC, valeurs nulles, dates illisibles, cible négative. D'autres tests portent sur les variables explicatives et la prédiction.
- **PEP 8** : `flake8 src tests` ne remonte aucune erreur.
- **Documentation** : docstrings au format **NumpyDoc**, squelette généré avec `pyment -o numpydoc` puis complété à la main.

### 7.5 Interface Streamlit (option)
L'application permet de choisir le départ, l'arrivée, la date, l'heure, les passagers, le tarif, le paiement et la compagnie. Le prix estimé s'affiche en direct, avec l'erreur moyenne du modèle (± 2,74 $).
- **Distance pré-remplie** : distance à vol d'oiseau entre les deux zones × 1,25. Ce facteur est le rapport médian « distance réelle / vol d'oiseau » mesuré sur 2,9 millions de courses de janvier 2025. L'utilisateur peut corriger la valeur.
- **Tarif proposé automatiquement** : forfait JFK ou Newark quand le trajet touche l'aéroport.
- **Carte du trajet**.
- **Courbe « et si je partais à une autre heure ? »** : la même course est prédite pour les 24 heures de la journée. Par exemple, Midtown → Upper West Side (2,2 miles) coûte 20,74 $ à 6 h et 26,47 $ en fin d'après-midi : le modèle a appris l'effet des heures de pointe.

![Application de prédiction](../reports/figures/ml_app.png)

---

## 8. Difficultés rencontrées

| Problème | Solution |
|---|---|
| Spark sur Java 17+ : `IllegalAccessError` (`sun.nio.ch`) | Options `--add-exports` / `--add-opens` dans `build.sbt`, avec `fork := true` pour qu'elles s'appliquent à `sbt run` et aux tests. |
| Écriture S3A sous Windows : besoin de `winutils.exe` pour le tampon disque | Tampon d'upload en mémoire : `fs.s3a.fast.upload.buffer = bytebuffer`. |
| Le site NYC TLC refuse les requêtes sans `User-Agent` | Ajout d'un en-tête `User-Agent` sur la connexion HTTP. |
| S3A ne crée pas les buckets | Création du bucket `datalake` avec le SDK AWS S3 avant l'écriture. |
| Schéma des fichiers parquet variable selon les années | Fonction `normalize()` vers un schéma canonique. |
| Conflit de port avec un PostgreSQL local | Exposition du conteneur sur le port 5433. |
| Doublons en cas de relance du job | Suppression préalable des lignes du même `source_file` (job idempotent). |
| Courses aberrantes (dates hors du mois, durées négatives, montants négatifs) | Contrat de données dans `validate()` et contraintes `CHECK` en base. |
| `pyment -w` (v0.3.3) vide les sections `Returns` / `Raises` déjà rédigées | Génération du squelette seulement (`pyment -o numpydoc`), puis complétion manuelle. |

**Pistes d'amélioration :**
- Exercice 6 (optionnel) : orchestrer les exercices 1 et 2 chaque mois avec **Airflow** (DAG `download → ingestion`), avec reprise sur erreur.
- Soumettre le job Spark au cluster Docker (`spark-master:7077`) plutôt qu'en `local[*]`.
- Conserver les lignes rejetées dans une zone de quarantaine (`nyc_rejected/`) pour en analyser les causes.
- Gouvernance et lignage de la donnée avec **DataHub**.

---

## 9. Reproduire le projet

Prérequis : Docker Desktop, JDK 17 ou plus, sbt, uv.

```bash
# 0. Infrastructure (RustFS + PostgreSQL ; le schéma est créé automatiquement)
docker compose up -d rustfs postgres

# 1. Collecte (exo 1)
cd exo1_data_retrieval
sbt "run download 2025-01"   # vers data/raw/
sbt "run upload 2025-01"     # data/raw/ vers RustFS nyc_raw/
sbt "run direct 2025-02"     # NYC TLC directement vers RustFS
sbt test

# 2. Nettoyage et ingestion (exo 2) : branche 1 (nyc_clean/) + branche 2 (PostgreSQL)
cd ../exo2_data_ingestion
sbt "run 2025-01 2025-02"
sbt test

# 3. Vérification du Data Warehouse (exo 3)
docker exec -it postgres psql -U dwh -d nyc_dwh -c "SELECT count(*) FROM fact_trip;"

# 4. Tableau de bord (exo 4) : http://localhost:8501
cd ../exo4_dashboard
uv sync && uv run streamlit run src/dashboard/app.py

# 5. Modèle de prix (exo 5)
cd ../exo5_ml_prediction_service
uv sync
uv run pytest && uv run flake8 src tests
uv run taxi-train --train-months 2025-01 --test-months 2025-02
uv run taxi-predict --pickup "2025-03-14 18:30" --distance 17.5 --pu 132 --do 236 --rate-code 2
uv run streamlit run src/taxi_fare/app.py
```

Console RustFS : http://localhost:9001 (identifiants `rustfsadmin` / `rustfsadmin`).
