# Changelog
## 0.1.0
- First version (task 458). Allow-listed sensors, zone name only (no coordinates), 15-minute samples, 90 days kept.
- One token per person; a token reads only its own person; people not in `enabled_people` get 403. Every read is logged in the `audit` table.
