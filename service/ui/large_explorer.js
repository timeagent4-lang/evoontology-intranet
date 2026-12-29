/* Local extension for a single, large, offline publication.
     Index everything, draw only a bounded neighborhood when the graph is visible. */
  var allGraph=DATA.content, items=new Map(), adjacent=new Map(), byRecord=Object.create(null);
  var activeRoot='', page=0, step=6, trail=[], questionSet=null, pageCount=1;
  allGraph.nodes.concat(allGraph.edges).forEach(function(x) {
    var d=x.data;items.set(d.id,x);
    if(d.record_id)byRecord[d.record_id]=d.id;
    if(d.source)[d.source,d.target].forEach(function(id){
      if(!adjacent.has(id))adjacent.set(id,[]);
      adjacent.get(id).push(d.id);
    });
  });
  recordIndex=byRecord;
  var firstTerm=allGraph.nodes.find(function(n){return n.data.family==='term';}).data.id;
  var nativeInit=initGraph, nativeView=showView, nativeNode=showNodeDetail, nativeEdge=showEdgeDetail;
  var nativeI18n=applyI18n, originalReset=resetView;
  var bar=el('div','local-bar'), back=el('button'), picker=el('select'), prev=el('button'), next=el('button'), count=el('small');
  $('#view-content').prepend(bar);
  bar.append(back,picker,prev,count,next);
  function updateLocalText(){
    back.textContent=words('← 上一项','← Back');prev.textContent=words('上一页','Prev');next.textContent=words('下一页','Next');
    picker.setAttribute('aria-label',words('切换中心对象','Choose central object'));
    count.textContent=(page+1)+' / '+pageCount;
    back.disabled=!trail.length;prev.disabled=page===0;next.disabled=page+1>=pageCount;
    $('#hint-bar').textContent=words('局部图谱 · 每页最多 6 条直接关联。切换中心对象或搜索全部记录，双击节点继续浏览。','Local graph · Up to 6 direct links per page. Search all records or double-click a node to explore it.');
    $('#btn-expand-all').textContent=words('展开本页','Expand page');
    $('#btn-collapse-all').textContent=words('收起本页','Collapse page');
    $('#legend .glass-title').textContent=words('全部记录','All records');
  }
  function pickList(){
    var ids=questionSet || allGraph.nodes.filter(function(x){return x.data.family==='term';}).map(function(x){return x.data.id;});
    if(!ids.includes(activeRoot))ids=[activeRoot].concat(ids);
    var frag=document.createDocumentFragment();
    ids.forEach(function(k,i){
      var d=items.get(k).data;
      var o=el('option','',(i+1)+' / '+ids.length+'  ·  '+(d.label||d.kind||d.family)+'  ·  '+(d.record_id||k));
      o.value=k;frag.appendChild(o);
    });picker.replaceChildren(frag);picker.value=activeRoot;
  }
  function sliceGraph(id){
    var vertices=new Map(), lines=new Map();
    function include(key){
      var entry=items.get(key);if(!entry)return;
      var d=entry.data;
      if(!d.source){vertices.set(d.id,entry);return;}
      if(lines.has(key))return;
      lines.set(key,entry);include(d.source);include(d.target);
    }
    include(id);
    var links=adjacent.get(id)||[];
    pageCount=Math.max(1,Math.ceil(links.length/step));page=Math.max(0,Math.min(page,pageCount-1));
    links.slice(page*step,(page+1)*step).forEach(include);
    return {nodes:Array.from(vertices.values()),edges:Array.from(lines.values())};
  }
  function browse(id,offset,question,remember){
    if(!items.has(id))return;
    if(remember && activeRoot && (id!==activeRoot||page!==offset||questionSet!==question)){
      trail.push([activeRoot,page,questionSet]);if(trail.length>60)trail.shift();
    }
    activeRoot=id;page=offset||0;questionSet=question||null;
    if(cy){cy.destroy();cy=null;window.__cy=null;}
    lastDetail=null;tooltip.hidden=true;
    DATA.content=sliceGraph(id);
    try{nativeInit();}finally{DATA.content=allGraph;recordIndex=byRecord;}
    if(!cy)return;
    if(labelToggleOn)cy.edges().addClass('label-on');
    var target=cy.getElementById(id);
    if(target.isNode())target.addClass('local-root');
    if(target.isEdge())showEdgeDetail(target);else showNodeDetail(target);
    pickList();updateLocalText();
  }
  back.onclick=function(){var old=trail.pop();if(old)browse(old[0],old[1],old[2],false);};
  picker.onchange=function(){browse(this.value,0,questionSet,true);};
  prev.onclick=function(){browse(activeRoot,page-1,questionSet,false);};
  next.onclick=function(){browse(activeRoot,page+1,questionSet,false);};
  STYLE.push({selector:'node.local-root',style:{'border-color':'#2451b5','border-width':3}});
  runLayout=function(){
    if(!cy)return;
    var center=cy.getElementById(activeRoot);
    var nodes=cy.nodes().not('[family="anchor"]').filter(function(n){return n.id()!==activeRoot;});
    cy.batch(function(){
      if(center.isNode())center.position({x:0,y:0});
      var stack=Math.ceil(nodes.length/2);
      nodes.forEach(function(n,i){
        var col=i%2,slots=col?Math.floor(nodes.length/2):stack;
        n.position({x:(col?1:-1)*(center.isNode()?335:185),y:(Math.floor(i/2)-(slots-1)/2)*148});
      });
    });
    syncAnchors();fitGraphToCenter(cy,24);
    if(cy.zoom()>1.18){cy.zoom(1.18);cy.center();}
  };
  settleGraphGeometry=runLayout;layoutSatellites=function(){};
  showView=function(name){
    nativeView(name);
    if(name==='content'&&!cy)browse(firstTerm,0,null,false);
  };
  function addJump(d){
    if(d.id===activeRoot||!items.has(d.id))return;
    var actions=$('#detail-body .detail-actions');
    if(!actions)return;
    var jump=el('button','',words('查看直接关联','Explore links'));
    jump.onclick=function(){browse(d.id,0,null,true);};actions.prepend(jump);
  }
  showNodeDetail=function(n){nativeNode(n);addJump(n.data());};
  showEdgeDetail=function(e){nativeEdge(e);addJump(e.data());};
  focusElement=function(id){
    if(!items.has(id))return;
    if(!familyVisible[items.get(id).data.family]&&items.get(id).data.family in familyVisible)familyVisible[items.get(id).data.family]=true;
    relationsVisible=true;refsVisible=true;syncFilterBoxes();
    showView('content');browse(id,0,null,true);
  };
  focusQuestion=function(question){
    var ids=Array.from(new Set((question.object_ids||[]).map(function(id){return byRecord[id]||id;}).filter(function(id){return items.has(id);})));
    if(!ids.length)return;
    showView('content');browse(ids[0],0,ids,true);
  };
  resetView=function(){
    trail=[];originalReset();browse(firstTerm,0,null,false);
  };
  applyI18n=function(){nativeI18n();updateLocalText();};
  searchNodes=function(query){
    var q=query.toLowerCase().trim();if(!q)return [];
    var exact=[],prefix=[],other=[];
    items.forEach(function(x){
      var d=x.data;if(!d.record_id)return;
      var fields=[d.record_id,d.label].concat(d.search||[]).map(function(s){return String(s||'').toLowerCase();});
      if(fields.includes(q))exact.push(d);
      else if(fields.some(function(s){return s.startsWith(q);}))prefix.push(d);
      else if(fields.some(function(s){return s.includes(q);}))other.push(d);
    });return exact.concat(prefix,other).slice(0,50);
  };
