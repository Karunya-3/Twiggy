# Twiggy Genie — Dataset Import Report

- **Generated At (UTC):** `2026-12-22T10:25:02.975952+00:00`
- **Database Status:** `connected`
- **Execution Time:** `9.194s`

## 1. Execution Command

```powershell
cd backend
python -m app.data.import_dataset
```

## 2. Record Counts

| Collection | Validated Source Count | Actual MongoDB Count | Upserted | Matched |
| :--- | ---: | ---: | ---: | ---: |
| `restaurants` | 120 | 120 | 120 | 0 |
| `dishes` | 3000 | 3000 | 3000 | 0 |
| `intents` | 40 | 40 | 40 | 0 |

## 3. Data Integrity & Quality Summary

- **Validation Passed (`is_valid`):** `True`
- **Invalid Records (blocking errors):** `0`
- **Duplicate Restaurant IDs:** `0`
- **Duplicate Dish IDs:** `0`
- **Duplicate Intent IDs:** `0`
- **Missing Fields (restaurants / dishes):** `0` / `0`
- **Unresolved Restaurant References:** `0`

### Allergen Metadata Quality

- **Known Allergens (`allergen_status = 'known_allergens'`):** `2125`
- **Unknown / Empty Allergen List (`allergen_status = 'unknown'`):** `875` (preserved as unknown; never assumed safe)

### Validation Warnings

- **spice_level_outside_documented_range_1_to_5**: count = `430`
- **dishes_with_unknown_or_empty_allergen_list**: count = `875`
