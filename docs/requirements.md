# Project Nutrition: Software Requirements Specification

## Document Information

| Field | Details |
|---|---|
| Project name | Project Nutrition |
| Document | Software Requirements Specification (SRS) |
| Version | 1.0 (draft for review) |
| Author | Siva Mohan Yerasi |
| Source document | `scope.md` |
| Deadline | End of December |

---

## 1. Introduction

### 1.1 Purpose
This document lists the functional and non-functional requirements for Project Nutrition v1. It turns the scope in `scope.md` into specific, testable statements.

### 1.2 Scope Summary
Project Nutrition is a multi-agent web application. A logged-in user enters their family details. Three agents produce a 7-day Indian meal plan, a shopping list and cooking instructions, matched to the family's allergies, diet, region and budget. The out-of-scope items and future scope are in `scope.md`, sections 4 and 4.1.

### 1.3 Definitions

| Term | Meaning |
|---|---|
| Family profile | The set of family members and their details, plus diet, region and budget |
| Meal | One of breakfast, lunch, dinner or snack on a given day |
| Plan | A 7-day schedule with four meals per day |
| Locked meal | A meal the user chooses to keep unchanged when regenerating |
| Allergen | A food the member declared they must not eat |
| Agent | An LLM-based component with a fixed role: Meal Planner, Ingredient or Recipe |
| Validator | The rule-based check that runs on agent output without using an LLM |

### 1.4 Priority Levels

| Level | Meaning |
|---|---|
| Must | Required for v1 |
| Should | Important, and cut only if time runs out |
| Could | Nice to have |

---

## 2. Overall Description

### 2.1 Users
- **Family meal planner:** the registered user who enters the family profile, reviews plans and shops. This is the only user role in v1.

### 2.2 System Context
The browser talks to an API. The API runs the three agents in order (Meal Planner, then Ingredient, then Recipe). The agents call Amazon Bedrock. User data and plans are stored in an AWS database.

### 2.3 Operating Environment
- Modern desktop and mobile browsers.
- AWS services in the us-east-1 region.
- Amazon Bedrock models: Claude Sonnet and Claude Haiku.

### 2.4 Assumptions and Dependencies
- The user enters accurate allergy and diet information.
- The organization's AWS account has Bedrock access enabled for the chosen models.
- Prices come from an approximate reference table, not live market data.

### 2.5 Constraints
- One developer, deadline end of December.
- AWS usage must stay within the available budget or credits.
- LLM output is not always consistent, so it must be validated.

---

## 3. Functional Requirements

### 3.1 User Accounts

| ID | Requirement | Priority |
|---|---|---|
| FR-ACC-01 | The system shall let a user sign up with an email and password. | Must |
| FR-ACC-02 | The system shall let a registered user log in and log out. | Must |
| FR-ACC-03 | The system shall store passwords only in hashed form. | Must |
| FR-ACC-04 | The system shall show each user only their own profiles and plans. | Must |
| FR-ACC-05 | The system shall reject an email that is already registered. | Must |

### 3.2 Family Profile Input

| ID | Requirement | Priority |
|---|---|---|
| FR-PRO-01 | The system shall let the user enter the number of family members. | Must |
| FR-PRO-02 | For each member, the system shall capture a name or label, age, gender and allergies. | Must |
| FR-PRO-03 | The system shall let the user pick allergies from this list: nuts, dairy, gluten, soy, egg, seafood, sesame. | Must |
| FR-PRO-04 | The system shall let the user choose one dietary preference: vegetarian, non-vegetarian, eggetarian or vegan. | Must |
| FR-PRO-05 | The system shall let the user choose one regional style: North Indian or South Indian. | Must |
| FR-PRO-06 | The system shall let the user enter a weekly budget in INR. | Must |
| FR-PRO-07 | The system shall validate inputs (required fields, positive numbers, sensible age range) and show clear error messages. | Must |
| FR-PRO-08 | The system shall let the user save, edit and delete a family profile. | Must |
| FR-PRO-09 | The system shall not collect health conditions in v1. | Must |

### 3.3 Meal Planner Agent

