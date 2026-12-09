Read-only access to the **Mapping Violence** dataset: criminal cases of interpersonal violence in early modern Italy (c. 1500–1700), with the people, weapons, places and dates recorded for each case.

### Record status

All records are included, whatever their stage of review. Each crime has a `status`: `triage`, `assigned`, `needs_review` or `done`. Use `?status=done` to restrict any crime endpoint (including aggregates) to reviewed records.

### Formats

Add `?format=json` (default), `csv` or `geojson` to `/api/v1/crimes/`.

- **JSON** is paginated (100 per page, `page_size` up to 1000). `page_size=all` returns every matching record as a plain list.
- **CSV** is always the full filtered set, one row per crime. Victims, perpetrators, weapons, witnesses and image URLs are joined with `"; "`, with matching `*_ids` columns in the same order.
- **GeoJSON** is the full filtered set, one point per crime. Crimes without coordinates are left out and counted in `skipped_no_coordinates`. When a place has no coordinates of its own, the city's are used and `location.precision` is `"city"`.

`/api/v1/crimes/aggregate/?group_by=year,weapon_category` returns counts with the same filters, as JSON or CSV.

### Counting caveat

A crime can have several weapons and several victims or perpetrators. When grouping by `weapon_category`, `weapon_subcategory`, `victim_gender` or `perpetrator_gender`, a crime is counted once for each distinct value it has, so group totals can be larger than the number of crimes.

### Data gaps

Many records are incomplete: a large share have a blank `crime` description or no recorded weapon. Blanks come back as `null` and are never dropped, so a `null` group in an aggregate is real data.

### License & citation

**Data license: to be determined before public launch.** Citation metadata for the project is in [`CITATION.cff`](https://github.com/chnm/mv-django/blob/main/CITATION.cff).

### Examples

```bash
curl "https://earlymodernviolence.org/api/v1/crimes/?status=done&page_size=10"
```

```python
import pandas as pd

crimes = pd.read_csv("https://earlymodernviolence.org/api/v1/crimes/?format=csv")
```

```r
crimes <- read.csv("https://earlymodernviolence.org/api/v1/crimes/?format=csv")
```
