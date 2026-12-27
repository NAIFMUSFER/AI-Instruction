// A modal dialog takes every press of the page. When the part of the page it stands in goes off
// screen (another step, the 3D studio, a sign-out) it stays modal with nothing to see, and the
// page answers no press until it is loaded again. Whatever hides a part of the page closes what is
// open in it first, here. dataset.held: closed by the page, not by the member, so a question keeps
// the answer he was still typing and opens again with it (ui/brief-decisions.mjs).
export function closeDialogsIn(part){
  for(const dialog of part?.querySelectorAll?.('dialog[open]')||[]){dialog.dataset.held='true';dialog.close();}
}