| ID | Requirement | Priority |
|---|---|---|
| FR-MP-01 | The agent shall generate a 7-day plan with breakfast, lunch, dinner and snack for each day. | Must |
| FR-MP-02 | Every dish shall match the selected diet type. | Must |
| FR-MP-03 | No dish shall contain an allergen declared by any member who eats it. | Must |
| FR-MP-04 | Every dish shall match the selected regional style. | Must |
| FR-MP-05 | The agent shall avoid repeating the same dish more than a set number of times in a week (proposed: 2). | Should |
| FR-MP-06 | The agent shall keep the estimated weekly cost within the budget. If it cannot, the system shall warn the user. | Must |
| FR-MP-07 | The agent shall adjust portion size and softness of dishes for child and elderly members based on age. | Should |
| FR-MP-08 | The agent shall return its output as structured JSON that follows a defined schema. | Must |

### 3.4 Ingredient Agent

| ID | Requirement | Priority |
|---|---|---|
| FR-ING-01 | The agent shall produce one combined shopping list for the whole plan. | Must |
| FR-ING-02 | The agent shall scale each quantity to the number of family members and the portion sizes. | Must |
| FR-ING-03 | The agent shall merge duplicate ingredients across dishes into a single line with a total quantity. | Must |
| FR-ING-04 | The agent shall group items into categories: vegetables, grains and pulses, dairy, spices, oils and others. | Must |
| FR-ING-05 | The agent shall give each item an approximate price and show a total estimated cost. | Must |
| FR-ING-06 | The system shall label all costs as estimates. | Must |
| FR-ING-07 | The shopping list shall not contain any ingredient that conflicts with a declared allergy or the diet type. | Must |
| FR-ING-08 | The agent shall return its output as structured JSON that follows a defined schema. | Must |

### 3.5 Recipe Agent

| ID | Requirement | Priority |
|---|---|---|
| FR-REC-01 | The agent shall produce a recipe for every dish in the plan. | Must |
| FR-REC-02 | Each recipe shall include the ingredient list with quantities, numbered steps, preparation time, cooking time and serving size. | Must |
| FR-REC-03 | The quantities in a recipe shall match the shopping list for that dish. | Must |
| FR-REC-04 | The recipe shall follow the selected regional style. | Should |
| FR-REC-05 | The agent shall add general cooking tips where relevant. | Could |
| FR-REC-06 | The agent shall return its output as structured JSON that follows a defined schema. | Must |

### 3.6 Safety Validation

| ID | Requirement | Priority |
|---|---|---|
| FR-SAF-01 | After each agent produces output, a rule-based validator shall check it against the family's allergies and diet type. | Must |
| FR-SAF-02 | The validator shall use a maintained ingredient list that includes hidden sources (for example ghee and paneer as dairy, maida as gluten). | Must |
| FR-SAF-03 | If the validator finds a conflict, the system shall ask the agent to fix it, up to 2 retries. | Must |
| FR-SAF-04 | If a conflict remains after the retries, the system shall leave that dish out and tell the user. It shall never show an unsafe dish. | Must |
| FR-SAF-05 | If the validator does not recognise an ingredient for a member with an allergy, it shall treat the ingredient as unsafe. | Should |
| FR-SAF-06 | The system shall validate the JSON structure of every agent output before passing it to the next agent. | Must |

### 3.7 Plan Editing

| ID | Requirement | Priority |
|---|---|---|
| FR-EDT-01 | The user shall be able to swap a single meal for a new suggestion. | Must |
| FR-EDT-02 | The user shall be able to regenerate a single day. | Must |
| FR-EDT-03 | The user shall be able to lock meals and regenerate the rest of the plan. | Must |
| FR-EDT-04 | The user shall be able to regenerate the whole plan. | Must |
| FR-EDT-05 | After an edit, the system shall update only the affected recipes and shopping list items. | Must |
| FR-EDT-06 | Swapped, regenerated and locked meals shall still pass the safety validation. | Must |
| FR-EDT-07 | Locked meals shall stay unchanged after regeneration. | Must |

### 3.8 Web Application

