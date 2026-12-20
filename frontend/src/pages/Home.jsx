import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext.jsx';

export default function Home() {
  const { isSignedIn } = useAuth();

  return (
    <section>
      <div className="hero">
        <h1>Project Nutrition</h1>
        <p className="lede">
          Get a 7-day Indian meal plan for your family, with a shopping list and
          recipes, based on your budget, region and diet.
        </p>
        <div className="actions">
          {isSignedIn ? (
            <Link className="button" to="/plan">Create a meal plan</Link>
          ) : (
            <>
              <Link className="button" to="/signup">Sign up</Link>
              <Link className="button secondary" to="/login">Log in</Link>
            </>
          )}
        </div>
      </div>

      <h2>How it works</h2>
      <ol className="steps">
        <li>Fill in your family profile: members, allergies, diet, region and weekly budget.</li>
        <li>We build a 7-day plan of Indian meals that fits it.</li>
        <li>You get a shopping list and recipes for every meal, and can save the plan.</li>
      </ol>
    </section>
  );
}
