// Shared choices for the family profile (Task 23).
// These mirror backend/src/project_nutrition/schemas/profile.py exactly:
// the API rejects anything outside these values, so the form offers only these.

export const ALLERGENS = [
  { value: 'nuts', label: 'Nuts' },
  { value: 'dairy', label: 'Dairy' },
  { value: 'gluten', label: 'Gluten' },
  { value: 'soy', label: 'Soy' },
  { value: 'egg', label: 'Egg' },
  { value: 'seafood', label: 'Seafood' },
  { value: 'sesame', label: 'Sesame' },
];

export const DIETS = [
  { value: 'vegetarian', label: 'Vegetarian' },
  { value: 'non_vegetarian', label: 'Non-vegetarian' },
  { value: 'eggetarian', label: 'Eggetarian' },
  { value: 'vegan', label: 'Vegan' },
];

export const REGIONS = [
  { value: 'north_indian', label: 'North Indian' },
  { value: 'south_indian', label: 'South Indian' },
];

export const GENDERS = [
  { value: 'female', label: 'Female' },
  { value: 'male', label: 'Male' },
  { value: 'other', label: 'Other' },
];

// Same limits as the backend schema.
export const MAX_MEMBERS = 12;
export const MAX_AGE = 110;
export const MAX_BUDGET_INR = 1_000_000;

// Letters, digits, spaces and . ' - only — the same safe set the API enforces,
// because labels are placed into model prompts (NFR-SEC-04).
export const SAFE_TEXT = /^[\w][\w .'\-]*$/;
