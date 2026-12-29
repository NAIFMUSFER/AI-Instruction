/* The walks' shared rules (launch round 4, L4-5): the visitor's tour (ui/workspace-ui-wiring.js),
   the designer's model and the approved model (ui/approved-viewer.mjs) walk at one pace and leave
   on Esc the same way. Round 4 found the designer's model walking at 2 m/s while the other two
   walked at 1.6, and Esc leaving only two of the three walks.

   WALK_SPEED: a walking pace in metres a second, whatever the building's size (Shift runs, and
   the visitor's slider sets another pace).
   walkEscape(event, doc): whether this key press leaves the walk. Esc does, unless it is already
   taken (defaultPrevented), typed in a field, or meant for what is open over the walk: a dialog,
   or a room's card (the visitor's #guestRoomCard, a viewer's .cw-room-card), which Esc closes
   first. Imported by both routes (tools/frontend_local.txt and tools/frontend_viewer.txt). */
export const WALK_SPEED = 1.6;

/* A key let go reaches a busy page late: a frame drawn meanwhile has already walked on as if the
   key were still down (CI 2026-12-24: a press of 0.7 s at 1 m/s walked 2.47 m on a slow device).
   walkTrail keeps the last steps with the time each began. When a release comes more than
   WALK_LATE_MS behind the walk's clock, back(at,clock,id) puts the walker where it was when the
   key went up and gives the clock's time there; the walk then goes on from that moment. The
   caller says what a step changes: save() reads it, restore(state,id) puts it back. */
export const WALK_LATE_MS = 250;

/* When a press or a release happened, however long it waited behind a busy page. A release that
   had waited over 10 s was once taken as let go when it was read, and the walker went on 2 m more
   (CI 2026-12-24, a first drawing that held the page that long). A clock that is not the page's
   (an event's time after now, or none) counts as now. */
export function eventTime(event) {
  const now = performance.now(), at = event?.timeStamp;
  return at > 0 && at <= now ? at : now;
}

export function walkTrail(save, restore) {
  const steps = [];
  return {
    mark(at) {
      if (steps.length >= 240) steps.shift();   // by count: one frame may stand for many seconds
      steps.push([at, save()]);
    },
    back(at, clock, id) {
      let k = steps.length - 1;
      while (k >= 0 && steps[k][0] > at) k--;
      if (!(clock - at > WALK_LATE_MS) || k < 0) return clock;
      const [time, state] = steps[k];
      restore(state, id); steps.length = k;
      return time;
    },
    clear() { steps.length = 0; },
  };
}

export const WALK_ESCAPE_HOLDERS = 'dialog[open],#guestRoomCard:not([hidden]),.cw-room-card:not([hidden])';

export function walkEscape(event, doc = globalThis.document) {
  if (!event || event.key !== 'Escape' || event.defaultPrevented) return false;
  if (event.target?.closest?.('input,select,textarea')) return false;
  return !doc?.querySelector?.(WALK_ESCAPE_HOLDERS);
}

/* Walking on a phone takes two thumbs: one on the pad, one that looks round. Each control follows
   the finger that went down on it, whatever else touches the screen.
   walkFinger(event, id): the finger this event is about, a touch or the mouse itself: the first
   that changed, or the one of that id (fingerId), null when this event is about another one. */
export const fingerId = (finger) => finger?.identifier ?? -1;

export function walkFinger(event, id = null) {
  if (!event?.changedTouches) return event && (id === null || id === -1) ? event : null;
  for (const touch of event.changedTouches) if (id === null || touch.identifier === id) return touch;
  return null;
}

