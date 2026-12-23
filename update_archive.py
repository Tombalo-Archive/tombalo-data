

import json
import time
import urllib.request
import urllib.parse
import urllib.error
from datetime import date
from pathlib import Path

API = "https://www.wikidata.org/w/api.php"

ARCHIVES = [
    Path("TombaloI.json"),
    Path("TombaloE.json"),
    Path("TombaloS.json"),
    Path("TombaloF.json")
]

HEADERS = {
    "User-Agent": (
        "TombaloArchive/0.5.2 "
        "(https://github.com/Tombalo-Archive/tombalo-data)"
    )
}


def save_archive(archive, data):
    data["ultimo_aggiornamento"] = date.today().isoformat()

    temporary = archive.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )
    temporary.replace(archive)


def get_entities(batch):
    params = {
        "action": "wbgetentities",
        "ids": "|".join(p["id"] for p in batch),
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

            error = result["error"]
            print(f"Errore API: {error}", flush=True)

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
            print(f"Attesa di {delay} secondi", flush=True)
            time.sleep(delay)

    return None


def update_archive(archive):
    if not archive.exists():
        print(f"Archivio non ancora disponibile: {archive}")
        return

    data = json.loads(
        archive.read_text(encoding="utf-8")
    )

    alive = [
        p for p in data["people"]
        if p.get("status") == "Vivo"
        and not p.get("data_morte")
    ]

    changes = 0

    print(f"\nArchivio: {archive}")
    print(f"Personaggi da controllare: {len(alive)}")

    for start in range(0, len(alive), 50):
        batch = alive[start:start + 50]
        entities = get_entities(batch)

        if entities is None:
            print(
                "Controllo parziale: servizio non disponibile. "
                "Aggiornamenti precedenti conservati.",
                flush=True
            )
            break

        batch_changes = 0

        for person in batch:
            entity = entities.get(person["id"], {})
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

                if value.get("precision", 0) < 11:
                    continue

                try:
                    death = date.fromisoformat(
                        value["time"].lstrip("+")[:10]
                    )

                    birth = date.fromisoformat(
                        person["data_nascita"]
                    )

                    if birth <= death <= date.today():
                        deaths.add(death.isoformat())

                except (ValueError, KeyError, TypeError):
                    continue

            if len(deaths) == 1:
                death_date = deaths.pop()

                person["status"] = "Morto"
                person["data_morte"] = death_date
                person["ultimo_controllo"] = (
                    date.today().isoformat()
                )
                person["stato_fonte"] = (
                    "Wikidata P570 con riferimenti"
                )

                changes += 1
                batch_changes += 1

                print(
                    f"AGGIORNATO: {person['nome']} - {death_date}",
                    flush=True
                )

        if batch_changes:
            save_archive(archive, data)
            print("Aggiornamenti salvati.", flush=True)

        print(
            f"Controllati: {start + len(batch)}/{len(alive)}",
            flush=True
        )

        time.sleep(3)

    print(f"Personaggi aggiornati: {changes}")


for archive in ARCHIVES:
    update_archive(archive)

print("Esecuzione terminata.")
