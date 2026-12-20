# Project Nutrition: Project Scope Document

## Document Information

| Field | Details |
|---|---|
| Project name | Project Nutrition |
| Domain | Nutrition and meal planning |
| Version | v1 (first review draft) |
| Author / Developer | Siva Mohan Yerasi |
| Project type | Capstone project |
| Deadline | End of December |
| First review date | To be filled in |

---

## 1. Introduction

### 1.1 Problem Statement
Families struggle every day to decide what to cook for breakfast, lunch, dinner and snacks. The problem is harder when a family member has a food allergy, follows a specific diet, or the household has a fixed budget. Planning the meals, buying the right ingredients and preparing each dish takes time and effort.

### 1.2 Purpose
Project Nutrition is a multi-agent web application that removes this daily effort. A family enters their details. The system produces a 7-day meal plan, a shopping list and cooking instructions, all matched to the family's allergies, diet, region and budget.

### 1.3 Objectives
1. Generate a weekly Indian meal plan (breakfast, lunch, dinner, snacks) suited to the family.
2. Give a shopping list the family can use directly to buy ingredients.
3. Give clear cooking instructions for every dish in the plan.
4. Respect allergies, dietary preference, regional style and budget.
5. Let users log in and keep their saved plans.
6. Deliver a working web application by the end of December.

### 1.4 Target Users
- Indian families who plan and cook meals at home.
- Families with members who have food allergies or follow a specific diet.
- The person who plans meals and shops (usually one household member).

### 1.5 Team
- Siva Mohan Yerasi (sole developer).

---

## 2. System Overview

The system has three agents that run in sequence.

**Flow:** Family profile → Meal Planner Agent → Ingredient Agent → Recipe Agent → Web UI

| Agent | Input | Output |
|---|---|---|
| Meal Planner Agent | Family profile | 7-day plan with four meals per day |
| Ingredient Agent | Weekly plan | Combined shopping list with quantities and estimated cost |
| Recipe Agent | A dish and its ingredients | Step-by-step cooking instructions |

---

## 3. In Scope

### 3.1 User Accounts
- Sign up, log in and log out with email and password.
- Each user has their own saved family profiles and meal plans.
- Passwords stored hashed, never in plain text.

### 3.2 User Input
- Number of family members.
- For each family member: name or label, age, gender, allergies.
- Dietary preference (see 3.4).
- Regional style (see 3.5).
- Weekly budget in INR.