/* Where a walk begins (launch round 5). The eye stays 60 cm back from what stands at eye height
   straight ahead (keepSight in ui/approved-viewer.mjs, guestKeepSight in
   render/guest-presentation.mjs), so a walk that began facing a wall, glazing or a wardrobe
   nearer than that could not step forward until the walker turned, and nothing told the walker
   so: a designer's camera a step from a wall, an interior view turned until it faced a wall. Each
   of the three walks now begins able to walk ahead: where its heading has less than WALK_ROOM of
   way to walk, it turns, the least it must (a sixteenth of a turn at a time, one way then the
   other), to a heading that has; with none (a closet), to the most open one. It keeps its place,
   and the 60 cm and the pace stay as they are.

   walkReach(from, yaw, move): how far a walker at `from` ({x, y, z}, y its floor) walks straight
   along yaw (forward is (-sin, -cos)), up to WALK_ROOM, in strides of WALK_STRIDE taken as its walk
   takes them: move(at, to, yaw) is where the stride lands ({x, z} and y, the floor there), or null
   where the walk stops it (a wall, a piece, the eye's 60 cm, a riser too high).
   walkHeading(from, yaw, move): the heading the walk begins on. */
export const WALK_ROOM = 0.5, WALK_STRIDE = 0.1, WALK_TURNS = 16;

export function walkReach(from, yaw, move, { need = WALK_ROOM, stride = WALK_STRIDE } = {}) {
  const dx = -Math.sin(yaw), dz = -Math.cos(yaw);
  let at = { x: from.x, y: from.y, z: from.z }, reach = 0;
  while (reach < need - 1e-9) {
    const next = move(at, { x: at.x + dx * stride, z: at.z + dz * stride }, yaw);
    const gone = next ? (next.x - from.x) * dx + (next.z - from.z) * dz : reach;
    if (!(gone > reach + stride / 2)) break;
    reach = gone;
    at = { x: next.x, y: Number.isFinite(next.y) ? next.y : at.y, z: next.z };
  }
  return reach;
}

export function walkHeading(from, yaw, move, { need = WALK_ROOM, turns = WALK_TURNS, stride = WALK_STRIDE } = {}) {
  const room = (heading) => walkReach(from, heading, move, { need, stride });
  let best = yaw, most = room(yaw);
  if (most >= need - 1e-9) return yaw;
  for (let k = 1; k <= turns / 2; k++) {
    for (const side of 2 * k === turns ? [1] : [1, -1]) {
      const turned = yaw + side * k * 2 * Math.PI / turns, heading = Math.atan2(Math.sin(turned), Math.cos(turned)), reach = room(heading);
      if (reach >= need - 1e-9) return heading;
      if (reach > most + 1e-9) { most = reach; best = heading; }
    }
  }
  return best;
}

/* Where a tap-walk ends (audit FM-20 / FV-8). A tap on the floor walks there, stopped WALL_GAP
   short of a wall just beyond the point (stopShort in ui/approved-viewer.mjs), but a walk held up
   on its way (a door jamb, a piece, the eye's 60 cm) or tapped at a wall's foot ended where it
   stood, and on a phone the view was then a wall a few centimetres off. A tap-walk of the approved
   model and of the designer's (createWalker) now ends able to see: where less than WALK_END_CLEAR
   stands open straight ahead of the eye, it turns, smoothly, to the most open way: of the sixteen
   headings, the one whose view is open farthest across the lens (straight ahead and
   WALK_END_SPREAD either side, the nearest of the three, each counted up to WALK_END_VIEW), the
   least turn of equals (its own heading where none sees more). A walk that begins already has as much
   ahead of it (walkHeading: half a metre to walk past the eye's 60 cm). The place, the pace and
   what stops a walker stay as they are.

   walkEndHeading(yaw, open): open(heading) is how far the eye sees along it (forward is
   (-sin, -cos)), Infinity where nothing stands in the way. */
export const WALK_END_CLEAR = 1, WALK_END_VIEW = 3, WALK_END_SPREAD = .45;

