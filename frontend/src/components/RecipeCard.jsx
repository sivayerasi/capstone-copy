// One recipe as an expandable card (Task 25, FR-REC-01 to FR-REC-06):
// ingredients with amounts for the whole family, numbered steps, times,
// servings and tips.
export function RecipeCard({ recipe, open = true, onToggle }) {
  return (
    <div className={`recipe-card ${open ? 'open' : ''}`}>
      <button type="button" className="recipe-head" onClick={onToggle} aria-expanded={open}>
        <span>
          <strong>{recipe.dish_name}</strong>
          <span className="recipe-meta">
            Prep {recipe.prep_min} min · Cook {recipe.cook_min} min · Serves {recipe.servings}
          </span>
        </span>
        <span className="chev" aria-hidden="true">{open ? '▾' : '▸'}</span>
      </button>

      {open && (
        <div className="recipe-body">
          <div className="recipe-cols">
            <div>
              <h3>Ingredients</h3>
              <ul className="recipe-ingredients">
                {recipe.ingredients.map((ing) => (
                  <li key={ing.name}>
                    {ing.name} — {formatQty(ing.quantity, ing.unit)}
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <h3>Steps</h3>
              <ol className="recipe-steps">
                {recipe.steps.map((step, i) => <li key={i}>{step}</li>)}
              </ol>
            </div>
          </div>
          {recipe.tips?.length > 0 && (
            <div className="recipe-tips">
              <h3>Tips</h3>
              <ul>{recipe.tips.map((tip, i) => <li key={i}>{tip}</li>)}</ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function formatQty(quantity, unit) {
  const n = Number(quantity);
  const rounded = n >= 10 ? Math.round(n) : Math.round(n * 10) / 10;
  const unitLabel = { kg: 'kg', gram: 'g', litre: 'L', ml: 'ml', piece: 'pc', bunch: 'bunch', dozen: 'dozen' }[unit] ?? unit;
  return `${rounded} ${unitLabel}`;
}
