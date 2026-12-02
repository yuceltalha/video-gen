(() => {
  const P = window.Pixels;
  const {box, poly, dot, line, label, bands, dust, spark, step, mix, person, camera, rnd} = P;
  const ice = "#e7ead0", lamp = "#fbc88a", cyan = "#85d3cc", midnight = "#142c3b";

  function shore(c, t, arrival) {
    bands(c, arrival ? ["#273b5b","#535070","#9d737f","#b98a85","#495567"] :
      ["#314d63","#59717a","#9b9e91","#a1a188","#4a6871"]);
    dot(c, arrival ? 121 : 43, 99, 18, arrival ? "#e6a6a0" : "#d8cba4");
    for (let row = 0; row < 15; row++) {
      const y = 126 + row * 7;
      box(c, 0, y, 180, 7, row % 2 ? "#527582" : "#456a79");
      for (let j = 0; j < 7; j++) {
        const x = (j * 36 + row * 71 + t * (2 + row) * 1.5) % 180;
        box(c, x, y + 2, 5 + (j * row) % 17, 1, row < 6 ? "#929f9d" : "#70a5a4");
      }
    }
    poly(c, [[0,225],[27,206],[59,208],[96,230],[180,237],[180,320],[0,320]], "#373d4e");
    poly(c, [[0,222],[27,203],[59,205],[96,226],[180,232],[180,238],[95,232],[59,211],[28,209],[0,228]], "#8b8581");
    for (let n = 0; n < 17; n++) box(c, n * 11, 246 + (n * 9) % 23, 5 + n % 7, 3, "#565560");
    for (let n = 0; n < 8; n++) {
      const x = arrival ? 130 + (n * 7) % 51 : 6 + (n * 8) % 60;
      const y = 115 + (n * 13) % 24;
      box(c, x, y, 9, 36, "#485969");
      box(c, x + 2, y + 6, 2, 3, "#d5b398");
    }
    dust(c, t, "#e6c3a1", 22, [4, 83, 172, 139], 10);
  }

  function phone(c, x, y, pulses, arrived) {
    box(c, x, y, 13, 20, "#233344");
    box(c, x+2, y+2, 9, 14, "#e7c991");
    box(c, x+3, y+3, 7, 8, arrived ? "#86bdab" : "#737c96");
    if (arrived) {
      poly(c, [[x+3,y+10],[x+6,y+6],[x+9,y+10]], "#486f76");
      box(c, x+7, y+5, 2, 2, "#f8dcaa");
    }
    box(c, x+5, y+17, 3, 1, "#839b9b");
    if (pulses) spark(c, x+7, y-6, 5, lamp);
  }

  function fiber(c, t, p) {
    bands(c, ["#1c394c","#275063","#295e6b","#2f5b68","#283e4e"]);
    dust(c, t, cyan, 42, [0, 66, 180, 174], 3);
    box(c, 10, 111, 160, 96, "#274253");
    box(c, 12, 113, 156, 92, "#355868");
    for (let y = 114; y < 205; y += 9) box(c, 12, y, 156, 1, "#426979");
    const open = step(.15,.51,p);
    const y1 = 153 - 21 * open, y2 = 164 + 23 * open;
    for (const [y, hue] of [[y1,"#76b5ae"],[158,"#8bd4bf"],[y2,"#6c9bac"]]) {
      line(c,[15,y],[166,y + 9 * Math.sin(p * 2)],9,midnight);
      line(c,[16,y],[166,y + 9 * Math.sin(p * 2)],5,hue);
      line(c,[16,y-1],[166,y-1 + 9 * Math.sin(p * 2)],1,"#b5d7b0");
    }
    for (let i = 0; i < 4; i++) {
      const u = (1.20 * p + i * .23) % 1;
      const x = 17 + 147 * u, y = 158 + 9 * Math.sin(p * 2) * u;
      c.globalAlpha = .35;
      dot(c,x,y,6,lamp);
      c.globalAlpha = 1;
      box(c,x-4,y-1,9,2,ice);
      spark(c,x,y,3,lamp);
    }
    label(c, "GLASS STRANDS", 21, 128, ice);
    label(c, "LIGHT PULSES", 99, 222, lamp);
    line(c,[135,210],[135,193],1,lamp);
  }

  function seabed(c, t, p) {
    bands(c, ["#315968","#285463","#24485b","#243c52","#233446"]);
    for (let group = 0; group < 6; group++) {
      const x = 12 + group * 31 - t * .8;
      c.globalAlpha = .08;
      poly(c, [[x,68],[x+5,65],[x+72,221],[x+48,226]], "#b4cfbc");
    }
    c.globalAlpha = 1;
    dust(c,t,"#95c4b2",41,[0,82,180,161],8);
    poly(c,[[0,236],[28,225],[59,231],[85,223],[106,227],[143,214],[180,224],[180,320],[0,320]],"#303a4b");
    for (let i = 0; i < 65; i++) {
      const x = rnd(i + 449) * 180, y = 231 + rnd(i + 61) * 87;
      box(c,x,y,1+i%4,1+i%2,i%5?"#495461":"#69666f");
    }
    for (let i = 0; i < 9; i++) {
      const x = (23 * i + t * (10 + i % 3)) % 218 - 19;
      const y = 99 + (i * 18) % 49 + Math.sin(t * 3 + i) * 3;
      poly(c,[[x,y],[x-5,y-3],[x-9,y],[x-5,y+3]],"#9cb4ad");
      poly(c,[[x-7,y],[x-12,y-3],[x-12,y+3]],"#608c94");
      box(c,x-2,y-1,1,1,ice);
    }
    line(c,[0,221],[90,192],11,"#1f2939");
    line(c,[90,192],[180,205],11,"#1f2939");
    line(c,[0,219],[90,190],3,"#707b88");
    line(c,[90,190],[180,203],3,"#707b88");
    const glow = step(.37,.53,p) * (1 - step(.70,.85,p));
    box(c,72,178,36,24,"#172a3b");
    box(c,75,180,30,18,"#566779");
    box(c,78,182,24,3,"#9a9e9b");
    box(c,80,189,20,5,glow > .3 ? lamp : "#40576b");
    for (let i=0;i<3;i++) box(c,83+i*6,190,2,2,cyan);
    const x = 7 + 166 * step(.06,.94,p);
    const y = x < 90 ? mix(221,192,x/90) : mix(192,205,(x-90)/90);
    spark(c,x,y,x < 85 ? 3 : 7,lamp);
    if (glow > .3) label(c,"AMPLIFIER",66,164,ice);
  }

  window.paintScene = (c, scene, t, p) => {
    if (scene.index === 1) fiber(c,t,p);
    else if (scene.index === 2) seabed(c,t,p);
    else {
      const arrival = scene.index === 3;
      shore(c,t,arrival);
      const walk = step(.05,.49,p);
      const x = arrival ? mix(149,118,walk) : mix(35,64,walk);
      const reach = step(.40,.65,p);
      camera(c, 5, -39, 1.08, () => {
        person(c,x,202,t,{skin:arrival?"#d8a77d":"#ae7b65",hair:arrival?"#725154":"#30384a",
          top:arrival?"#b4778a":"#476f91",highlight:arrival?"#d79192":"#8ba3b7",
          walk:Math.sin(walk*Math.PI),hat:!arrival,reach,face:p>.63?"smile":"focus"});
        phone(c,x+16+17*reach,229-22*reach,p>.6&&p<.72,arrival && p>.56);
      });
      line(c,[25,240],[88,230],2,"#5f737a");
      line(c,[88,230],[161,243],2,"#5f737a");
      if (p > .64) {
        const signal = step(.64,.91,p), ax = mix(27,156,arrival ? signal : 1-signal);
        spark(c,ax,ax < 88 ? mix(240,230,ax/88) : mix(230,243,(ax-88)/73),4,lamp);
      }
    }
    box(c, 12, 33, 155, 36, midnight);
    box(c, 12, 33, 3, 36, cyan);
    label(c, "OCEAN NETWORK", 22, 45, cyan, 6);
    label(c, ["A PHOTO LEAVES","BITS AS LIGHT","THE DEEP RELAY","A PHOTO ARRIVES"][scene.index], 22, 60, ice, 9);
  };
})();
