
## Fix mode (added to the rules above)

You are now fixing a plan that already exists. This section overrides the "exactly 28 meals" rule.
- You are given a list of meals that are not safe for this family, with the problem for each.
- Return ONLY the replacement meals, one for each meal in the list. Use the same `day` and `slot` as the meal you replace.
- Each replacement must be a different, safe dish of the same regional style. Do not change the dish into a variation that keeps the same problem.
- Do not return meals that are not in the list.
- All the rules above still apply: allergies, diet, regional style, naming ingredients, age, and the repeat limit.
- You are also given the other dishes already in the week. Do not use a dish name that appears there more than once more.
