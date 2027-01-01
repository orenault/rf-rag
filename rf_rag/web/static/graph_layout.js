"use strict";

// No layout engine: the server assigns each definition to one column.
// Draw with DOM text nodes only; an imported name is never markup.
function svgElement(tag, attributes = {}, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k,v] of Object.entries(attributes)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
}

function graphLines(text, width, measure) {
  const rows = [];
  let value = "";
  for (const word of text.split(/\s+/)) {
    if (value && measure(value + " " + word) > width) {
      rows.push(value);
      value = "";
    }
    value += (value ? " " : "") + word;
    if (measure(value) > width) {
      let chunk = "";
      for (const ch of value) {
        if (chunk && measure(chunk + ch) > width) {
          rows.push(chunk);
          chunk = "";
        }
        chunk += ch;
      }
      value = chunk;
    }
    if (rows.length >= 3) break;
  }
  if (rows.length < 3) return [...rows, value];
  const last = Array.from(rows[2]);
  while (last.length && measure(last.join("") + "…") > width) last.pop();
  return [...rows.slice(0,2), last.join("") + "…"];
}

function graphHeading(col) {
  if (col.label === "callLevel" && col.distance === 1) return t("directCalls");
  const level = col.distance > 1 ? " · " + col.distance : "";
  return t(col.label) + level;
}

