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

export const WALK_ESCAPE_HOLDERS = 'dialog[open],#guestRoomCard:not([hidden]),.cw-room-card:not([hidden])';

export function walkEscape(event, doc = globalThis.document) {
  if (!event || event.key !== 'Escape' || event.defaultPrevented) return false;
  if (event.target?.closest?.('input,select,textarea')) return false;
  return !doc?.querySelector?.(WALK_ESCAPE_HOLDERS);
}
