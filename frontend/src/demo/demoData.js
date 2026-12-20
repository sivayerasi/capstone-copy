// Demo data for development without a deployed backend.
//
// When the API is unreachable (nothing deployed yet), the pages fall back to
// this sample content — the same shapes the real API returns, using the
// sample families from backend/tests/fixtures/families.json. Every page
// shows a clear "demo data" notice while it is active.
//
// After `sam deploy` this module goes quiet on its own: the real API answers
// first, and the demo is never consulted.

export const DEMO_PROFILE_ID = 'demo-profile-1';
export const DEMO_PLAN_ID = 'demo-plan-1';

export function isNetworkError(err) {
  return err?.code === 'network_error' || err?.status === 0;
}

export function demoProfile() {
  return {
    profile_id: DEMO_PROFILE_ID,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    profile: {
      name: 'Spike family (demo)',
      members: [
        { label: 'Father', age: 42, gender: 'male', allergies: [] },
        { label: 'Mother', age: 38, gender: 'female', allergies: ['nuts'] },
        { label: 'Child', age: 9, gender: 'female', allergies: [] },
        { label: 'Grandmother', age: 70, gender: 'female', allergies: [] },
      ],
      diet: 'vegetarian',
      region: 'south_indian',
      weekly_budget_inr: 4000,
    },
  };
}

const BREAKFASTS = ['Idli with coconut chutney', 'Vegetable upma', 'Rava pongal', 'Poha with peanuts free seasoning', 'Rice flour dosa', 'Semiya kichadi', 'Ragi dosa'];
const LUNCHES = ['Sambar rice with beans poriyal', 'Lemon rice with papad', 'Curd rice with pickle', 'Bisi bele bath', 'Tomato rice with onion raita', 'Tamarind rice with stir fried cabbage', 'Ven pongal with chutney'];
const SNACKS = ['Banana and boiled peanuts', 'Sundal (chickpea snack)', 'Cucumber slices with spiced buttermilk', 'Roasted makhana', 'Fruit bowl with palm sugar', 'Steamed sweet corn', 'Rava kesari (small portion)'];
const DINNERS = ['Phulka with mixed vegetable curry', 'Rice with mor kuzhambu', 'Chapati with paneer bhurji (nut free)', 'Vegetable khichdi with kadhi', 'Dosa with potato masala', 'Rasam rice with beans poriyal', 'Curd rice with stir fried greens'];

const meals = [];
for (let day = 1; day <= 7; day += 1) {
  const push = (slot, name, cost, note = '') => meals.push({
    day, slot, name,
    key_ingredients: ['rice', 'toor dal', 'vegetables'].slice(0, 2 + (day % 2)),
    est_cost_inr: cost,
    serving_note: note,
    locked: day === 1 && slot === 'breakfast',
  });
  push('breakfast', BREAKFASTS[day - 1], 95 + (day % 3) * 10, day === 1 ? 'Mash and serve soft for the grandmother' : '');
  push('lunch', LUNCHES[day - 1], 210 + (day % 4) * 15);
  push('snack', SNACKS[day - 1], 45 + (day % 3) * 5, day === 3 ? 'Small portions for the child' : '');
  push('dinner', DINNERS[day - 1], 165 + (day % 5) * 12);
}

const shoppingItems = [
  ['Rice (sona masoori)', 5, 'kg', 'grains_pulses', 380, true],
  ['Toor dal', 1.5, 'kg', 'grains_pulses', 210, true],
  ['Rava (semolina)', 0.5, 'kg', 'grains_pulses', 45, true],
  ['Vermicelli (semiya)', 0.4, 'kg', 'grains_pulses', 52, true],
  ['Ragi flour', 0.5, 'kg', 'grains_pulses', 60, true],
  ['Rice flour', 1, 'kg', 'grains_pulses', 85, true],
  ['Wheat flour (atta)', 2, 'kg', 'grains_pulses', 120, true],
  ['Onion', 2, 'kg', 'vegetables', 70, true],
  ['Tomato', 2, 'kg', 'vegetables', 80, true],
  ['Mixed vegetables (beans, carrot, cabbage)', 3, 'kg', 'vegetables', 210, true],
  ['Bottle gourd', 1, 'kg', 'vegetables', 45, true],
  ['Cucumber', 0.5, 'kg', 'vegetables', 25, true],
  ['Banana', 1, 'dozen', 'vegetables', 70, true],
  ['Lemon', 6, 'piece', 'vegetables', 24, true],
  ['Curd', 2, 'litre', 'dairy', 140, true],
  ['Milk', 3, 'litre', 'dairy', 180, true],
  ['Paneer', 0.4, 'kg', 'dairy', 160, true],
  ['Ghee', 0.25, 'kg', 'dairy', 145, true],
  ['Butter milk', 1, 'litre', 'dairy', 35, true],
  ['Sambar powder', 0.2, 'kg', 'spices', 68, true],
  ['Rasam powder', 0.15, 'kg', 'spices', 52, true],
  ['Mustard seeds', 0.1, 'kg', 'spices', 20, true],
  ['Turmeric powder', 0.1, 'kg', 'spices', 25, true],
  ['Dried red chillies', 0.1, 'kg', 'spices', 32, true],
  ['Black pepper', 0.05, 'kg', 'spices', 40, false],
  ['Asafoetida', 0.02, 'kg', 'spices', 30, true],
  ['Groundnut oil', 2, 'litre', 'oils', 320, true],
  ['Sesame oil', 0.5, 'litre', 'oils', 130, true],
  ['Coconut', 2, 'piece', 'others', 60, true],
  ['Papad', 1, 'bunch', 'others', 55, true],
  ['Palm sugar (jaggery)', 0.5, 'kg', 'others', 65, true],
  ['Makhana (fox nuts)', 0.2, 'kg', 'others', 110, true],
].map(([name, quantity, unit, category, price_inr, price_known]) => ({
  name, quantity, unit, category, price_inr, price_known,
}));

