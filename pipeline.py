import csv
import time
import urllib.parse
import requests

# 1. Configuration des endpoints et constantes
WIKIDATA_URL = "https://query.wikidata.org/sparql"
WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"

# Dictionnaire des types de bâtiments demandés avec vos codes Q validés
BUILDING_TYPES = {
    "school": "Q3914",
    "hospital": "Q16917",
    "cathedral": "Q2977",
    "airport": "Q1248784",
    "residential_building": "Q11755880",
    "stadium": "Q483110",
}


def get_wikidata_buildings(building_type_qcode):
    """Exécute la requête SPARQL optimisée pour un type de bâtiment donné."""
    # Optimisation : wdt:P17 en premier pour indexer rapidement sur la France
    # OPTIONAL sur la description pour laisser vide si elle n'existe pas en anglais
    sparql_query = f"""
    SELECT ?building ?buildingLabel ?description ?article
    WHERE {{
      ?building wdt:P17 wd:Q142 .
      ?building wdt:P31/wdt:P279* wd:{building_type_qcode} .
      
      OPTIONAL {{
        ?building schema:description ?description .
        FILTER(LANG(?description) = "en")
      }}
      
      ?article schema:about ?building ;
               schema:isPartOf <https://en.wikipedia.org/> .
               
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}
    ORDER BY ?building
    LIMIT 100
    """

    headers = {
        "User-Agent": "BuildingBot/1.0 (anass.ouchtoubane@universite-paris-saclay.fr)",
        "Accept": "application/json",
    }

    try:
        response = requests.get(
            WIKIDATA_URL,
            params={"query": sparql_query, "format": "json"},
            headers=headers,
        )
        response.raise_for_status()
        data = response.json()
        return data["results"]["bindings"]
    except Exception as e:
        print(f"Erreur lors de la requête Wikidata: {e}")
        return []


def extract_wikipedia_title(wp_url):
    """Extrait le titre de l'article de l'URL Wikipédia anglaise."""
    parsed_url = urllib.parse.urlparse(wp_url)
    title = parsed_url.path.split("/wiki/")[-1]
    return urllib.parse.unquote(title)


def get_wikipedia_abstract(wp_title):
    """Récupère l'abstract textuel via l'API officielle de Wikipédia."""
    params = {
        "action": "query",
        "format": "json",
        "prop": "extracts",
        "exintro": True,  # Uniquement l'introduction (l'abstract)
        "explaintext": True,  # Texte brut (pas de balises HTML)
        "titles": wp_title,
    }

    headers = {
        "User-Agent": "BuildingBot/1.0 (anass.ouchtoubane@universite-paris-saclay.fr)"
    }

    try:
        response = requests.get(WIKIPEDIA_API_URL, params=params, headers=headers)
        response.raise_for_status()
        data = response.json()
        pages = data["query"]["pages"]

        for page_id, page_data in pages.items():
            if page_id != "-1" and "extract" in page_data:
                return page_data["extract"].strip().replace("\n", " ")
    except Exception as e:
        print(f"Erreur API Wikipédia pour {wp_title}: {e}")

    return ""


def main():
    output_file = "building_dataset.csv"

    # En-têtes lissés au format demandé
    columns = ["type", "name", "link_wikidata", "wikipedia_url", "abstract"]

    # Initialisation du fichier CSV
    with open(output_file, mode="w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)

    # Boucle principale
    for type_name, qcode in BUILDING_TYPES.items():
        print(
            f"\n--- Début du traitement pour la catégorie : {type_name} ({qcode}) ---"
        )

        results = get_wikidata_buildings(qcode)
        print(f"{len(results)} entités trouvées sur Wikidata.")

        rows_written = 0
        for row in results:
            name = row["buildingLabel"]["value"]
            link_wikidata = row["building"][
                "value"
            ]  # Récupère l'URI complète de l'entité Wikidata
            wp_url = row["article"]["value"]

            # Extraction de l'abstract Wikipédia via l'API officielle
            wp_title = extract_wikipedia_title(wp_url)
            abstract = get_wikipedia_abstract(wp_title)

            # Si l'abstract est vide, on écrit une chaîne vide (Règle de gestion des données manquantes)
            if not abstract:
                abstract = ""

            # Écriture immédiate avec la structure de colonnes finale
            with open(output_file, mode="a", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(
                    [type_name, name, link_wikidata, wp_url, abstract]
                )

            rows_written += 1
            if rows_written % 10 == 0:
                print(f"Progression : {rows_written}/100 traités...")

            # Pause politique de politesse API
            time.sleep(0.2)

    print(f"\n[Succès] Pipeline terminé. Fichier enregistré sous : {output_file}")


if __name__ == "__main__":
    main()