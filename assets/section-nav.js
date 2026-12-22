/* Tab keyboard navigation; screen state is controlled by Dash callbacks. */
(() => {
 document.addEventListener('keydown', event => {
  const tab=event.target.closest('.hero-links [role="tab"]');
  if(!tab || !['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
  const tabs=[...document.querySelectorAll('.hero-links [role="tab"]')];
  let index=tabs.indexOf(tab);
  index=event.key==='Home'?0:event.key==='End'?tabs.length-1:(index+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;
  event.preventDefault();tabs[index].focus();tabs[index].click();
 });
 const observer=new MutationObserver(records=>{
  if(records.some(r=>r.type==='attributes' && r.target.id==='dashboard-root')){
   requestAnimationFrame(()=>dispatchEvent(new Event('resize')));
   setTimeout(()=>dispatchEvent(new Event('resize')),180);
  }
 });
 observer.observe(document.documentElement,{subtree:true,attributes:true,attributeFilter:['class']});
})();
