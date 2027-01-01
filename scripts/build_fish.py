"""data/fish/: where common fish species live, for the viewer's Fish populations layer (lib/fish.js), from AquaMaps.

    python build_fish.py <repo> <am.db>          (needs numpy; about a minute)

<am.db>: the AquaMaps database of October 2019 as packed for the R package aquamapsdata, https://archive.org/download/aquamapsdb/am.db.bz2
(1.2 GB, about 10 GB unpacked; SQLite). Terms: CC BY-NC 3.0, non-commercial, with credit and a link back to each species' source page:
https://www.aquamaps.org/main/TermsConditions.php. Kaschner, K., et al. (2019, October). AquaMaps: Predicted range maps for aquatic species.

AquaMaps predicts, per half-degree square, how suitable the sea is for a species (depth, temperature, salinity, ice and so on, within the
area it is known from): 0.01 to 1, its "relative probability of occurrence". That is not a count of fish, and seasons are not shown.
Output: index.json, the list of species; <key>.bin.gz (format: see viewer_data.py): i cell numbers as differences, p the value
times 100; cell = row * 720 + column, row 0 at 90 S, column 0 at 180 W. Set FISHV in lib/fish.js after a new run.
"""
import json, os, sqlite3, sys
import numpy as np
from viewer_data import pack

# file name, common name, genus, species, AquaMaps SpeciesID, group
SPECIES = [
    ("halibut_atlantic", "Atlantic halibut", "Hippoglossus", "hippoglossus", "Fis-23548", "Halibut"),
    ("halibut_pacific", "Pacific halibut", "Hippoglossus", "stenolepis", "Fis-29418", "Halibut"),
    ("salmon_atlantic", "Atlantic salmon", "Salmo", "salar", "Fis-29501", "Atlantic salmon"),
    ("salmon_chinook", "Chinook (king) salmon", "Oncorhynchus", "tshawytscha", "Fis-22921", "Pacific salmon"),
    ("salmon_sockeye", "Sockeye (red) salmon", "Oncorhynchus", "nerka", "Fis-22920", "Pacific salmon"),
    ("salmon_coho", "Coho (silver) salmon", "Oncorhynchus", "kisutch", "Fis-22917", "Pacific salmon"),
    ("salmon_pink", "Pink salmon", "Oncorhynchus", "gorbuscha", "Fis-22915", "Pacific salmon"),
    ("salmon_chum", "Chum salmon", "Oncorhynchus", "keta", "Fis-22916", "Pacific salmon"),
    ("tuna_bluefin_atlantic", "Atlantic bluefin tuna", "Thunnus", "thynnus", "Fis-49220", "Tunas"),
    ("tuna_bluefin_pacific", "Pacific bluefin tuna", "Thunnus", "orientalis", "Fis-123736", "Tunas"),
    ("tuna_bluefin_southern", "Southern bluefin tuna", "Thunnus", "maccoyii", "Fis-22835", "Tunas"),
    ("tuna_yellowfin", "Yellowfin tuna", "Thunnus", "albacares", "Fis-22833", "Tunas"),
    ("tuna_bigeye", "Bigeye tuna", "Thunnus", "obesus", "Fis-22836", "Tunas"),
    ("tuna_albacore", "Albacore", "Thunnus", "alalunga", "Fis-22832", "Tunas"),
    ("tuna_skipjack", "Skipjack tuna", "Katsuwonus", "pelamis", "Fis-22777", "Tunas"),
    ("cod_atlantic", "Atlantic cod", "Gadus", "morhua", "Fis-29394", "Other common fish"),
    ("pollock_alaska", "Alaska pollock", "Gadus", "chalcogrammus", "Fis-1918", "Other common fish"),
    ("herring_atlantic", "Atlantic herring", "Clupea", "harengus", "Fis-29344", "Other common fish"),
    ("mackerel_atlantic", "Atlantic mackerel", "Scomber", "scombrus", "Fis-29508", "Other common fish"),
    ("anchoveta", "Peruvian anchoveta", "Engraulis", "ringens", "Fis-29372", "Other common fish"),
    ("swordfish", "Swordfish", "Xiphias", "gladius", "Fis-29576", "Other common fish"),
]


def main(repo, db):
    out = os.path.join(repo, "data", "fish"); os.makedirs(out, exist_ok=True)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True); q = ",".join("?" * len(SPECIES)); ids = [s[4] for s in SPECIES]
    names = {i: (g, s) for i, g, s in con.execute(f"select SpeciesID, Genus, Species from speciesoccursum_r where SpeciesID in ({q})", ids)}
    for s in SPECIES:   # the ID must be the species it is meant to be (the pollock was moved from Theragra to Gadus)
        assert s[4] in names and names[s[4]][1] == s[3], (s, names.get(s[4]))
    where = {c: (la, lo) for c, la, lo in con.execute("select CsquareCode, CenterLat, CenterLong from hcaf_r")}
    cells = {i: {} for i in ids}
    for i, c, p in con.execute(f"select SpeciesID, CsquareCode, Probability from hcaf_species_native where SpeciesID in ({q})", ids):
        la, lo = where[c]; cells[i][round((la + 89.75) * 2) * 720 + round((lo + 179.75) * 2)] = p
    index = []
    for key, name, genus, sp, i, group in SPECIES:
        k = np.array(sorted(cells[i])); p = np.array([cells[i][c] for c in k]); assert len(k) > 50 and 0 < p.min() and p.max() <= 1, (key, len(k))
        b = pack({"i": np.diff(k, prepend=0), "p": np.maximum(1, np.round(p * 100))}); open(os.path.join(out, key + ".bin.gz"), "wb").write(b)
        index.append({"k": key, "name": name, "sci": f"{genus} {sp}", "id": i, "group": group}); print(f"{key:24s} {len(k):7,d} squares {len(b):8,d} bytes  in the database as {' '.join(names[i])}")
    json.dump(index, open(os.path.join(out, "index.json"), "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main(*sys.argv[1:])