function drawColumns(result, mode) {
  const colors = {
    project: ["#eef2f6","#334e68"], suite: ["#f4efff","#8055b8"],
    testcase: ["#e8effb","#3166b8"], library: ["#e3f5ef","#00816d"],
    local: ["#fffaef","#b36816"]
  };
  const ctx = document.createElement("canvas").getContext("2d");
  const measure = s => ctx.measureText(s).width;
  const incoming = new Map();
  for (const edge of result.links) {
    if (!incoming.has(edge.target)) incoming.set(edge.target, []);
    incoming.get(edge.target).push(...edge.sites);
  }
  const position = new Map();
  const columns = result.layouts[mode].map((col, index) => {
    const w = ({projectLabel:112, suite:124, testcase:154})[col.label] || 212;
    const nodes = col.ids.map(id => {
      const n = definition(id), sites = incoming.get(id) || [];
      const prefix = col.label === "features" && sites.find(s => s.prefix)?.prefix;
      const title = (prefix ? prefix + " " : "") + n.name;
      const roles = [...new Set(sites.map(s => s.role).filter(r => r !== "call"))];
      const repo = n.kind === "project" && n.source.split(" · ")[0].replace(/\\/g,"/").split("/").filter(Boolean).pop();
      const detail = [roles.map(t).join(" / "), repo !== n.name && repo, n.parent, n.version]
        .filter(Boolean).join(" · ");
      ctx.font = "600 15px Segoe UI, sans-serif";
      const lines = graphLines(title, w - 24, measure);
      ctx.font = "12px Segoe UI, sans-serif";
      const sub = detail ? graphLines(detail, w - 20, measure) : [];
      const box = {id, n, index, w, lines, sub, h: 22 + lines.length * 19 + sub.length * 15};
      position.set(id,box);
      return box;
    });
    const h = nodes.reduce((sum,n) => sum + n.h + 14, 0) - 14;
    return {col, nodes, w, h};
  });
  const svg = svgElement("svg", {class:"columns", "font-family":"Segoe UI, sans-serif",
    "text-anchor":"middle", fill:"#142d37", "aria-label":t("graph")});
  const marker = svgElement("marker",{id:"callArrow", viewBox:"0 0 8 8", refX:8, refY:4,
    markerWidth:7, markerHeight:7, orient:"auto-start-reverse"});
  marker.append(svgElement("path",{d:"M0 0 L8 4 L0 8 Z",fill:"#486976"}));
  const defs = svgElement("defs");
  defs.append(marker);
  svg.append(defs);
  const height = Math.max(130, ...columns.map(c => c.h));
  // Keep the first calls in view even when a later column has many more nodes.
  const first = columns.find(c => c.col.distance === 1 && c.col.label === "callLevel") ||
                columns.find(c => c.col.label === "features" && c.nodes.length);
  const anchor = Math.min(height, first?.h || height);
  // Long links cross intermediate columns in a clear lane above the cards.
  const bridges = result.links.filter(e => Math.abs(position.get(e.caller).index -
                                                     position.get(e.target).index) > 1);
  const top = 56 + Math.min(bridges.length, 8) * 9;
  let x = 6;
  for (const {col, nodes, w, h} of columns) {
    const center = x + w / 2;
    const head = graphHeading(col);
    svg.append(svgElement("rect", {x:x-5, y:3, width:w+10, height:top+height+6,
      rx:9, fill:"#edf3f5", "fill-opacity":.66}));
    svg.append(svgElement("text",{x:center, y:25, "font-size":14, "font-weight":600,
      fill:"#365363"},head));
    svg.append(svgElement("line", {x1:x+5, x2:x+w-5, y1:37, y2:37, stroke:"#c4d6db"}));
    if (!nodes.length) svg.append(svgElement("text",{x:center, y:top+height/2, fill:"#647d86"},"—"));
    let y = top + Math.max(0, Math.min((anchor-h)/2, 150));
    for (const n of nodes) {
      Object.assign(n, {x,y,cy:y+n.h/2});
      y += n.h + 14;
    }
    x += w + 54;
  }
  svg.setAttribute("viewBox", "0 0 " + (x-48) + " " + (top+height+16));
  const edges = svgElement("g", {fill:"none", stroke:"#486976", "stroke-width":1.6});
  const cards = svgElement("g");
  svg.append(edges,cards);
  for (const edge of result.links) {
    const a = position.get(edge.caller), b = position.get(edge.target);
    const delta = b.index-a.index, sign = delta < 0 ? -1 : 1;
    const x1 = a.x+(sign>0 ? a.w : 0), x2 = b.x+(sign>0 && delta ? 0 : b.w);
    const y1 = a.cy, y2 = b.cy;
    const middle = (x1+x2)/2;
    const lane = 46 + bridges.indexOf(edge) % 8 * 9;
    let d = "M" + x1 + " " + y1;
    if (!delta) {
      const gutter = x1 + 20;
      d += y1 === y2
        ? " c36 -35 36 35 0 10"
        : " H"+gutter+" V"+y2+" H"+x2;
    } else if (Math.abs(delta)>1) {
      d += " H"+(x1+sign*16)+" V"+lane+" H"+(x2-sign*16)+" V"+y2+" H"+x2;
    } else {
      d += " C"+middle+" "+y1+" "+middle+" "+y2+" "+x2+" "+y2;
    }
    const path = svgElement("path",{d, class:"flowchart-link", "data-id":edge.key,
      "marker-end":"url(#callArrow)", "stroke-linejoin":"round"});
    if (edge.kind === "contains") path.setAttribute("stroke-dasharray","4 4");
    edges.append(path);
    if (edge.sites.length > 1) {
      const label = svgElement("g",{class:"edgeLabel", "data-edge":edge.key, stroke:"none"});
      const cx = delta ? middle : x1+20;
      const cy = Math.abs(delta)>1 ? lane : (y1+y2)/2;
      label.append(svgElement("circle",{cx,cy,r:10,fill:"#fff",stroke:"#b8cbd1"}),
                   svgElement("text",{x:cx,y:cy+4,"font-size":12,"font-weight":600,
                                      fill:"#334e68"},edge.sites.length));
      label.onclick = () => inspectLink(edge);
      cards.append(label);
    }
  }
  for (const box of position.values()) {
    const {id,n,x,y,w,h,lines,sub} = box;
    const [fill,stroke] = colors[n.kind] || colors.local;
    const group = svgElement("g", {class:"node","data-node":id});
    group.append(svgElement("title",{},n.name + " · " + path(n)),
      svgElement("rect",{x,y,width:w,height:h,rx:7,fill,stroke,
                         "stroke-width":id === result.focus ? 5 : 2}));
    lines.forEach((text,i) => group.append(svgElement("text",{x:x+w/2,y:y+25+i*19,
      "font-size":15,"font-weight":600},text)));
    sub.forEach((text,i) => group.append(svgElement("text",{x:x+w/2,y:y+24+lines.length*19+i*15,
      "font-size":12, fill:"#445f6c"},text)));
    cards.append(group);
  }
  return svg;
}
