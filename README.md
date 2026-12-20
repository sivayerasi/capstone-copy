# Project Nutrition

Multi-agent web application that creates a 7-day Indian meal plan, a shopping list and recipes for a family.

## Structure

- `docs/`: `scope.md` and `requirements.md` for scope and requirements, `decisions/` for design decisions, `explorations/` for research, `architecture/` for the architecture document and diagrams.
- `backend/`: Python API and the three agents (Meal Planner, Ingredient, Recipe). Code is in `backend/src/project_nutrition/`.
- `frontend/`: React web application (Vite).
- `infra/`: AWS infrastructure (AWS SAM). `template.yaml` has the DynamoDB tables only for now. Nothing is deployed.
- `scripts/`: helper scripts. `build_price_reference.py` and `build_allergen_lexicon.py` rebuild the two data files.

## Run the tests (backend)

```
cd backend
uv venv .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/python -m pytest
```

## Run the website locally (frontend)

```
cd frontend
npm install
npm run dev      # development server
npm run build    # production build into dist/
```

## Settings

Copy `.env.example` to `.env`. Do not put keys in it. Use an AWS SSO profile or an IAM role.

## Safety

Plans are general meal suggestions, not medical advice. The data files for prices and allergens are drafts and have not been reviewed by a dietitian or allergist.

See `docs/scope.md` and `docs/requirements.md`.
