const TARGET_LABELS = {
  styles: "Style",
  flavors: "Flavors",
  require: "Required",
  exclude: "Excluded",
  abv: "ABV %",
  ibu: "IBU",
  batch_gal: "Batch Size (US gal)",
  efficiency: "Efficiency %",
};

const VITAL_LABELS = { og: "OG", fg: "FG", ibu: "IBU", abv: "ABV %" };

const INGREDIENT_GROUPS = [
  ["fermentables", "Fermentables", () => null],
  ["hops", "Hops", (i) => `${i.alpha}% alpha`],
  ["yeasts", "Yeasts", (i) => `${i.attenuation}% attenuation`],
];

export function Targets({ targets }) {
  const stated = Object.entries(targets).filter(([, value]) => [value].flat().length);
  return (
    <section>
      <h2>Targets read from your request</h2>
      {stated.length ? (
        <dl>
          {stated.map(([key, value]) => (
            <div key={key}>
              <dt>{TARGET_LABELS[key] ?? key}</dt>
              <dd>{[value].flat().join(", ")}</dd>
            </div>
          ))}
        </dl>
      ) : (
        <p>No styles, ingredients, flavors or numbers were recognised.</p>
      )}
    </section>
  );
}

function ranges(vitals) {
  if (!vitals) return "no set ranges";
  return Object.entries(vitals)
    .map(([key, range]) => `${VITAL_LABELS[key] ?? key} ${range.min}–${range.max}`)
    .join(", ");
}

export function Candidates({ candidates }) {
  const { styles, recipes, ingredients } = candidates;
  return (
    <section>
      <h2>Candidates</h2>
      <h3>Styles</h3>
      <ul>
        {styles.map((style) => (
          <li key={style.id}><strong>{style.name}</strong>: {ranges(style.vitals)}</li>
        ))}
      </ul>
      <h3>Similar Source Recipes</h3>
      <ul>
        {recipes.map((recipe, i) => (
          <li key={i}>
            <strong>{recipe.name}</strong> ({recipe.style || "no style"}), OG {recipe.og},
            IBU {recipe.ibu}
          </li>
        ))}
      </ul>
      {INGREDIENT_GROUPS.map(([key, label, detail]) => (
        <div key={key}>
          <h3>{label}</h3>
          <ul>
            {ingredients[key].map((item) => (
              <li key={item.name}>
                <strong>{item.name}</strong>
                {detail(item) && `, ${detail(item)}`}
                {item.flavors.length > 0 && `: ${item.flavors.join(", ")}`}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}
