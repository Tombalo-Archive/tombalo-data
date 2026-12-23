
import json
import time
import urllib.request
import urllib.parse
from datetime import date
from pathlib import Path

ARCHIVE = Path("TombaloA.json")
API = "https://www.wikidata.org/w/api.php"

data = json.loads(ARCHIVE.read_text(encoding="utf-8"))
people = data["people"]

alive = [
    p for p in people
    if p.get("status") == "Vivo"
    and not p.get("data_morte")
]

changes = 0

print(f"Personaggi da controllare: {len(alive)}")

for start in range(0, len(alive), 50):
    batch = alive[start:start + 50]

    params = {
        "action": "wbgetentities",
        "ids": "|".join(p["id"] for p in batch),
        "props": "claims",
        "format": "json",
        "maxlag": 5
    }

    url = API + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "TombaloArchive/0.5 "
                "(https://github.com/Tombalo-Archive/tombalo-data)"
            )
        }
    )

    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                result = json.load(response)

            if "error" in result:
                raise RuntimeError(result["error"])

            entities = result["entities"]
            break

        except Exception as error:
            print(f"Tentativo {attempt + 1}: {error}")
            if attempt == 2:
                raise
            time.sleep(15 * (attempt + 1))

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
            person["ultimo_controllo"] = date.today().isoformat()
            person["stato_fonte"] = "Wikidata P570 con riferimenti"

            changes += 1
            print(f"AGGIORNATO: {person['nome']} - {death_date}")

    print(f"Controllati: {start + len(batch)}/{len(alive)}")
    time.sleep(2)

if changes:
    data["ultimo_aggiornamento"] = date.today().isoformat()

    temporary = ARCHIVE.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )
    temporary.replace(ARCHIVE)

print(f"Personaggi aggiornati: {changes}")
print("Controllo terminato.")
