from pathlib import Path
import json
base = Path(__file__).resolve().parent

def patch(s):
    def replace(a,b):
        nonlocal s
        assert s.count(a)==1,(a,s.count(a))
        s=s.replace(a,b)
    def data(html):
        return html.split('window.EVO_DATA = ',1)[1].split(';\n</script>',1)[0]
    payload=data(s)
    d=json.loads(payload)
    assert len(d['versions'])==1
    content=next(iter(d['versions'].values()))['content']
    if len(content['nodes'])<=300:return s
    replace('  /* ================= boot ================= */',(base/'large_explorer.js').read_text(encoding='utf8'))
    replace("    initGraph();\n  } catch (err) {","    // Defer Cytoscape until the graph tab is requested.\n  } catch (err) {")
    replace("return 'en'; // every new page open defaults to English; ?lang=zh opts into Chinese","return 'zh'; // Local bilingual report")
    replace("    cy.on('dbltap', 'node[family=\"term\"]', function (event) {\n      toggleExpand(event.target.id());","    cy.on('dbltap', 'node', function (event) {\n      var id=event.target.id(); if(id!==activeRoot)focusElement(id);else if(event.target.data('family')==='term')toggleExpand(id);")
    replace("      elements: { nodes: nodes, edges: edges },\n      style: STYLE,\n      minZoom: 0.12,", "      elements: { nodes: nodes, edges: edges },\n      style: STYLE, layout:{name:'preset',fit:false},\n      minZoom: 0.06,")
    replace('</head>',"""<style id="local-neighborhood-v1">
    #view-content {grid-template-rows:auto minmax(0,1fr) auto}
    #cy-wrap {grid-row:2;margin:4px 10px 0}
    .local-bar {grid-row:1;min-width:0}
    #hint-bar {grid-row:3;font-size:13px}
    .local-bar {display:flex;align-items:center;gap:7px;padding:9px 12px;background:#f7f9fc;border-bottom:1px solid #d5dce6}
    .local-bar select {min-width:0;flex:1;font-size:14px;border-radius:7px;border:1px solid #c7d3e3;background:white;padding:6px}
    .local-bar button {padding:6px 10px;white-space:nowrap;border:1px solid #d6deea;background:white;border-radius:7px}
    .local-bar button:disabled {opacity:.4;cursor:default}
    .local-bar small {white-space:nowrap}
    #graph-actions{top:6px;right:6px}
    #primary-pane {left:206px;top:58px}
    #legend,#filters {width:184px;left:10px;padding:10px;font-size:12px}
    #legend{top:10px}#filters{bottom:10px}
    #filters label,#legend .lg-item {font-size:12px}
    #search-results {max-height:48vh;overflow:auto}
    @media(max-width:1200px),(max-height:780px){
     #legend{display:none} #primary-pane{left:0;bottom:70px}
     #filters{left:6px;right:6px;width:auto;bottom:6px;display:flex;flex-direction:row;flex-wrap:wrap;gap:6px 12px}
     #filters .glass-title{display:none} #filters label.subtle{padding:0;border:none}
    }
    @media(max-width:800px){
     #view-content {min-height:520px!important}
     #primary-pane {bottom:94px} .local-bar{flex-wrap:wrap}.local-bar select{order:-1;flex-basis:100%}
     #graph-actions button{font-size:12px;padding:4px 6px}
    }
    </style></head>""")
    assert data(s)==payload
    return s