| ID | Requirement | Priority |
|---|---|---|
| FR-WEB-01 | The application shall provide sign-up and login pages. | Must |
| FR-WEB-02 | The application shall provide a form to enter and edit the family profile. | Must |
| FR-WEB-03 | The application shall show a progress indicator while a plan is generated. | Must |
| FR-WEB-04 | The application shall show the plan as a 7-day by 4-meal view. | Must |
| FR-WEB-05 | The application shall show the shopping list grouped by category with the estimated total. | Must |
| FR-WEB-06 | The application shall show the recipe for any dish when the user selects it. | Must |
| FR-WEB-07 | The application shall show the user's saved plans and let them reopen or delete one. | Must |
| FR-WEB-08 | The application shall let the user download or print the plan and the shopping list. | Should |
| FR-WEB-09 | The application shall show a "not medical advice" disclaimer. | Must |
| FR-WEB-10 | The application shall show a clear message when generation fails and let the user retry. | Must |
| FR-WEB-11 | The application shall work on desktop and mobile browsers. | Must |

### 3.9 Data and Storage

| ID | Requirement | Priority |
|---|---|---|
| FR-DAT-01 | The system shall store users, family profiles and saved plans in an AWS database. | Must |
| FR-DAT-02 | A saved plan shall include its meals, shopping list and recipes. | Must |
| FR-DAT-03 | A saved plan shall be available again after the user logs back in. | Must |
| FR-DAT-04 | The system shall keep the family profile used for each saved plan. | Should |

---

## 4. Non-Functional Requirements

### 4.1 Performance

| ID | Requirement | Priority |
|---|---|---|
| NFR-PER-01 | A full 7-day plan, with shopping list and recipes, should be ready in about 2 minutes or less. This is a target to confirm by testing. | Should |
| NFR-PER-02 | Swapping a single meal should finish in about 30 seconds or less. This is a target to confirm by testing. | Should |
| NFR-PER-03 | The system shall run long generations as a background job, and the browser shall check its status until the result is ready. | Must |
| NFR-PER-04 | Recipes for different dishes should be generated in parallel. | Should |

### 4.2 Security and Privacy

| ID | Requirement | Priority |
|---|---|---|
| NFR-SEC-01 | All traffic shall use HTTPS. | Must |
| NFR-SEC-02 | The application shall use IAM roles with least privilege to reach AWS services. | Must |
| NFR-SEC-03 | Secrets shall be stored in AWS Secrets Manager, never in code or logs. | Must |
| NFR-SEC-04 | The system shall validate and sanitize all user input. | Must |
| NFR-SEC-05 | Data stored for users shall be encrypted at rest. | Must |
| NFR-SEC-06 | The system shall send only the data an agent needs to the model, and shall not send email addresses. | Should |
| NFR-SEC-07 | A user shall be able to delete their account and data. | Should |

### 4.3 Reliability

| ID | Requirement | Priority |
|---|---|---|
| NFR-REL-01 | If an agent call fails or returns invalid output, the system shall retry up to 2 times before reporting an error. | Must |
| NFR-REL-02 | A failure for one dish shall not stop the generation of the rest of the plan. | Should |
| NFR-REL-03 | The system shall log each agent's input, output and validation result for each run, without storing secrets. | Should |

### 4.4 Usability

| ID | Requirement | Priority |
|---|---|---|
| NFR-USE-01 | A new user shall be able to create a plan without instructions. | Should |
| NFR-USE-02 | The interface shall be in English. | Must |
| NFR-USE-03 | Error messages shall say what went wrong and what the user can do next. | Must |

### 4.5 Maintainability

| ID | Requirement | Priority |
|---|---|---|
| NFR-MNT-01 | Agent prompts, JSON schemas and the allergen ingredient list shall be stored as separate files and versioned in the repository. | Should |
| NFR-MNT-02 | Each agent shall be testable on its own with sample input. | Should |

### 4.6 Cost

| ID | Requirement | Priority |
|---|---|---|
| NFR-CST-01 | The Meal Planner shall use Claude Sonnet. The Ingredient and Recipe agents should use Claude Haiku. The final model choice is confirmed by testing. | Should |
| NFR-CST-02 | An AWS budget alert shall be set for the project. | Should |
| NFR-CST-03 | The system shall re-run only the affected parts after an edit, not the whole plan. | Must |