export function walkEndHeading(yaw, open, { clear = WALK_END_CLEAR, view = WALK_END_VIEW, spread = WALK_END_SPREAD, turns = WALK_TURNS } = {}) {
  const far = heading => { const d = Number(open(heading)); return Number.isNaN(d) ? 0 : Math.min(view, Math.max(0, d)); };
  if (far(yaw) >= clear - 1e-9) return yaw;
  const lens = heading => Math.min(far(heading), far(heading - spread), far(heading + spread));
  let best = yaw, most = lens(yaw);
  for (let k = 1; k <= turns / 2; k++) {
    for (const side of 2 * k === turns ? [1] : [1, -1]) {
      const turned = yaw + side * k * 2 * Math.PI / turns, heading = Math.atan2(Math.sin(turned), Math.cos(turned)), seen = lens(heading);
      if (seen > most + 1e-9) { most = seen; best = heading; }
    }
  }
  return best;
}

/* The light a view inside the approved model is drawn in (owner's walk, 2026-12-08). The open
   sky's image light lit the rooms as well: walking into a villa's living room, its polished
   floor mirrored the sky's blue and its walls took a blue grey. Inside a storey the room's own
   light does instead (render/realism.mjs roomRadiance, createSky indoor): 'room'. Inside: under
   a ceiling the view draws (the walk's or the interior view's: shown), between that storey's
   floor and ceiling (y0 < y < y1), over its floors (rects, [x0, z0, x1, z1] in plan, edges
   included: a storey's slab comes in pieces, and the walk starts on the centre line of the
   entrance, where two of them meet; an open courtyard is none of them). Anywhere else, and
   every view from outside: 'sky'. */
export function viewLight(at, storeys) {
  const inside = (storeys || []).some((s) => s && s.shown && at.y > s.y0 && at.y < s.y1
    && (s.rects || []).some(([x0, z0, x1, z1]) => at.x >= x0 && at.x <= x1 && at.z >= z0 && at.z <= z1));
  return inside ? 'room' : 'sky';
}

/* The top of the room the interior view frames (live, 2026-12-08, the owner's warehouse). A room
   is as tall as what is drawn in it, so an open zone with nothing in it (no walls, no racks) was
   only its floor slab, and the eye stood 0.25 m above it, with the lamp on the floor. A room
   lower than a person takes its storey's top instead, when the storey stands a person's height
   above it: the eye 1.6 m up and the lamp under the storey's top, as in every walled room. */
export const PERSON_HEIGHT = 1.8;
export function interiorTop(minY, maxY, storeyTop) {
  return maxY - minY < PERSON_HEIGHT && Number.isFinite(storeyTop) && storeyTop - maxY >= PERSON_HEIGHT
    ? storeyTop : maxY;
}

