"""Viewport-following header for expanded grids inside an outer scroller."""

EXPANDED_GRID_HEADER_JAVASCRIPT = '''
function followExpandedGridHeader(root, data) {
  if (!data.sticky_header || data.max_height !== 0) return undefined;
  const table=root.querySelector('table'), scroll=table?.parentElement;
  if (!table?.tHead) return undefined;
  const head=table.tHead, cells=Array.from(head.rows[0].cells), ancestors=[];
  // Walk through the component shadow host to the native sidebar scroller.
  let node=scroll;
  while(node) {
    ancestors.push(node);
    node=node.parentElement ?? node.getRootNode()?.host;
  }
  let frame=null, disposed=false;
  const update=()=>{
    frame=null;
    if(disposed || !table.isConnected)return;
    let top=0;
    for(const ancestor of ancestors) {
      if(/auto|scroll|hidden|clip/.test(getComputedStyle(ancestor).overflowY))
        top=Math.max(top,ancestor.getBoundingClientRect().top+ancestor.clientTop);
    }
    const rect=table.getBoundingClientRect(), height=head.getBoundingClientRect().height;
    const offset=Math.min(Math.max(0,top-rect.top),Math.max(0,rect.height-height));
    for(const cell of cells)cell.style.transform=`translateY(${offset}px)`;
  };
  const schedule=()=>{if(!disposed && frame===null)frame=requestAnimationFrame(update);};
  // WebKit can paint sticky body cells over a transformed table row group.
  cells.forEach((cell,index)=>{cell.style.zIndex=index===0?'3':'2';});
  // A scroll in the shadow root need not propagate to the document.
  for(const ancestor of ancestors)ancestor.addEventListener('scroll',schedule,{passive:true});
  window.addEventListener('scroll',schedule,{passive:true,capture:true});
  window.addEventListener('resize',schedule,{passive:true});
  const observer=new ResizeObserver(schedule);
  observer.observe(table);
  for(const ancestor of ancestors)observer.observe(ancestor);
  update();
  return ()=>{
    if(disposed)return;disposed=true;
    if(frame!==null)cancelAnimationFrame(frame);
    observer.disconnect();
    for(const ancestor of ancestors)ancestor.removeEventListener('scroll',schedule);
    window.removeEventListener('scroll',schedule,true);
    window.removeEventListener('resize',schedule);
    for(const cell of cells){cell.style.transform='';cell.style.zIndex='';}
  };
}
'''