---

## 5. Data Requirements

| Entity | Main fields |
|---|---|
| User | user id, email, password (managed by the login service), created date |
| Family profile | profile id, user id, diet type, region, weekly budget, members |
| Member | label, age, gender, allergies |
| Plan | plan id, user id, profile id, created date, status, days, meals |
| Meal | day, slot (breakfast, lunch, dinner, snack), dish name, locked flag |
| Shopping list | plan id, items (name, quantity, unit, category, price), total estimate |
| Recipe | dish name, ingredients with quantities, steps, prep time, cook time, servings |

---

## 6. External Interfaces

| Interface | Description |
|---|---|
| Web UI | Responsive web application in the browser |
| REST API | Backend API for accounts, profiles, plan generation, plan editing and saved plans |
| Amazon Bedrock | LLM calls for the three agents |
| AWS login service | Sign-up, login and logout |
| AWS database | Storage for users, profiles and plans |

---

## 7. Acceptance Criteria

| ID | Scenario | Expected result |
|---|---|---|
| AC-01 | A new user signs up, logs in and logs out. | Each step works, and a wrong password is rejected. |
| AC-02 | A user enters a family of 4, vegetarian, South Indian, a nut allergy for one member and a budget, then requests a plan. | A 7-day plan with 4 meals per day, a shopping list and recipes are returned. |
| AC-03 | The same plan is checked for the nut allergy. | No dish, recipe or shopping item contains nuts. |
| AC-04 | A vegan family requests a plan. | No dish or item contains meat, fish, egg, dairy or honey. |
| AC-05 | The budget is set too low for the family. | The system shows a budget warning. |
| AC-06 | The user swaps one meal. | Only that meal, its recipe and the affected shopping items change. |
| AC-07 | The user locks three meals and regenerates the plan. | The three locked meals stay the same and the others change. |
| AC-08 | The user regenerates a single day. | Only that day changes. |
| AC-09 | The user compares the shopping list with the recipes. | Ingredient totals match the recipe quantities and the family size. |
| AC-10 | An agent returns invalid JSON. | The system retries, and shows an error message if it still fails. |
| AC-11 | The user saves a plan, logs out and logs back in. | The saved plan appears with its shopping list and recipes. |
| AC-12 | The user opens the application on a phone. | All pages are usable. |
| AC-13 | The user prints or downloads the plan. | A readable copy of the plan and shopping list is produced. |
| AC-14 | A user opens the application and looks for a disclaimer. | The "not medical advice" message is visible. |

---

## 8. Traceability to Scope

| Scope section (`scope.md`) | Requirements |
|---|---|
| 3.1 User Accounts | FR-ACC-01 to FR-ACC-05 |
| 3.2 User Input | FR-PRO-01 to FR-PRO-09 |
| 3.3 Allergies and Age Groups | FR-PRO-03, FR-MP-03, FR-MP-07 |
| 3.4 Dietary Preferences | FR-PRO-04, FR-MP-02 |
| 3.5 Regional Style | FR-PRO-05, FR-MP-04, FR-REC-04 |
| 3.6 Meal Planner Agent | FR-MP-01 to FR-MP-08 |
| 3.7 Ingredient Agent | FR-ING-01 to FR-ING-08 |
| 3.8 Recipe Agent | FR-REC-01 to FR-REC-06 |
| 3.9 Web Application | FR-WEB-01 to FR-WEB-11, FR-EDT-01 to FR-EDT-07 |
| 3.10 Data and Storage | FR-DAT-01 to FR-DAT-04, NFR-SEC-02, NFR-SEC-03 |
| 3.11 Safety Checks | FR-SAF-01 to FR-SAF-06 |

---

## 9. Out of Scope

The out-of-scope items and future scope are listed in `scope.md`, sections 4 and 4.1. They include health-condition-based planning, kitchen equipment, other cuisines and regions, grocery ordering, live prices, social login and password-reset email.
