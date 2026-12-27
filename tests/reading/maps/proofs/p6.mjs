const A='/home/user/wt/r1/public/app/';const L=await import(A+'core/plot-rules.mjs');
const req=(w,d,n,u)=>[['site_width_m',w],['site_depth_m',d],['level_count',n],...(u?[['unit_count',u]]:[])].map(([metric,expected])=>({metric,expected,confirmed:true,source:'requested'}));
for(const [b,r,place] of [
 ['فيلا دورين فيها مجلس وصالة',req(13,20,2),'front_setback'],
 ['فيلا دورين فيها مجلس وصالة، وبيت جارنا ارتداده 6 م من كل الجهات',req(13,20,2),'front_setback'],
 ['فيلا دورين فيها مجلس وصالة، والحديقة العامة خلفنا شارعها 30 م من الشمال',req(13,20,2),'front_setback']]){
  const plot=L.plotCommand({placement:place});const v=L.plotPreflight({brief:b,requirements:r,plot});
  console.log(b,'\n  read:',JSON.stringify(L.briefPlot(b)),'\n  ',v?'REFUSED '+v.code+' '+(v.message||''):'starts');}