const totalInr = Math.round(shoppingItems.reduce((sum, i) => sum + i.price_inr, 0));

const recipes = [
  {
    dish_name: 'Sambar rice with beans poriyal',
    ingredients: [
      { name: 'Rice (sona masoori)', quantity: 1.2, unit: 'kg' },
      { name: 'Toor dal', quantity: 0.5, unit: 'kg' },
      { name: 'Mixed vegetables (beans, carrot, cabbage)', quantity: 1, unit: 'kg' },
      { name: 'Sambar powder', quantity: 60, unit: 'gram' },
      { name: 'Tamarind', quantity: 40, unit: 'gram' },
      { name: 'Groundnut oil', quantity: 60, unit: 'ml' },
    ],
    steps: [
      'Wash the rice and toor dal. Pressure-cook them together with a little turmeric until soft.',
      'Soak the tamarind in warm water and squeeze out the pulp.',
      'Cook the mixed vegetables in the tamarind pulp with sambar powder and salt.',
      'Mash the cooked dal, add it to the vegetables and simmer for ten minutes.',
      'Fold the sambar through the hot rice with a spoon of ghee.',
      'For the poriyal, stir-fry finely chopped beans and carrot with mustard seeds and coconut.',
    ],
    prep_min: 15,
    cook_min: 40,
    servings: 4,
    tips: ['No nuts are used anywhere in this recipe, so it is safe for the mother.',
           'Keep the sambar slightly thin; it mixes into the rice more evenly.'],
  },
  {
    dish_name: 'Idli with coconut chutney',
    ingredients: [
      { name: 'Rice (sona masoori)', quantity: 0.8, unit: 'kg' },
      { name: 'Rice flour', quantity: 0.2, unit: 'kg' },
      { name: 'Coconut', quantity: 1, unit: 'piece' },
      { name: 'Curd', quantity: 0.3, unit: 'litre' },
    ],
    steps: [
      'Grind the soaked rice and flour into a smooth batter and let it rest overnight.',
      'Pour the batter into greased idli plates and steam for twelve minutes.',
      'Grind the coconut with roasted gram, green chilli and salt for the chutney.',
      'Serve the idlis hot with chutney and a little sambar.',
    ],
    prep_min: 20,
    cook_min: 15,
    servings: 4,
    tips: ['Skip the cashew garnish that some recipes suggest — nuts are out.'],
  },
  {
    dish_name: 'Vegetable khichdi with kadhi',
    ingredients: [
      { name: 'Rice (sona masoori)', quantity: 0.7, unit: 'kg' },
      { name: 'Toor dal', quantity: 0.3, unit: 'kg' },
      { name: 'Mixed vegetables (beans, carrot, cabbage)', quantity: 0.6, unit: 'kg' },
      { name: 'Curd', quantity: 0.5, unit: 'litre' },
      { name: 'Turmeric powder', quantity: 8, unit: 'gram' },
    ],
    steps: [
      'Cook the rice and dal with turmeric and twice the water until very soft.',
      'Add the chopped vegetables for the last ten minutes of cooking.',
      'Whisk the curd with gram flour and simmer it into a thin kadhi with curry leaves.',
      'Serve the khichdi soft, with a spoon of ghee on top — easiest for the grandmother.',
    ],
    prep_min: 10,
    cook_min: 35,
    servings: 4,
    tips: [],
  },
];

export function demoPlan() {
  return {
    plan_id: DEMO_PLAN_ID,
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    job_id: 'demo-job',
    complete: true,
    profile: demoProfile().profile,
    plan: {
      meals,
      notices: [
        'Demo data: this plan is a sample, not a real generated plan.',
        'Peanut chutney on day 4 was replaced with coconut chutney because of the nut allergy.',
      ],
    },
    shopping_list: {
      items: shoppingItems,
      total_inr: totalInr,
      is_estimate: true,
      estimate_label: 'Estimated cost. Actual prices vary by shop, city and season.',
      budget_warning: false,
    },
    recipes,
    ingredients: [],
  };
}

export function demoPlanSummary() {
  const plan = demoPlan();
  return {
    plan_id: plan.plan_id,
    created_at: plan.created_at,
    updated_at: plan.updated_at,
    family_name: plan.profile.name,
    complete: true,
    total_inr: plan.shopping_list.total_inr,
    meals: plan.plan.meals.length,
  };
}
