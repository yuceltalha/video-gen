(() => {
  const P = window.Pixels;
  const {box, poly, dot, line, label, bands, dust, spark, step, mix, camera, person} = P;
  const cream = "#f1e6cb", highlight = "#ecbc80", dark = "#263942", teal = "#6ea5a1";

  function lab(c, t) {
    bands(c, ["#384b4b", "#57625a", "#788074", "#7b7d6d", "#454953"]);
    box(c, 14, 86, 89, 94, "#283a42");
    box(c, 19, 91, 79, 84, "#aabda0");
    for (let i = 0; i < 4; i++) {
      box(c, 20 + 20 * i, 91, 1, 84, "#728783");
      box(c, 19, 91 + 21 * i, 79, 2, "#758b84");
    }
    poly(c, [[32,110],[53,99],[85,98],[85,106],[67,111],[49,140],[31,143]], "#bacead");
    box(c, 0, 219, 180, 6, "#d4ad82");
    box(c, 0, 225, 180, 15, "#665955");
    box(c, 13, 240, 154, 58, "#394952");
    for (let x = 23; x < 160; x += 29) {
      box(c, x, 247, 24, 38, "#435763");
      box(c, x + 8, 254, 8, 2, "#a6a392");
    }
    box(c, 115, 125, 62, 55, "#303c43");
    box(c, 120, 130, 52, 43, "#254d59");
    for (let i = 0; i < 10; i++) {
      const height = 6 + ((i * 9) % 20) + Math.sin(t * 4 + i) * 3;
      box(c, 124 + 4 * i, 169 - height, 3, height, i % 3 ? "#65998c" : "#b6c690");
    }
    dust(c, t, "#ebd6a8", 30, [16, 87, 150, 137], 2);
  }

  function hand(c, x, y, flex, scale = 1) {
    camera(c, x, y, scale, () => {
      const outline = "#693c40", skin = "#c68167", mid = "#d99876", lit = "#edb88c";
      poly(c, [[-31,21],[-24,7],[-17,-3],[5,-8],[27,0],[39,18],[27,40],[-7,44],[-35,38]], outline);
      poly(c, [[-31,25],[-18,1],[6,-4],[27,4],[34,18],[24,36],[-7,39],[-34,35]], skin);
      for (let i = 0; i < 4; i++) {
        const a = i * 10 - 14;
        const b = Math.round(flex * (i === 0 ? 16 : 12));
        const end = 27 + (i % 3) * 4;
        poly(c, [[a,-1],[a-2,-end+5],[a+2,-end-2],[a+8,-end],[a+9,-13+b],[a+8,5]], outline);
        poly(c, [[a+1,0],[a,-end+5+b],[a+3,-end+b],[a+6,-end+1+b],[a+7,-9+b],[a+6,4]], mid);
        box(c, a+2, -end+7+b, 4, 4, lit);
        box(c, a+1, -8+b, 6, 1, "#97615f");
      }
      poly(c, [[-24,11],[-17,6],[-10,12],[-15,23],[-24,28],[-30,25]], lit);
      line(c, [-11,30], [12,19], 1, "#8d5961");
      line(c, [12,19], [19,11], 1, "#8d5961");
      box(c, -32, 29, 10, 9, "#b57465");
    });
  }

  function xray(c, t, p, mode) {
    bands(c, ["#203140", "#283d51", "#28475a", "#315166", "#253944"]);
    for (let x = 8; x < 180; x += 12) box(c, x, 77, 1, 171, "#355264");
    for (let y = 77; y < 248; y += 12) box(c, 8, y, 164, 1, "#355264");
    box(c, 8, 77, 15, 2, teal);
    box(c, 157, 246, 15, 2, teal);
    dust(c, t, teal, 31, [8, 83, 164, 159], 4);
    const spread = mode === 1 ? step(.25,.78,p) * 11 : 11;
    const r = mode === 1 ? 0 : (mode === 2 ? step(.46,.57,p) * 15 : 13);
    const z = mode === 2 ? mix(.95, 1.14, step(.23,.7,p)) : 1;
    camera(c, 90 - 90 * z, 168 - 168 * z + Math.sin(t * 1.2) * 2, z, () => {
      const left = 81 - spread, right = 97 + spread;
      poly(c, [[7,139],[50,141],[left-3,135],[left,143],[left+3,164],[left,178],[left-8,188],[34,179],[7,182]], "#405663");
      poly(c, [[5,146],[50,151],[left-8,143],[left-1,152],[left-2,172],[left-7,178],[34,170],[5,175]], "#c2c9b4");
      poly(c, [[right,143],[right+8,138],[146,148],[176,144],[176,181],[145,182],[right+8,190],[right,178],[right-3,162]], "#405663");
      poly(c, [[right+1,155],[right+7,147],[143,158],[176,153],[176,173],[141,171],[right+8,181],[right+1,172]], "#dad2b6");
      for (let x = 14; x < 159; x += 8) {
        if (x < left - 8 || x > right + 5) box(c, x, 155 + (x * 9) % 12, 3, 2, "#8d9b9a");
      }
      line(c, [left,147], [left+1,173], 4, "#80b0ad");
      line(c, [right+1,150], [right+1,175], 4, "#80b0ad");
      if (r > 1) {
        dot(c, 89, 161, r + 3, "#73a9a5");
        dot(c, 89, 161, r, "#4a7888");
        dot(c, 86, 158, r / 2, "#618d9a");
        box(c, 86 - r / 2, 156 - r / 2, 4, 2, "#c4d8bd");
      }
      if (mode === 2 && p > .48 && p < .75) {
        const expansion = step(.48,.75,p);
        for (let i = 0; i < 8; i++) {
          const angle = i * Math.PI / 4;
          const radius = 9 + 38 * expansion;
          spark(c, 89 + Math.cos(angle) * radius, 161 + Math.sin(angle) * radius, 1 + (i % 2), highlight);
        }
      }
    });
    if (mode === 1) {
      line(c, [77, 211], [46 - spread,211], 2, highlight);
      line(c, [104,211], [136 + spread,211], 2, highlight);
      label(c,"PRESSURE DROPS", 48, 227, cream);
    }
    if (mode === 2 && p > .58) label(c, "CAVITY FORMS", 51, 216, cream);
    if (mode === 3) {
      box(c, 28, 211, 124, 21, "#283844");
      box(c, 36, 222, 103 * p, 2, teal);
      label(c, "RESET TAKES TIME", 39, 220, cream);
    }
  }

  window.paintScene = (c, scene, t, p) => {
    if (scene.index === 0) {
      lab(c, t);
      const squeeze = step(.26,.48,p) * (1 - step(.69,.90,p));
      camera(c, 4, -48, 1.23, () => {
        person(c, 48, 166, t, {hair:"#53343b", top:"#447f76", highlight:"#88a891", coat:true,
          reach:.35 + squeeze * .52, face:p > .55 ? "surprise" : "focus"});
        hand(c, 98, 190, squeeze, .87 + p * .30);
      });
      if (p > .5 && p < .64) spark(c, 128, 164, 4, "#ffe4ab");
    } else xray(c, t, p, scene.index);
    box(c, 12, 33, 155, 36, "#21343c");
    box(c, 12, 33, 3, 36, highlight);
    label(c, "THE CLICK LAB", 22, 45, teal, 6);
    label(c, ["WHY KNUCKLES POP","THE JOINT GAP","THE LITTLE CAVITY","THE SECOND CLICK"][scene.index],
          22, 60, cream, 9);
  };
})();
