"use strict";
// SVG elements for the screens that draw: the catalog's diagram (ontology.js) and a flow
// (flowmap.js, flows.js). As el() makes HTML: a child that is text is a text node.

const SVG = "http://www.w3.org/2000/svg";

function svg(tag, attrs = {}, ...children) {
  const e = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v);
  }
  e.append(...children.filter((c) => c !== null && c !== undefined));
  return e;
}
