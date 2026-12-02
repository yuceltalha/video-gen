(() => {
  const P = window.Pixels;
  const {box, poly, dot, line, label, bands, dust, spark, step, mix, person, camera, rnd} = P;
  const cream = "#f4dfad", gold = "#f3b76f", ink = "#211f37", lilac = "#a391a6";
  const courier = {top:"#9e524f",highlight:"#e09b70",skin:"#d79776",shadow:"#935b61",hair:"#382a48",hat:true};

  function city(c, t, pan, brightness = 0) {
    bands(c, brightness > .5 ? ["#604d6e","#88677f","#bc8a8e","#ae7a7f","#4c3e58"] :
      ["#252743","#34304c","#4b3c56","#5d445e","#39324c"]);
    dot(c,130 - pan * .24,92,24,brightness > .5 ? "#e9b185" : "#9f8eab");
    dot(c,138 - pan * .24,86,20,brightness > .5 ? "#a27a8c" : "#34304c");
    dust(c,t,cream,35,[0,76,180,120],23);
    for (let layer=0; layer<3; layer++) {
      for (let i=0;i<10;i++) {
        const x = i * 28 - 54 - pan * (.25 + layer * .31);
        const y = 173 + layer * 14 - rnd(i + layer * 21) * 46;
        const shadow = ["#53455e","#493d55","#353148"][layer];
        const fore = ["#66556a","#51475c","#40364f"][layer];
        poly(c,[[x,y+12],[x+12,y],[x+27,y+11],[x+28,252],[x,252]],shadow);
        box(c,x+5,y+16,18,236-y,fore);
        for(let j=0;j<4;j++) {
          const wy=y+22+j*12;
          if(wy<231 && rnd(i*11+j+layer*111)>.28) {
            box(c,x+8,wy,4,6,cream);
            box(c,x+9,wy+1,2,4,layer===2?gold:"#a77b84");
          }
        }
      }
    }
    box(c,0,244,180,6,"#a6757b");
    box(c,0,250,180,70,"#322b42");
    for (let i=0;i<17;i++) {
      const x=(i*16-pan+500)%194-7;
      box(c,x,254 + i*17%49,9 + i%9,2,"#4b3c55");
    }
    for (const x of [17,151]) {
      box(c,x,178,2,66,"#292941");
      box(c,x-4,176,9,7,"#3a2e41");
      box(c,x-3,177,7,5,gold);
      c.globalAlpha=.15;
      poly(c,[[x-3,182],[x+4,182],[x+28,242],[x-30,242]],gold);
      c.globalAlpha=1;
    }
  }

  function parcel(c,x,y,open=0) {
    box(c,x,y+4,29,19,"#614457");
    box(c,x+2,y+5,25,15,"#a87966");
    box(c,x+2,y+15,24,4,"#785260");
    box(c,x+10,y+5,5,15,"#d8ad76");
    poly(c,[[x,y+4],[x+4,y-1-11*open],[x+26,y-1-11*open],[x+29,y+4]],"#d8a67b");
    if(open>.18) {
      box(c,x+3,y+2,23,3,"#432e45");
      c.globalAlpha=open*.25;
      poly(c,[[x+3,y+3],[x+26,y+3],[x+54,y-51],[x-26,y-51]],gold);
      c.globalAlpha=1;
    }
    box(c,x+19,y+7,6,6,cream);
    box(c,x+20,y+9,4,1,"#916f71");
  }

  function bicycle(c, x, y, t) {
    for (const dx of [-23, 24]) {
      dot(c,x+dx,y,12,"#211e31");
      dot(c,x+dx,y,10,"#756680");
      dot(c,x+dx,y,8,"#433750");
      for(let i=0;i<4;i++) {
        const angle=t*9+i*Math.PI/2;
        line(c,[x+dx,y],[x+dx+Math.cos(angle)*8,y+Math.sin(angle)*8],1,"#9f82a0");
      }
    }
    line(c,[x-23,y],[x-5,y-15],2,"#985b68");
    line(c,[x-5,y-15],[x+8,y-4],2,"#d98e82");
    line(c,[x-23,y],[x+8,y-4],2,"#d98e82");
    line(c,[x+8,y-4],[x+20,y-18],2,"#ab7180");
    line(c,[x+24,y],[x+18,y-21],2,"#ab7180");
    line(c,[x+18,y-21],[x+12,y-19],2,"#ab7180");
  }

  function observatory(c,t,p,interior) {
    if (!interior) {
      city(c,t,38-p*13);
      box(c,85,118,79,128,"#4e4258");
      poly(c,[[75,118],[88,96],[107,84],[141,84],[157,95],[174,118]],"#775969");
      box(c,105,162,39,84,"#342a43");
      box(c,110,167,30,79,"#221e33");
      const door = Math.round(30 * (1 - step(.52,.79,p)));
      box(c,110,167,door,76,"#594050");
      box(c,112,171,Math.max(0,door-4),3,"#745160");
      if (door > 7) box(c,106+door,208,3,4,gold);
      if (door < 19) {
        c.globalAlpha = .18;
        poly(c,[[110+door,223],[139,223],[158,255],[87,255]],gold);
        c.globalAlpha = 1;
      }
      for(let i=0;i<5;i++) box(c,98-i*5,242+i*4,62+i*8,3,"#8a687b");
    } else {
      bands(c,["#302a46","#493852","#654958","#66444e","#30253b"]);
      box(c,27,95,127,156,"#3c2d46");
      box(c,35,103,111,140,"#2d2c47");
      dot(c,90,148,40,"#45425d");
      dot(c,90,148,36,"#303651");
      dust(c,t,cream,36,[54,109,75,75],71);
      line(c,[38,146],[143,146],2,"#614e62");
      line(c,[90,107],[90,186],2,"#614e62");
      for(let i=0;i<11;i++) box(c,i*19,257+i%3*9,8,2,"#735262");
      box(c,35,226,120,19,"#4f3445");
      box(c,37,225,116,4,"#a36e64");
    }
  }

  window.paintScene = (c, scene, t, p) => {
    if (scene.index === 0) {
      const run = step(.07,.92,p);
      city(c,t,run * 85);
      const x=mix(31,135,run), y=238;
      bicycle(c,x,y,t);
      camera(c,x,y-44,1,() => person(c,0,0,t,{...courier,reach:.61,walk:.27}));
      parcel(c,x+15,y-42,0);
    } else if (scene.index === 1) {
      observatory(c,t,p,false);
      const walk=step(.05,.79,p);
      const x=mix(24,100,walk), y=mix(201,183,walk);
      person(c,x,y,t,{...courier,walk:Math.sin(walk*Math.PI),reach:.35,face:p>.77?"surprise":"focus"});
      parcel(c,x+15,y+26,0);
      if(p>.63) spark(c,129,189,2,gold);
    } else if (scene.index === 2) {
      observatory(c,t,p,true);
      const open=step(.18,.53,p);
      const rise=step(.40,.89,p);
      person(c,56,186,t,{...courier,reach:open,face:p>.47?"surprise":"focus"});
      parcel(c,84,212,open);
      if(rise>0) {
        const y=211-79*rise;
        box(c,85,y,25,18,"#81636f");
        box(c,87,y+2,21,14,"#c89286");
        dot(c,98,y+6,5,cream);
        for(let i=0;i<4;i++) box(c,89+i*5,y+11,4,6,"#60455c");
        camera(c,100,y+14,.15,() => person(c,0,0,t,{...courier, reach:.7 + .25*Math.sin(t*8),face:"smile"}));
        spark(c,106,y-5,3,gold);
        dust(c,t,gold,18,[71,y-12,56,48],37);
      }
    } else {
      const lift=step(.21,.63,p);
      city(c,t,22,step(.19,.75,p));
      person(c,44,216,t,{...courier,face:"smile",reach:.8 + .15*Math.sin(t*8)});
      const y=135-38*lift;
      dot(c,109,y,26,"#bd917e");
      dot(c,109,y,20,cream);
      dot(c,116,y-8,16,"#d9a882");
      box(c,101,y-4,10,2,"#edc795");
      const uncover=step(.39,.81,p);
      if(uncover>0) {
        c.globalAlpha=uncover;
        poly(c,[[177,87],[154,99],[132,113],[125,116],[121,112],[132,95],[148,80],[164,67],[180,62]],"#a37170");
        poly(c,[[180,86],[156,95],[133,111],[126,114],[124,111],[134,98],[150,84],[170,73],[180,71]],"#dcaa88");
        box(c,152,85,12,3,"#f0c18d");
        c.globalAlpha=1;
      }
      spark(c,107+Math.sin(t*3)*27,y-32,4,gold);
    }
    box(c,12,33,155,36,ink);
    box(c,12,33,3,36,gold);
    label(c,"THE MIDNIGHT PARCEL",22,45,lilac,6);
    label(c,["THE LAST DELIVERY","A LIGHT IN THE DOME","THE STREET IN THE BOX","SOMEONE WAVES BACK"][scene.index],22,60,cream,8);
  };
})();
