#!/usr/bin/env bash
# Downloads the raw England & Wales inputs into $1 (default ./raw). About 2 GB.
set -euo pipefail
RAW=${1:-raw}; mkdir -p "$RAW/msoa"; cd "$RAW"
ARC=https://services1.arcgis.com/ESMARspQHYMw9BZ9/ArcGIS/rest/services
curl -sS -o msoa_names.csv https://houseofcommonslibrary.github.io/msoanames/MSOA-Names-Latest2.csv
for o in 0 1000 2000 3000 4000 5000 6000 7000; do
  curl -sS -o msoa/p$o.geojson "$ARC/MSOA_2021_EW_BFE_V8_RUC/FeatureServer/3/query?where=1%3D1&outFields=MSOA21CD&outSR=4326&maxAllowableOffset=0.0001&geometryPrecision=5&resultOffset=$o&resultRecordCount=1000&orderByFields=MSOA21CD&f=geojson"
done
curl -sS -L -o pop.xlsx "https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/populationandmigration/populationestimates/datasets/middlesuperoutputareamidyearpopulationestimates/mid2025includingrevisedmid2022tomid2024dec2026/sapemsoasyoa20222025.xlsx"
curl -sS -o police.zip https://policeuk-data.s3.amazonaws.com/archive/2026-10.zip
for y in 2025 2026; do curl -sS -o pp-$y.csv https://price-paid-data.publicdata.landregistry.gov.uk/pp-$y.csv; done
echo "Now run: python3 data/postcodes_uk.py, the LSOA->MSOA lookup, data/crime_uk.py, then data/build_uk.py $RAW"