### 3.3 Allergies and Age Groups
- Allergies: nuts, dairy, gluten, soy, egg, seafood, sesame.
- Child and elderly nutrition (portion size and softness based on the member's age).

Allergies are hard constraints. No dish in the plan may contain an allergen declared for a member who eats it. Health conditions are not supported in v1 (see section 4.1).

### 3.4 Dietary Preferences
- Vegetarian
- Non-vegetarian
- Eggetarian
- Vegan

### 3.5 Regional Style
- North Indian
- South Indian

The user picks one. The Meal Planner and Recipe Agents use it to choose dishes and cooking styles.

### 3.6 Agent 1: Meal Planner Agent
- Input: the family profile from 3.2.
- Output: a 7-day plan with four meals per day.
- Each dish must be compatible with every member's allergies, the diet type and the chosen region.
- Dishes should vary across the week.
- The plan must stay within the weekly budget, or the system warns the user.

### 3.7 Agent 2: Ingredient Agent
- Input: the weekly plan.
- Output: one combined shopping list for the week.
- Quantities scale to family size.
- Items are grouped by category (vegetables, grains and pulses, dairy, spices, oils, others).
- Each item has an approximate price, and the list shows a total estimated cost.

### 3.8 Agent 3: Recipe Agent
- Input: a dish and its ingredients.
- Output: numbered steps, preparation time, cooking time and serving size.
- General cooking tips where relevant.

### 3.9 Web Application
- Login and sign-up pages.
- Family profile input form.
- Progress indicator while the plan generates.
- Weekly plan view (7 days by 4 meals).
- Shopping list view.
- Recipe view for each dish.
- List of the user's saved plans.
- Swap a single meal.
- Regenerate a single day.
- Lock meals the user likes, then regenerate the rest.
- Whole-plan regeneration.
- Download or print the plan and shopping list.
- Medical disclaimer visible in the app.
- Works on desktop and mobile browsers.

### 3.10 Data and Storage
- A managed AWS database stores users, family profiles and saved plans.
- The application reaches AWS services through IAM roles. Any other secrets are kept in AWS Secrets Manager, never in code.

### 3.11 Safety Checks
- A rule-based validation step runs after generation and rejects or flags any dish that conflicts with a member's allergy or diet type.
- Agents exchange structured JSON, which is validated at each step.

---

## 4. Out of Scope for v1

| Item | Reason |
|---|---|
| Available kitchen equipment | Planned for a later version |
| Cuisines other than Indian | Keeps rules and recipes manageable |
| Regions other than North and South Indian | Can be added after v1 |
| Grocery ordering or delivery integration | Needs external partners |
| Live grocery prices | Prices are approximate |
| Calorie or health tracking over time | Separate product area |
| Native mobile app | Web app only |
| Social login (Google and others), password-reset email | Basic email and password login is enough for v1 |
| Medical diagnosis or treatment advice | The app is not a medical product |
| Health condition based meal planning (diabetes, hypertension and others) | Needs medical rule sets and expert review. Moved to future scope (section 4.1) |

### 4.1 Future Scope

Health conditions are planned for a later version. Each needs its own rule set (foods to avoid, foods to prefer, limits on salt, sugar or fat), ideally reviewed by a dietitian.

- Diabetes
- Hypertension
- High cholesterol
- Thyroid
- Weight management and underweight
- Anemia
- Heart disease
- PCOS/PCOD
- Gastric issues (acidity, GERD, ulcers)
- Lactose intolerance
- Kidney disease
- Uric acid/gout
- Fatty liver
- Pregnancy and lactation
- Celiac disease

Other future items: available kitchen equipment, more regions, more cuisines.

---

## 5. Assumptions
- The user enters accurate health information.
- The organization's AWS account is available, with Amazon Bedrock access enabled for Claude Sonnet and Claude Haiku in the us-east-1 region.
- All services come from AWS. No other LLM provider is used.
- Prices are approximate Indian averages, not live market data.
- The developer has internet access and a development machine.

## 6. Constraints
- Deadline: end of December, with the last one to two weeks kept as buffer.
- One developer, so the schedule is tight.
- Free or low-cost services are preferred, so AWS usage must stay within the available budget or credits.
- LLM output can be inconsistent, so validation is required.

---

## 7. Proposed Technology (AWS-based, service choices to be confirmed during design)

| Layer | Proposed AWS service | Purpose |
|---|---|---|
| LLM | Amazon Bedrock in us-east-1 with Anthropic Claude Sonnet and Claude Haiku | Powers the three agents |
| Agent orchestration | Strands Agents SDK, or Amazon Bedrock Agents | Runs the Meal Planner, Ingredient and Recipe agents in sequence |
| Backend API | Amazon API Gateway with AWS Lambda (Python) | Receives requests and runs the agents |
| Login and user accounts | Amazon Cognito | Sign-up, login and logout |
| Database | Amazon DynamoDB | Users, family profiles and saved plans |
| Frontend hosting | AWS Amplify, or Amazon S3 with CloudFront | Serves the web application |
| Secrets and access | IAM roles and AWS Secrets Manager | Access control without keys in code |
| Monitoring | Amazon CloudWatch | Logs and error tracking |

Open design choices: how the agents are built and which model each agent uses (see the agent design discussion), and React or a simpler frontend.

---

## 8. Timeline and Build Order

| Phase | Work |
|---|---|
| 1 | Finalize requirements, choose the AWS services, set up the AWS account, Bedrock model access and the project |
| 2 | Meal Planner Agent with the family profile input and rule checks |
| 3 | Ingredient Agent and Recipe Agent, connected to the Meal Planner |
| 4 | Backend API and database |
| 5 | Login and saved plans |
| 6 | Web UI, print and download |
| 7 | Testing and health-rule validation |
| 8 | Documentation, report and demo preparation |

Exact dates per phase: to be filled in after the review date is known.

---

## 9. Risks and Mitigation

| Risk | Mitigation |
|---|---|
| The LLM suggests a dish with a declared allergen or one that breaks the diet type | Rule-based validation and a medical disclaimer |
| Agents return inconsistent formats | Structured JSON with schema validation |
| Estimated costs are inaccurate | Use a price reference table and label costs as estimates |
| Generation takes too long | Progress indicator, limit output size, cache results |
| One developer with login, four diets, two regions, allergen checks and meal editing | Follow the build order above, and cut the least-needed feature first if time runs short |
| AWS costs exceed the available budget | Set an AWS budget alert, limit output size, cache results and use a lower-cost Bedrock model where quality allows |
| Bedrock model access or quotas in us-east-1 are limited | Confirm Claude Sonnet and Haiku access and quotas in phase 1 |
| Scope grows | Keep the out-of-scope list fixed for v1 |

---

## 10. Deliverables
1. Working web application with three agents and login.
2. Source code in a repository.
3. Project documentation (requirements, design, user guide).
4. Test results using sample families.
5. Final report and demo.

## 11. Success Criteria
- A registered user can log in, enter a family of 4 with one nut-allergic member, choose vegetarian and South Indian, set a budget, and receive a complete 7-day plan, shopping list and recipes.
- No dish in the plan conflicts with the entered allergies or diet type.
- Dishes match the chosen regional style.
- The user can swap a meal, regenerate a day, lock meals and regenerate the rest, and only the affected recipes and shopping items change.
- The estimated cost is within the budget, or the user sees a warning.
- Shopping quantities match the plan and the family size.
- Saved plans appear again after the user logs back in.

---

## 12. Disclaimer
Project Nutrition gives general meal suggestions only. It is not medical advice. Users with health conditions should consult a doctor or dietitian.
