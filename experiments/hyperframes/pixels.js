(() => {
  const W = 180, H = 320;
  const clamp = x => Math.max(0, Math.min(1, x));
  const mix = (a, b, t) => a + (b - a) * t;
  const ease = x => { const q = clamp(x); return q * q * (3 - 2 * q); };
  const step = (start, finish, progress) => ease((progress - start) / (finish - start));
  const rnd = n => ((Math.imul(n + 1827, 2654435761) >>> 0) % 65536) / 65536;
  function box(c, x, y, w, h, fill) {
    c.fillStyle = fill;
    c.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
  }
  function poly(c, points, fill) {
    c.fillStyle = fill;
    c.beginPath();
    for (const [i, [x, y]] of points.entries()) c[i ? "lineTo" : "moveTo"](Math.round(x), Math.round(y));
    c.closePath();
    c.fill();
  }
  function dot(c, x, y, radius, fill) {
    const r = Math.max(1, Math.round(radius));
    for (let row = -r; row <= r; row++) {
      const d = Math.floor(Math.sqrt(r * r - row * row));
      box(c, x - d, y + row, d * 2 + 1, 1, fill);
    }
  }
  function line(c, a, b, size, color) {
    const length = Math.max(1, Math.ceil(Math.hypot(a[0] - b[0], a[1] - b[1])));
    for (let j = 0; j <= length; j++) {
      const t = j / length;
      box(c, mix(a[0], b[0], t) - size / 2, mix(a[1], b[1], t) - size / 2, size, size, color);
    }
  }
  function label(c, value, x, y, color = "#ece5cb", size = 7) {
    c.fillStyle = color;
    c.font = `bold ${size}px monospace`;
    c.fillText(value, Math.round(x), Math.round(y));
  }
  function bands(c, colors) {
    colors.forEach((color, index) => box(c, 0, index * H / colors.length, W, Math.ceil(H / colors.length), color));
  }
  function dust(c, t, color, count = 30, range = [0, 0, 180, 320], seed = 0) {
    const [x, y, w, h] = range;
    for (let i = 0; i < count; i++) {
      const p = i + seed * 101;
      c.globalAlpha = .18 + .5 * rnd(p + 2) + .13 * Math.sin(t * (1 + rnd(p)));
      box(c, x + (rnd(p + 333) * w + t * rnd(p + 17) * 8) % w,
        y + (rnd(p + 800) * h + h * 16 - t * rnd(p + 36) * 9) % h,
        i % 6 ? 1 : 2, 1, color);
    }
    c.globalAlpha = 1;
  }
  function spark(c, x, y, size, color) {
    box(c, x - size, y, size * 2 + 1, 1, color);
    box(c, x, y - size, 1, size * 2 + 1, color);
  }
  function camera(c, x, y, scale, fn) {
    c.save();
    c.translate(Math.round(x), Math.round(y));
    c.scale(scale, scale);
    fn();
    c.restore();
  }
  function person(c, x, y, t, options = {}) {
    const {skin = "#e1a17b", shadow = "#9a5f52", top = "#3a897e", highlight = "#80aa9a",
      hair = "#302c38", face = "focus", walk = 0, reach = 0, coat = false, hat = false, flip = false} = options;
    c.save();
    c.translate(Math.round(x), Math.round(y));
    if (flip) c.scale(-1, 1);
    const bob = Math.round(Math.sin(t * 11) * walk);
    c.translate(0, bob);
    const gait = Math.sin(t * 10) * walk * 8;
    for (const direction of [-1, 1]) {
      line(c, [direction * 6, 37], [direction * 7 + gait * direction, 53], 7, "#252938");
      box(c, direction * 7 + gait * direction - 4, 53, 10, 4, "#171c2b");
    }
    poly(c, [[-13, 13], [-8, 9], [9, 9], [15, 17], [12, 38], [-12, 38]], "#202837");
    poly(c, [[-12, 15], [-7, 11], [7, 11], [13, 16], [10, 37], [-10, 37]], top);
    box(c, -9, 16, 4, 18, highlight);
    box(c, -7, 34, 17, 3, shadow);
    if (coat) {
      box(c, -1, 14, 2, 20, "#203f47");
      box(c, 3, 20, 6, 5, highlight);
      box(c, 5, 21, 2, 2, "#e7d9a1");
    }
    line(c, [-11, 17], [-15 - gait / 3, 32], 5, top);
    line(c, [11, 17], [15 + reach * 17, 31 - reach * 22], 6, top);
    dot(c, 16 + reach * 17, 32 - reach * 22, 3, skin);
    poly(c, [[-11,-13],[-6,-18],[5,-18],[11,-13],[11,5],[6,10],[-7,10],[-12,4]], "#202737");
    poly(c, [[-10,-12],[-5,-16],[6,-16],[10,-11],[10,4],[5,8],[-5,8],[-10,3]], skin);
    box(c, -10, -8, 3, 12, shadow);
    box(c, -6, 5, 12, 3, shadow);
    poly(c, [[-11,-14],[-6,-19],[5,-19],[10,-14],[10,-8],[5,-12],[0,-10],[-6,-12],[-9,-5]], hair);
    if (hat) {
      box(c, -13, -13, 27, 2, top);
      box(c, -10, -21, 19, 8, top);
      box(c, -9, -21, 13, 2, highlight);
      box(c, 3, -17, 5, 3, "#ede18a");
    }
    const blink = t % 4.1 > 3.94;
    for (const eye of [-4, 4]) {
      box(c, eye, -4, 2, blink ? 1 : 3, "#282331");
      if (face === "surprise") box(c, eye - 1, -7, 4, 1, hair);
      if (face === "focus") box(c, eye - 1, -6, 4, 1, hair);
    }
    if (face === "surprise") dot(c, 2, 3, 2, "#583b42");
    else {
      box(c, 0, 3, 5, 1, "#76464a");
      if (face === "smile") box(c, 1, 4, 3, 1, "#f2b18b");
    }
    c.restore();
  }
  window.Pixels = Object.freeze({W, H, clamp, mix, ease, step, rnd, box, poly, dot, line, label, bands, dust, spark, camera, person});
})();
