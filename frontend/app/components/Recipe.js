const HOP_USES = { boil: "Boil", whirlpool: "Whirlpool", dry_hop: "Dry hop" };

const gravity = (value) => value.toFixed(3);

function Table({ caption, columns, rows }) {
  return (
    <table>
      <caption>{caption}</caption>
      <thead>
        <tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>
        ))}
      </tbody>
    </table>
  );
}

export default function Recipe({ recipe }) {
  const figures = [
    ["OG", gravity(recipe.og)],
    ["FG", gravity(recipe.fg)],
    ["ABV", `${recipe.abv}%`],
    ["IBU", recipe.ibu],
    ["Pre-boil volume", `${recipe.pre_boil_gal} gal`],
    ["Pre-boil gravity", gravity(recipe.pre_boil_gravity)],
  ];
  return (
    <section>
      <h2>Generated Recipe</h2>
      <p>
        All-grain, {recipe.batch_gal} US gal into the fermenter, {recipe.efficiency}%
        efficiency, {recipe.boil_minutes} minute boil.
      </p>
      <dl>
        {figures.map(([label, value]) => (
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
        ))}
      </dl>
      <Table
        caption="Grain bill"
        columns={["Fermentable", "Weight", "%"]}
        rows={recipe.grains.map((g) => [g.name, `${g.lb} lb ${g.oz} oz`, g.percent])}
      />
      <Table
        caption="Hops"
        columns={["Hop", "Amount", "Use", "Time", "IBU"]}
        rows={recipe.hops.map((h) => [
          h.name,
          `${h.oz} oz`,
          HOP_USES[h.use],
          h.use === "dry_hop" ? `${h.days} days` : `${h.minutes} min`,
          h.use === "boil" ? h.ibu : "–",
        ])}
      />
      <p><strong>Yeast:</strong> {recipe.yeast.name} ({recipe.yeast.attenuation}% attenuation)</p>
      <Table
        caption="Mash"
        columns={["Temperature", "Time"]}
        rows={recipe.mash.map((s) => [`${s.temp_f} °F`, `${s.minutes} min`])}
      />
      <Table
        caption="Fermentation"
        columns={["Temperature", "Time"]}
        rows={recipe.fermentation.map((s) => [`${s.temp_f} °F`, `${s.days} days`])}
      />
    </section>
  );
}
