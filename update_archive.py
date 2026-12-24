

import json
import time
import urllib.request
import urllib.parse
import urllib.error
from datetime import date
from pathlib import Path
from collections import defaultdict

API = "https://www.wikidata.org/w/api.php"

ARCHIVES = [
    Path("TombaloI.json"),
    Path("TombaloE.json"),
    Path("TombaloS.json"),
    Path("TombaloF.json")
]

HEADERS = {
    "User-Agent": (
        "TombaloArchive/0.7 "
        "(https://github.com/Tombalo-Archive/tombalo-data)"
    )
}

TODAY = date.today()
STATE = Path("update_state.json")

if STATE.exists():
    state = json.loads(STATE.read_text(encoding="utf-8"))
    completed_ids = set(state.get("completed_ids", []))
else:
    completed_ids = set()


def save_state():
    temporary = STATE.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(
            {"completed_ids": sorted(completed_ids)},
            indent=2
        ) + "\n",
        encoding="utf-8"
    )
    temporary.replace(STATE)
archives = {}
people_by_id = defaultdict(list)


def save_archive(path):
    data = archives[path]
    data["ultimo_aggiornamento"] = TODAY.isoformat()

    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )
    temporary.replace(path)


def get_entities(ids):
    params = {
        "action": "wbgetentities",
        "ids": "|".join(ids),
        "props": "claims",
        "format": "json",
        "maxlag": 5
    }

    url = API + "?" + urllib.parse.urlencode(params)

    for attempt in range(4):
        delay = 30 * (attempt + 1)

        try:
            request = urllib.request.Request(
                url, headers=HEADERS
            )

            with urllib.request.urlopen(
                request, timeout=30
            ) as response:
                result = json.load(response)
                retry_after = response.headers.get("Retry-After")

            if "error" not in result:
                return result["entities"]

            print(f"Errore API: {result['error']}", flush=True)

            if retry_after and retry_after.isdigit():
                delay = max(delay, int(retry_after))

        except urllib.error.HTTPError as error:
            print(f"Errore HTTP: {error}", flush=True)
            retry_after = error.headers.get("Retry-After")

            if retry_after and retry_after.isdigit():
                delay = max(delay, int(retry_after))

        except Exception as error:
            print(f"Errore: {error}", flush=True)

        if attempt < 3:
            print(f"Attesa: {delay} secondi", flush=True)
            time.sleep(delay)

    return None


# Caricamento dei quattro archivi

for path in ARCHIVES:
    if not path.exists():
        print(f"Archivio non disponibile: {path}")
        continue

    data = json.loads(path.read_text(encoding="utf-8"))
    archives[path] = data

    alive_count = 0

    for person in data["people"]:
        if (
            person.get("status") == "Vivo"
            and not person.get("data_morte")
        ):
            people_by_id[person["id"]].append((path, person))
            alive_count += 1

    print(f"{path}: {alive_count} vivi da controllare")


# Eliminazione delle interrogazioni duplicate

all_ids = set(people_by_id.keys())

completed_ids.intersection_update(all_ids)

if all_ids and completed_ids == all_ids:
    completed_ids.clear()

ids = sorted(all_ids - completed_ids)

print(f"Personaggi complessivi: {len(all_ids)}")
print(f"Gia controllati: {len(completed_ids)}")
print(f"Ancora da controllare: {len(ids)}")
total_records = sum(
    len(records) for records in people_by_id.values()
)

saved_requests = total_records - len(all_ids)

print("\n--- OTTIMIZZAZIONE ---")
print(f"Schede da controllare: {total_records}")
print(f"Personaggi univoci: {len(all_ids)}")
print(f"Controlli duplicati evitati: {saved_requests}")

if total_records:
    reduction = 100 * saved_requests / total_records
    print(f"Riduzione controlli: {reduction:.1f}%")


# Controllo centralizzato su Wikidata

changes = defaultdict(int)
updated_ids = set()
checked = 0

for start in range(0, len(ids), 50):
    batch = ids[start:start + 50]
    entities = get_entities(batch)

    if entities is None:
        print(
            "Controllo parziale: servizio non disponibile. "
            "Aggiornamenti precedenti conservati.",
            flush=True
        )
        break

    modified_archives = set()

    for person_id in batch:
        entity = entities.get(person_id, {})
        claims = entity.get("claims", {})
        deaths = set()

        for claim in claims.get("P570", []):
            if claim.get("rank") == "deprecated":
                continue

            if not claim.get("references"):
                continue

            value = (
                claim.get("mainsnak", {})
                .get("datavalue", {})
                .get("value", {})
            )

            if not isinstance(value, dict):
                continue

            if value.get("precision", 0) < 11:
                continue

            try:
                death = date.fromisoformat(
                    value["time"].lstrip("+")[:10]
                )

                if death <= TODAY:
                    deaths.add(death)

            except (ValueError, KeyError, TypeError):
                continue

        if len(deaths) != 1:
            continue

        death = next(iter(deaths))

        for path, person in people_by_id[person_id]:
            try:
                birth = date.fromisoformat(
                    person["data_nascita"]
                )
            except (ValueError, KeyError, TypeError):
                continue

            if death < birth:
                continue

            person["status"] = "Morto"
            person["data_morte"] = death.isoformat()
            person["ultimo_controllo"] = TODAY.isoformat()
            person["stato_fonte"] = (
                "Wikidata P570 con riferimenti"
            )

            changes[path] += 1
            modified_archives.add(path)
            updated_ids.add(person_id)

            print(
                f"AGGIORNATO [{path.name}]: "
                f"{person['nome']} - {death.isoformat()}",
                flush=True
            )

    for path in modified_archives:
        save_archive(path)

    checked += len(batch)
    completed_ids.update(batch)
    save_state()
    print(
        f"Controllati: {checked}/{len(ids)}",
        flush=True
    )

    time.sleep(3)


# Resoconto finale

print("\n--- RESOCONTO FINALE ---")

for path in archives:
    print(f"{path.name}: {changes[path]} schede aggiornate")

print(f"Personaggi univoci aggiornati: {len(updated_ids)}")
print(f"Controlli duplicati evitati: {saved_requests}")
print(f"Personaggi controllati: {checked}/{len(ids)}")

if checked == len(ids):
    print("Controllo completo.")
else:
    print("Controllo parziale. Ripresa al prossimo aggiornamento.")
print(
    f"Avanzamento complessivo: "
    f"{len(completed_ids)}/{len(all_ids)}"
)

if completed_ids == all_ids:
    print("Ciclo completo. Prossimo controllo da zero.")
    completed_ids.clear()

save_state()
print("Esecuzione terminata.")