// Bind the real headset handlers to the active rig. The model can be replaced after setup.
export function stationaryControls({THREE, renderer, camera, player, vr, modelRef}){
  function camWorld(){
    const v=new THREE.Vector3();
    (renderer.xr.isPresenting?renderer.xr.getCamera():camera).getWorldPosition(v);
    return v;
  }
  function vrRotate(a){
    const c=camWorld();
    player.position.sub(c);
    player.position.applyAxisAngle(new THREE.Vector3(0,1,0),a);
    player.position.add(c);
    player.rotation.y+=a;
  }
  // A mesh hit may be a wall, the roof, furniture or water. The legacy model
  // has no verified walkable surface. Only AR may move the tabletop model.
  function vrTeleport(){
    if(!modelRef()||vr.mode!=='ar'||!vr.maq)return;
    const c=camWorld(),q=new THREE.Quaternion();
    renderer.xr.getCamera().getWorldQuaternion(q);
    const e=new THREE.Euler().setFromQuaternion(q,'YXZ');
    vr.maq.position.set(c.x-Math.sin(e.y)*.9,Math.max(c.y-.85,.2),c.z-Math.cos(e.y)*.9);
  }
  function vrStep(dt){
    const s=renderer.xr.getSession(); if(!s||!Number.isFinite(dt)) return;
    dt=Math.max(0,Math.min(.05,dt));
    vr.turnCool=Math.max(0,vr.turnCool-dt);
    /* وضع الماكيت: العصي تدير المجسّم وتكبّره بدل أن تحرّكك */
    if(vr.mode==='ar'){
      for(const src of s.inputSources){
        const gp=src.gamepad; if(!gp||!vr.maq) continue;
        const a=gp.axes, ax=(a.length>2?a[2]:a[0])||0, ay=(a.length>3?a[3]:a[1])||0;
        const dz=v=>Math.abs(v)<0.18?0:v;
        if(src.handedness==='right'){
          if(dz(ax)) vr.maq.rotation.y -= dz(ax)*1.4*dt;
          if(dz(ay)) vr.maq.scale.multiplyScalar(1 - dz(ay)*0.9*dt);
        }else{
          if(dz(ay)) vr.maq.position.y -= dz(ay)*0.5*dt;   // ارفع/اخفض الماكيت
          if(dz(ax)) vr.maq.position.x += dz(ax)*0.5*dt;
        }
      }
      return;
    }
    // Rotation about the headset preserves the eye position. No joystick
    // translation, jumping floors, flight or teleport until there is a navmesh.
    for(const src of s.inputSources){
      if(src.handedness!=='right'||!src.gamepad)continue;
      const axes=src.gamepad.axes,tx=axes.length>2?axes[2]:axes[0];
      if(!Number.isFinite(tx)||Math.abs(tx)<=.18||Math.abs(tx)>1)continue;
      if(vr.snap){
        if(Math.abs(tx)>.7&&vr.turnCool<=0){vrRotate(-Math.sign(tx)*Math.PI/6);vr.turnCool=.28;}
      }else vrRotate(-tx*1.6*dt);
      break;
    }
  }
  return {camWorld,vrRotate,vrTeleport,vrStep};
}

/* A step stopped by a corner. The body is a square that moves along each axis on its own, so a
   walker pressing straight on against the last few centimetres of a table or a door's jamb stood
   there for good (the owner's own block, 28 Dec 2026: a console 4 cm into the way to the stair).
   Where going up to WALK_ASIDE to one side lets the walker pass, the step goes that way instead,
   at the pace it had, as a person steps round a table their shoulder would touch. It is half the
   body's width: what stands before the walker's middle, a wall beside a door too, stops it.
   from, to: the step asked for; next: where it got ({x, z}); hit(x, z): a walker there touches
   something. A step the eye's distance has cut to one axis (to.blocked: keepSight, guestKeepSight) is
   not the way the walker asked for: stepping aside from it undid the step before, and the picture
   shook at a door's jamb for as long as the key was held. */
export const WALK_ASIDE = .28, WALK_PAST = .3;
export function stepAside(from, to, next, hit) {
  const dx = to.x - from.x, dz = to.z - from.z, onX = Math.abs(dx) >= Math.abs(dz);
  const [ahead, side] = onX ? [dx, dz] : [dz, dx], length = Math.hypot(dx, dz);
  if (!length || to.blocked || (onX ? next.x !== from.x : next.z !== from.z) || Math.abs(side) > Math.abs(ahead) / 2) return next;
  const at = (go, aside) => onX ? [from.x + go, from.z + aside] : [from.x + aside, from.z + go];
  const sign = Math.sign(ahead), ways = (side ? [Math.sign(side)] : [1, -1]);
  const open = new Set(ways);
  for (let aside = .025; aside <= WALK_ASIDE + 1e-9 && open.size; aside += .025) for (const way of ways) {
    if (!open.has(way)) continue;
    if (hit(...at(0, way * aside))) { open.delete(way); continue; }
    let past = true;
    for (let go = Math.abs(ahead); past && go < WALK_PAST + .05; go += .05) past = !hit(...at(sign * go, way * aside));
    if (!past) continue;
    const [x, z] = at(0, way * Math.min(length, aside));
    return { ...next, x, z };
  }
  return next;
}
