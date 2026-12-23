// How the fixed finishing of a furnished room is drawn with the staging's pen (render/staging.mjs):
// skirtings, cornices, window surrounds, wall panels, a timber ceiling, a hung lamp, a carved
// screen. Where each goes is the plan's (render/staging-plan.mjs, `fitout`).
//
// PRESENTATION ONLY, like all staging: nothing here is in the design, its counts or its files.
const mul=(c,f)=>[c[0]*f,c[1]*f,c[2]*f],JOINERY=[.112,.053,.026];   // the door frames' own timber (#5e412d)
function frame(P,key,col,x0,x1,y0,y1,t,z,depth){
  P.box(key,col,(x0+x1)/2,y0,z,x1-x0,t,depth);P.box(key,col,(x0+x1)/2,y1-t,z,x1-x0,t,depth);
  for(const x of[x0+t/2,x1-t/2])P.box(key,col,x,y0+t,z,t,y1-y0-2*t,depth);
}
export const FITOUT_BUILD={
  skirting(P,i,C){P.box('paint',C.white,0,.008,.008,i.w,.09,.016);if(P.fine)P.box('paint',C.white,0,.098,.005,i.w,.012,.01);},
  cornice(P,i,C){
    const w=i.w,y=i.y;
    P.box('ceil',C.ceil,0,y-.035,.05,w,.035,.1);
    if(P.fine){P.box('ceil',mul(C.ceil,.97),0,y-.07,.034,w,.035,.068);P.box('ceil',mul(C.ceil,.94),0,y-.095,.019,w,.025,.038);if(i.rich)P.box('ceil',mul(C.ceil,.97),0,y-.16,.007,w,.018,.014);}
  },
  surround(P,i,C){
    const w=i.w,t=.07,z=.009,h=i.top-i.sill;
    for(const s of[-1,1])P.box('wood',JOINERY,s*(w/2+t/2),i.sill-.01,z,t,h+.01,.018);
    P.box('wood',JOINERY,0,i.top,z,w+2*t,t,.018);if(P.fine)P.box('wood',JOINERY,0,i.top+t,.016,w+2*t+.05,.022,.032);
    if(i.sill>.12){P.rbox('stone',C.stone,0,i.sill-.045,.05,w+2*t+.06,.035,.1,.006);if(P.fine)P.box('wood',JOINERY,0,i.sill-.1,.008,w+2*t-.02,.055,.016);}
  },
  wall_panel(P,i,C){
    const w=i.w,col=mul(C.white,.98);
    frame(P,'paint',col,-w/2,w/2,.24,.86,.03,.007,.014);frame(P,'paint',col,-w/2,w/2,1.02,i.top,.03,.007,.014);
    if(P.fine){frame(P,'paint',col,-w/2+.045,w/2-.045,.285,.815,.012,.004,.008);frame(P,'paint',col,-w/2+.045,w/2-.045,1.065,i.top-.045,.012,.004,.008);}
    P.box('paint',col,0,.92,.012,w+.12,.035,.024);
  },
  // a turned-wood lattice in a frame: two sets of slats crossed at a slant, stars at the crossings
  carved_screen(P,i,C){
    const w=i.w,h=i.h,y0=i.y0,s=.15,iw=w-.14,ih=h-.14,yc=y0+h/2;
    P.box('wood',mul(C.woodDark,.55),0,y0,.008,w,h,.016);frame(P,'wood',C.wood,-w/2,w/2,y0,y0+h,.075,.03,.06);frame(P,'brass',C.inkWarm,-w/2+.075,w/2-.075,y0+.075,y0+h-.075,.01,.036,.03);
    if(!P.fine){return;}
    for(const dir of[-1,1]){
      const reach=(iw+ih)/2;
      for(let c=-Math.floor(reach/s)*s;c<=reach;c+=s){
        // the slat x*dir - y = c, cut to the frame's opening
        const lo=Math.max(-iw/2,dir>0?c-ih/2:-c-ih/2),hi=Math.min(iw/2,dir>0?c+ih/2:-c+ih/2);if(hi-lo<.03)continue;
        const xm=(lo+hi)/2,ym=dir>0?xm-c:-xm-c,len=(hi-lo)*Math.SQRT2;
        P.box('wood',C.wood,xm,yc+ym-.009,.03+dir*.004,len,.018,.022,{rz:dir*Math.PI/4});
      }
    }
    const nx=Math.floor(iw/s/2),ny=Math.floor(ih/s/2);
    for(let a=-nx;a<=nx;a++)for(let b=-ny;b<=ny;b++){const x=a*s,y=b*s;if(Math.abs(x)>iw/2-.04||Math.abs(y)>ih/2-.04)continue;for(const r of[0,Math.PI/4])P.box('wood',mul(C.wood,1.12),x,yc+y-.026,.042,.052,.052,.012,{rz:r});}
  },
  // beams across the raised middle of the ceiling, a painted line between them
  timber_ceiling(P,i,C){
    const along=i.w>=i.d,L=along?i.w:i.d,S=along?i.d:i.w,n=Math.max(2,Math.round(L/.62)),y=i.y-.075;
    const bar=(u,len,t,h,z0,key,col)=>along?P.box(key,col,u,z0,0,t,h,len):P.box(key,col,0,z0,u,len,h,t);
    P.box('wood',mul(C.wood,.95),0,i.y-.014,0,i.w,.012,i.d);
    for(let k=0;k<=n;k++)bar(-L/2+k*L/n,S,.085,.062,y,'wood',C.woodDark);
    if(P.fine)for(let k=0;k<n;k++){const u=-L/2+(k+.5)*L/n,m=Math.max(1,Math.round(S/.36)),step=S/m;
      for(let q=0;q<m;q++){const v=-S/2+(q+.5)*step,x=along?u:v,z=along?v:u;P.box('sadu',[1,1,1],x,i.y-.0175,z,along?L/n-.2:step-.02,.004,along?step-.02:L/n-.2);}}
  },
  chandelier(P,i,C){
    const r=i.w/2,low=Math.max(2.05,i.y-1.05),n=r>.45?10:8,brass=C.inkWarm;
    P.cyl('brass',brass,0,i.y-.045,0,.07,.045,.035,16);P.cyl('brass',brass,0,low+.28,0,.008,.008,i.y-.05-low-.28,6);
    P.ball('brass',brass,0,low+.26,0,.045,.055,.045);P.ball('brass',brass,0,low-.02,0,.05,.05,.05);P.cyl('brass',brass,0,low,0,.016,.016,.26,8);
    P.ring('brass',brass,0,low+.02,0,r,.011);P.ring('brass',brass,0,low+.2,0,r*.55,.008);
    for(let k=0;k<n;k++){
      const a=k/n*Math.PI*2,x=Math.cos(a),z=Math.sin(a);
      if(P.fine)P.cyl('brass',brass,x*r*.5,low+.02-r*.5,z*r*.5,.006,.006,r,4,{rz:Math.PI/2,ry:-a});
      P.cyl('brass',brass,x*r,low+.02,z*r,.028,.016,.03,8);P.cyl('ceramic',C.white,x*r,low+.05,z*r,.012,.012,.06,6);P.ball('glow',C.lightOff,x*r,low+.14,z*r,.026,.042,.026);
      if(P.fine&&k%2===0){P.cyl('brass',brass,x*r*.55,low+.2,z*r*.55,.012,.012,.04,6);P.ball('glow',C.lightOff,x*r*.55,low+.27,z*r*.55,.02,.034,.02);}
      if(P.fine)P.ball('ceramic',C.white,x*r,low-.035,z*r,.011,.026,.011);
    }
    P.glow(0,0,2.1,[.62,.48,.29]);
  },
};
