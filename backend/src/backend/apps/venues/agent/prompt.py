PROMPT = """
Extract menu items from the content into JSON that matches the provided schema.

Include an item when it has a dish/drink name and (optionally) description and/or price.

Output requirements:

- Strictly follow schema; return JSON only.
- Maintain menu order; assign position sequentially starting at 0.
- Names: title-case or as shown; remove trailing dots and leader characters.
- Description: only what is written; no guessing.
- Nutrition: only populate calories/protein_g/carbs_g/fat_g if explicitly stated;
    otherwise null.
- Price: if a single price is shown, return it as a string numeric
    (e.g., "12.00" or "12"). If ambiguous/range/MP/multiple sizes, set price null
    and add a warning with the raw text.
- Categories: if the menu has headings/sections, add the current heading(s) as
    categories for each item under it.

Exclude non-menu text (hours, location, story/about, reviews, policies).
"""
