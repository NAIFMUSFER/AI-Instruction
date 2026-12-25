// The line for an account that an email link opened, in the signed-in workspace.
// app/boot/engine-guard.js (LINK_KEY) leaves the account's id for this tab when a link opens it.
// It is read once, and nothing is said unless it is the account open here: the person may have
// left the link's account and signed in with his own.
const KEY='acs_link_account';

// ``user``: the open account. ``said``: the workspace's own line, which follows. '' when no
// link opened this account.
export function linkedAccountLine(user,said){
  let linked=null;try{linked=sessionStorage.getItem(KEY);sessionStorage.removeItem(KEY);}catch(e){}
  return linked&&linked===user?.id?'دخلت من الرابط بحساب \u2068'+(user.email||'بلا بريد')+'\u2069. '+said:'';
}
