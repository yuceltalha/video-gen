/* Manual scripts can provide a visual setting, character colors and timed actions. */
window.paintScene = (c, scene, t, p, d) => {
  const {bands, box, poly, dot, dust, spark, person, mix, step, clamp, label} = d;
  const v = scene.visual;
  const palettes = {
    laboratory: ["#253d48", "#33505b", "#496565", "#637b71", "#2e4143"],
    ocean: ["#142530", "#1b4355", "#2b5b68", "#244956", "#172c37"],
    night: ["#1b1e34", "#34344f", "#57455b", "#583f54", "#272638"],
    town: ["#643e49", "#8d5851", "#b97957", "#815950", "#36313a"],
  };
  bands(c, palettes[v.setting] || palettes.town);
  for (let i = 0; i < 8; i++) {
    const x = i * 30 - 30 - p * 14;
    const y = 152 + (i * 31) % 42;
    poly(c, [[x,y+20],[x+16,y],[x+30,y+20],[x+30,254],[x,254]], "#253040");
    for (let j = 0; j < 3; j++) box(c, x + 7 + j * 7, y + 27, 3, 6, "#ca9864");
  }
  box(c, 0, 254, 180, 66, "#242731");
  dust(c, t, "#f0ca8c", 25, [0, 50, 180, 198], scene.index);
  const actions = v.actions || [];
  const walk = actions.find(a => a.type === "walk");
  const interact = actions.find(a => a.type === "interact");
  const express = actions.find(a => a.type === "surprise");
  const reach = interact ? step(interact.at, interact.at + .12, p) * (1 - step(interact.at + .18, interact.at + .3, p)) : 0;
  const progress = walk ? step(walk.at, walk.at + .48, p) : step(0, .8, p);
  const x = mix(31, interact ? 90 : 129, progress);
  const top = /^#[\da-f]{6}$/i.test(v.costume || "") ? v.costume : "#559388";
  person(c, x, 197, t, {walk: Math.sin(progress * Math.PI), reach, face: express && p > express.at ? "surprise" : "focus", top, hat: true});
  if (interact) {
    box(c, 122, 227, 34, 27, "#4b3f4b");
    dot(c, 137, 214 - reach * 8, 7, "#d6a778");
    if (reach > .4) spark(c, 138 + Math.sin(t * 6) * 11, 200, 4, "#f3d999");
  }
  label(c, v.label || scene.title, 12, 75, "#f2d6a0");
};
