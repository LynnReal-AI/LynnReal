#!/usr/bin/env node
var __create = Object.create;
var __defProp = Object.defineProperty;
var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
var __getOwnPropNames = Object.getOwnPropertyNames;
var __getProtoOf = Object.getPrototypeOf;
var __hasOwnProp = Object.prototype.hasOwnProperty;
var __esm = (fn2, res, err2) => function __init() {
  if (err2) throw err2[0];
  try {
    return fn2 && (res = (0, fn2[__getOwnPropNames(fn2)[0]])(fn2 = 0)), res;
  } catch (e) {
    throw err2 = [e], e;
  }
};
var __commonJS = (cb, mod) => function __require() {
  try {
    return mod || (0, cb[__getOwnPropNames(cb)[0]])((mod = { exports: {} }).exports, mod), mod.exports;
  } catch (e) {
    throw mod = 0, e;
  }
};
var __export = (target, all) => {
  for (var name in all)
    __defProp(target, name, { get: all[name], enumerable: true });
};
var __copyProps = (to, from, except, desc) => {
  if (from && typeof from === "object" || typeof from === "function") {
    for (let key2 of __getOwnPropNames(from))
      if (!__hasOwnProp.call(to, key2) && key2 !== except)
        __defProp(to, key2, { get: () => from[key2], enumerable: !(desc = __getOwnPropDesc(from, key2)) || desc.enumerable });
  }
  return to;
};
var __toESM = (mod, isNodeMode, target) => (target = mod != null ? __create(__getProtoOf(mod)) : {}, __copyProps(
  // If the importer is in node compatibility mode or this is not an ESM
  // file that has been converted to a CommonJS file using a Babel-
  // compatible transform (i.e. "__esModule" has not been set), then set
  // "default" to the CommonJS "module.exports" for node compatibility.
  isNodeMode || !mod || !mod.__esModule ? __defProp(target, "default", { value: mod, enumerable: true }) : target,
  mod
));

// ../../node_modules/.pnpm/fast-json-stable-stringify@2.1.0/node_modules/fast-json-stable-stringify/index.js
var require_fast_json_stable_stringify = __commonJS({
  "../../node_modules/.pnpm/fast-json-stable-stringify@2.1.0/node_modules/fast-json-stable-stringify/index.js"(exports, module) {
    "use strict";
    module.exports = function(data, opts) {
      if (!opts) opts = {};
      if (typeof opts === "function") opts = { cmp: opts };
      var cycles = typeof opts.cycles === "boolean" ? opts.cycles : false;
      var cmp = opts.cmp && /* @__PURE__ */ (function(f) {
        return function(node) {
          return function(a, b) {
            var aobj = { key: a, value: node[a] };
            var bobj = { key: b, value: node[b] };
            return f(aobj, bobj);
          };
        };
      })(opts.cmp);
      var seen = [];
      return (function stringify2(node) {
        if (node && node.toJSON && typeof node.toJSON === "function") {
          node = node.toJSON();
        }
        if (node === void 0) return;
        if (typeof node == "number") return isFinite(node) ? "" + node : "null";
        if (typeof node !== "object") return JSON.stringify(node);
        var i2, out;
        if (Array.isArray(node)) {
          out = "[";
          for (i2 = 0; i2 < node.length; i2++) {
            if (i2) out += ",";
            out += stringify2(node[i2]) || "null";
          }
          return out + "]";
        }
        if (node === null) return "null";
        if (seen.indexOf(node) !== -1) {
          if (cycles) return JSON.stringify("__cycle__");
          throw new TypeError("Converting circular structure to JSON");
        }
        var seenIndex = seen.push(node) - 1;
        var keys = Object.keys(node).sort(cmp && cmp(node));
        out = "";
        for (i2 = 0; i2 < keys.length; i2++) {
          var key2 = keys[i2];
          var value = stringify2(node[key2]);
          if (!value) continue;
          if (out) out += ",";
          out += JSON.stringify(key2) + ":" + value;
        }
        seen.splice(seenIndex, 1);
        return "{" + out + "}";
      })(data);
    };
  }
});

// ../../node_modules/.pnpm/marked@18.1.0/node_modules/marked/lib/marked.esm.js
var marked_esm_exports = {};
__export(marked_esm_exports, {
  Hooks: () => _,
  Lexer: () => R,
  Marked: () => F,
  Parser: () => T,
  Renderer: () => S,
  TextRenderer: () => z12,
  Tokenizer: () => y,
  defaults: () => P,
  getDefaults: () => I,
  lexer: () => Tn,
  marked: () => k,
  options: () => gn,
  parse: () => bn,
  parseInline: () => xn,
  parser: () => Rn,
  setOptions: () => fn,
  use: () => yt,
  walkTokens: () => mn
});
function I() {
  return { async: false, breaks: false, extensions: null, gfm: true, hooks: null, pedantic: false, renderer: null, silent: false, tokenizer: null, walkTokens: null };
}
function W(l3) {
  P = l3;
}
function C(l3) {
  let e = [];
  return (t) => {
    let n = Math.max(0, Math.min(3, t - 1)), s = e[n];
    return s || (s = l3(n), e[n] = s), s;
  };
}
function h(l3, e = "") {
  let t = typeof l3 == "string" ? l3 : l3.source, n = { replace: (s, r) => {
    let o = typeof r == "string" ? r : r.source;
    return o = o.replace(x2.caret, "$1"), t = t.replace(s, o), n;
  }, getRegex: () => new RegExp(t, e) };
  return n;
}
function O(l3, e) {
  if (e) {
    if (x2.escapeTest.test(l3)) return l3.replace(x2.escapeReplace, Re);
  } else if (x2.escapeTestNoEncode.test(l3)) return l3.replace(x2.escapeReplaceNoEncode, Re);
  return l3;
}
function Te(l3) {
  return l3.replace(x2.numericCharacterReference, (e, t, n) => {
    let s = t === void 0 ? Number.parseInt(n, 16) : Number.parseInt(t, 10);
    return s === 0 || s > 1114111 || s >= 55296 && s <= 57343 ? "\uFFFD" : String.fromCodePoint(s);
  });
}
function re(l3) {
  try {
    l3 = encodeURI(l3).replace(x2.percentDecode, "%");
  } catch {
    return null;
  }
  return l3;
}
function se(l3, e) {
  let t = l3.replace(x2.findPipe, (r, o, i2) => {
    let u = false, a = o;
    for (; --a >= 0 && i2[a] === "\\"; ) u = !u;
    return u ? "|" : " |";
  }), n = t.split(x2.splitPipe), s = 0;
  if (n[0].trim() || n.shift(), n.length > 0 && !n.at(-1)?.trim() && n.pop(), e) if (n.length > e) n.splice(e);
  else for (; n.length < e; ) n.push("");
  for (; s < n.length; s++) n[s] = n[s].trim().replace(x2.slashPipe, "|");
  return n;
}
function L(l3, e, t) {
  let n = l3.length;
  if (n === 0) return "";
  let s = 0;
  for (; s < n; ) {
    let r = l3.charAt(n - s - 1);
    if (r === e && !t) s++;
    else if (r !== e && t) s++;
    else break;
  }
  return l3.slice(0, n - s);
}
function ie(l3) {
  let e = l3.split(`
`), t = e.length - 1;
  for (; t >= 0 && x2.blankLine.test(e[t]); ) t--;
  return e.length - t <= 2 ? l3 : e.slice(0, t + 1).join(`
`);
}
function q(l3) {
  return l3.trim().toLowerCase().toUpperCase().toLowerCase();
}
function oe(l3, e) {
  if (l3.indexOf(e[0]) === -1 && l3.indexOf(e[1]) === -1) return -1;
  let t = 0;
  for (let n = 0; n < l3.length; n++) if (l3[n] === "\\") n++;
  else if (l3[n] === e[0]) t++;
  else if (l3[n] === e[1] && (t--, t < 0)) return n;
  return t > 0 ? -2 : -1;
}
function ae(l3, e = 0) {
  let t = e, n = "";
  for (let s of l3) if (s === "	") {
    let r = 4 - t % 4;
    n += " ".repeat(r), t += r;
  } else n += s, t++;
  return n;
}
function Oe(l3, e, t, n, s) {
  let r = e.href, o = e.title || null, i2 = l3[1].replace(s.other.outputLinkReplace, "$1"), u = l3[0].charAt(0) === "!";
  n.state.inLink = true;
  let a = n.state.linkEmitted, p = n.state.inRawBlock;
  n.state.linkEmitted = false;
  let c = n.inlineTokens(i2), d = n.state.linkEmitted;
  if (n.state.linkEmitted = a, n.state.inLink = false, !u) {
    if (d) {
      n.state.inRawBlock = p;
      return;
    }
    n.state.linkEmitted = true;
  }
  return { type: u ? "image" : "link", raw: t, href: r, title: o, text: i2, tokens: c };
}
function Pt(l3, e, t) {
  let n = l3.match(t.other.indentCodeCompensation);
  if (n === null) return e;
  let s = n[1];
  return e.split(`
`).map((r) => {
    let o = r.match(t.other.beginningSpace);
    if (o === null) return r;
    let [i2] = o;
    return r.slice(Math.min(i2.length, s.length));
  }).join(`
`);
}
function we(l3, e, t, n) {
  if (!e.includes("<")) return false;
  for (let s = 0; s < e.length; s++) {
    if (e[s] === "\\") {
      s++;
      continue;
    }
    if (e[s] === "`") {
      let i2 = n.inline.code.exec(e.slice(s));
      if (i2) {
        s += i2[0].length - 1;
        continue;
      }
    }
    if (e[s] !== "<") continue;
    let r = l3.slice(t + s), o = n.inline.tag.exec(r) || n.inline.autolink.exec(r);
    if (o) {
      if (o[0].length > e.length - s) return true;
      s += o[0].length - 1;
    }
  }
  return false;
}
function k(l3, e) {
  return E.parse(l3, e);
}
function yt(...l3) {
  return E.use(...l3), k.defaults = E.defaults, W(k.defaults), k;
}
var P, A, _e, x2, $e, Le, ze, G, Ae, J, he, de, Ee, V, Me, Y, Ie, Ce, N, ee, Be, ke, De, qe, ve, te, ue, Ze, He, Ge, Ne, ge, Qe, $, B, Q, je, Fe, fe, Ue, Ke, We, me, Xe, Je, Ve, Ye, xe, et2, tt, nt, rt, st, it, ot, at, lt, ut, pt, ct, ht, dt, be, U, kt, gt, ft, pe, mt, xt, ce, bt, Rt, ne, Tt, X, Ot, j, D, wt, Re, y, R, S, z12, T, _, F, E, gn, fn, mn, xn, bn, Rn, Tn;
var init_marked_esm = __esm({
  "../../node_modules/.pnpm/marked@18.1.0/node_modules/marked/lib/marked.esm.js"() {
    P = I();
    A = { exec: () => null };
    _e = ((l3 = "") => {
      try {
        return !!new RegExp("(?<=1)(?<!1)" + l3);
      } catch {
        return false;
      }
    })();
    x2 = { codeRemoveIndent: /^(?: {0,3}\t| {1,4})/gm, outputLinkReplace: /\\([\[\]])/g, indentCodeCompensation: /^(\s+)(?:```)/, beginningSpace: /^\s+/, endingHash: /#$/, startingSpaceChar: /^ /, endingSpaceChar: / $/, endingSpaceTabChar: /[ \t]$/, nonSpaceChar: /[^ ]/, newLineCharGlobal: /\n/g, tabCharGlobal: /\t/g, leadingSpaceTab: /^[ \t]+/, multipleSpaceGlobal: /\s+/g, blankLine: /^[ \t]*$/, doubleBlankLine: /\n[ \t]*\n[ \t]*$/, blockquoteStart: /^ {0,3}>/, blockquoteSetextReplace: /\n {0,3}((?:=+|-+) *)(?=\n|$)/g, blockquoteSetextReplace2: /^ {0,3}>[ \t]?/gm, listReplaceNesting: /^ {1,4}(?=( {4})*[^ ])/g, listIsTask: /^\[[ xX]\] +\S/, listReplaceTask: /^\[[ xX]\] +/, listTaskCheckbox: /\[[ xX]\]/, anyLine: /\n.*\n/, hrefBrackets: /^<(.*)>$/, tableDelimiter: /[:|]/, tableAlignChars: /^\||\| *$/g, tableRowBlankLine: /\n[ \t]*$/, tableAlignRight: /^ *-+: *$/, tableAlignCenter: /^ *:-+: *$/, tableAlignLeft: /^ *:-+ *$/, startATag: /^<a /i, endATag: /^<\/a>/i, startPreScriptTag: /^<(pre|code|kbd|script)(\s|>)/i, endPreScriptTag: /^<\/(pre|code|kbd|script)(\s|>)/i, startAngleBracket: /^</, endAngleBracket: />$/, pedanticHrefTitle: /^([^'"]*[^\s])\s+(['"])(.*)\2/, unicodeAlphaNumeric: /[\p{L}\p{N}]/u, numericCharacterReference: /&#(?:(\d{1,7})|[Xx]([A-Fa-f0-9]{1,6}));/g, escapeTest: /[&<>"']/, escapeReplace: /[&<>"']/g, escapeTestNoEncode: /[<>"']|&(?!(#\d{1,7}|#[Xx][a-fA-F0-9]{1,6}|\w+);)/, escapeReplaceNoEncode: /[<>"']|&(?!(#\d{1,7}|#[Xx][a-fA-F0-9]{1,6}|\w+);)/g, caret: /(^|[^\[])\^/g, percentDecode: /%25/g, findPipe: /\|/g, splitPipe: / \|/, slashPipe: /\\\|/g, carriageReturn: /\r\n|\r/g, spaceLine: /^ +$/gm, notSpaceStart: /^\S*/, endingNewline: /\n$/, listItemRegex: (l3) => new RegExp(`^( {0,3}${l3})((?:[	 ][^\\n]*)?(?:\\n|$))`), nextBulletRegex: C((l3) => new RegExp(`^ {0,${l3}}(?:[*+-]|\\d{1,9}[.)])((?:[ 	][^\\n]*)?(?:\\n|$))`)), hrRegex: C((l3) => new RegExp(`^ {0,${l3}}((?:-[ 	]*){3,}|(?:_[ 	]*){3,}|(?:\\*[ 	]*){3,})(?:\\n+|$)`)), fencesBeginRegex: C((l3) => new RegExp(`^ {0,${l3}}(?:\`\`\`|~~~)`)), headingBeginRegex: C((l3) => new RegExp(`^ {0,${l3}}#`)), htmlBeginRegex: C((l3) => new RegExp(`^ {0,${l3}}(?:</?(?:${N})(?: +|$|/?>)|<(?:script|pre|style|textarea|!--))`, "i")), blockquoteBeginRegex: C((l3) => new RegExp(`^ {0,${l3}}>`)) };
    $e = /^(?:[ \t]*(?:\n|$))+/;
    Le = /^((?: {4}| {0,3}\t)[^\n]+(?:\n(?:[ \t]*(?:\n|$))*)?)+/;
    ze = /^ {0,3}(`{3,}(?=[^`\n]*(?:\n|$))|~{3,})([^\n]*)(?:\n|$)(?:|([\s\S]*?)(?:\n|$))(?: {0,3}\1[~`]* *(?=\n|$)|$)/;
    G = /^ {0,3}((?:-[\t ]*){3,}|(?:_[ \t]*){3,}|(?:\*[ \t]*){3,})(?:\n+|$)/;
    Ae = /^ {0,3}(#{1,6})(?=\s|$)(.*)(?:\n+|$)/;
    J = / {0,3}(?:[*+-]|\d{1,9}[.)])/;
    he = /^(?!bull |blockCode|fences|blockquote|heading|html|table)((?:.|\n(?!\s*?\n|bull |fences|blockquote|heading|hr|html|table))+?)\n {0,3}(=+|-+) *(?:\n+|$)/;
    de = h(he).replace(/bull/g, J).replace(/blockCode/g, /(?: {4}| {0,3}\t)/).replace(/fences/g, / {0,3}(?:`{3,}|~{3,})/).replace(/blockquote/g, / {0,3}>/).replace(/heading/g, / {0,3}#{1,6}(?:\s|$)/).replace(/hr/g, / {0,3}(?:(?:-[\t ]*){3,}|(?:_[ \t]*){3,}|(?:\*[ \t]*){3,})(?:\n+|$)/).replace(/html/g, / {0,3}<[^\n>]+>\n/).replace(/\|table/g, "").getRegex();
    Ee = h(he).replace(/bull/g, J).replace(/blockCode/g, /(?: {4}| {0,3}\t)/).replace(/fences/g, / {0,3}(?:`{3,}|~{3,})/).replace(/blockquote/g, / {0,3}>/).replace(/heading/g, / {0,3}#{1,6}(?:\s|$)/).replace(/hr/g, / {0,3}(?:(?:-[\t ]*){3,}|(?:_[ \t]*){3,}|(?:\*[ \t]*){3,})(?:\n+|$)/).replace(/html/g, / {0,3}<[^\n>]+>\n/).replace(/table/g, / {0,3}\|?(?:[:\- ]*\|)+[\:\- ]*\n/).getRegex();
    V = /^([^\n]+(?:\n(?!hr|heading|lheading|blockquote|fences|list|html|table|[ \t]+\n)[^\n]+)*)/;
    Me = /^[^\n]+/;
    Y = /(?!\s*\])(?:\\[\s\S]|[^\[\]\\])+/;
    Ie = h(/^ {0,3}\[(label)\]: *(?:\n[ \t]*)?([^<\s][^\s]*|<.*?>)(?:(?: +(?:\n[ \t]*)?| *\n[ \t]*)(title))? *(?:\n+|$)/).replace("label", Y).replace("title", /(?:"(?:\\"?|[^"\\])*"|'[^'\n]*(?:\n[^'\n]+)*\n?'|\([^()]*\))/).getRegex();
    Ce = h(/^(bull)([ \t][^\n]*?)?(?:\n|$)/).replace(/bull/g, J).getRegex();
    N = "address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|meta|nav|noframes|ol|optgroup|option|p|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul";
    ee = /<!--(?:-?>|[\s\S]*?(?:-->|$))/;
    Be = h("^ {0,3}(?:<(script|pre|style|textarea)[\\s>][\\s\\S]*?(?:</\\1>[^\\n]*\\n*|$)|comment[^\\n]*(\\n+|$)|<\\?[\\s\\S]*?(?:\\?>[^\\n]*\\n*|$)|<![A-Z][\\s\\S]*?(?:>[^\\n]*\\n*|$)|<!\\[CDATA\\[[\\s\\S]*?(?:\\]\\]>[^\\n]*\\n*|$)|</?(tag)(?: +|\\n|/?>)[\\s\\S]*?(?:(?:\\n[ 	]*)+\\n|$)|<(?!script|pre|style|textarea)([a-z][a-z0-9-]*)(?:attribute)*? */?>(?=[ \\t]*(?:\\n|$))[\\s\\S]*?(?:(?:\\n[ 	]*)+\\n|$)|</(?!script|pre|style|textarea)[a-z][a-z0-9-]*\\s*>(?=[ \\t]*(?:\\n|$))[\\s\\S]*?(?:(?:\\n[ 	]*)+\\n|$))", "i").replace("comment", ee).replace("tag", N).replace("attribute", / +[a-zA-Z:_][\w.:-]*(?: *= *"[^"\n]*"| *= *'[^'\n]*'| *= *[^\s"'=<>`]+)?/).getRegex();
    ke = (l3) => h(V).replace("hr", G).replace("heading", " {0,3}#{1,6}(?:\\s|$)").replace("|lheading", "").replace("|table", "").replace("blockquote", " {0,3}>").replace("fences", " {0,3}(?:`{3,}(?=[^`\\n]*(?:\\n|$))|~~~)[^\\n]*(?:\\n|$)").replace("list", l3).replace("html", "</?(?:tag)(?: +|\\n|/?>)|<(?:script|pre|style|textarea|!--)").replace("tag", N).getRegex();
    De = ke(/ {0,3}(?:[*+-]|1[.)])[ \t]+[^ \t\n]/);
    qe = ke(/ {0,3}(?:[*+-]|\d{1,9}[.)])(?:[ \t]|\n|$)/);
    ve = h(/^( {0,3}> ?(paragraph|[^\n]*)(?:\n|$))+/).replace("paragraph", qe).getRegex();
    te = { blockquote: ve, code: Le, def: Ie, fences: ze, heading: Ae, hr: G, html: Be, lheading: de, list: Ce, newline: $e, paragraph: De, table: A, text: Me };
    ue = h("^ *([^\\n ].*)\\n {0,3}((?:\\| *)?:?-+:? *(?:\\| *:?-+:? *)*(?:\\| *)?)(?:\\n((?:(?! *\\n|hr|heading|blockquote|code|fences|list|html).*(?:\\n|$))*)\\n*|$)").replace("hr", G).replace("heading", " {0,3}#{1,6}(?:\\s|$)").replace("blockquote", " {0,3}>").replace("code", "(?: {4}| {0,3}	)[^\\n]").replace("fences", " {0,3}(?:`{3,}(?=[^`\\n]*(?:\\n|$))|~~~)[^\\n]*(?:\\n|$)").replace("list", " {0,3}(?:[*+-]|1[.)])[ \\t]").replace("html", "</?(?:tag)(?: +|\\n|/?>)|<(?:script|pre|style|textarea|!--)").replace("tag", N).getRegex();
    Ze = { ...te, lheading: Ee, table: ue, paragraph: h(V).replace("hr", G).replace("heading", " {0,3}#{1,6}(?:\\s|$)").replace("|lheading", "").replace("table", ue).replace("blockquote", " {0,3}>").replace("fences", " {0,3}(?:`{3,}(?=[^`\\n]*(?:\\n|$))|~~~)[^\\n]*(?:\\n|$)").replace("list", " {0,3}(?:[*+-]|1[.)])[ \\t]+[^ \\t\\n]").replace("html", "</?(?:tag)(?: +|\\n|/?>)|<(?:script|pre|style|textarea|!--)").replace("tag", N).getRegex() };
    He = { ...te, html: h(`^ *(?:comment *(?:\\n|\\s*$)|<(tag)[\\s\\S]+?</\\1> *(?:\\n{2,}|\\s*$)|<tag(?:"[^"]*"|'[^']*'|\\s[^'"/>\\s]*)*?/?> *(?:\\n{2,}|\\s*$))`).replace("comment", ee).replace(/tag/g, "(?!(?:a|em|strong|small|s|cite|q|dfn|abbr|data|time|code|var|samp|kbd|sub|sup|i|b|u|mark|ruby|rt|rp|bdi|bdo|span|br|wbr|ins|del|img)\\b)\\w+(?!:|[^\\w\\s@]*@)\\b").getRegex(), def: /^ *\[([^\]]+)\]: *<?([^\s>]+)>?(?: +(["(][^\n]+[")]))? *(?:\n+|$)/, heading: /^(#{1,6})(.*)(?:\n+|$)/, fences: A, lheading: /^(.+?)\n {0,3}(=+|-+) *(?:\n+|$)/, paragraph: h(V).replace("hr", G).replace("heading", ` *#{1,6} *[^
]`).replace("lheading", de).replace("|table", "").replace("blockquote", " {0,3}>").replace("|fences", "").replace("|list", "").replace("|html", "").replace("|tag", "").getRegex() };
    Ge = /^\\([!"#$%&'()*+,\-./:;<=>?@\[\]\\^_`{|}~])/;
    Ne = /^(`+)([^`]|[^`][\s\S]*?[^`])\1(?!`)/;
    ge = /^( {2,}|\\)\n(?!\s*$)[ \t]*/;
    Qe = /^(`+|[^`])(?:(?= {2,}\n)|[\s\S]*?(?:(?=[\\<!\[`*_]|\b_|$)|[^ ](?= {2,}\n)))/;
    $ = /[\p{P}\p{S}]/u;
    B = /[\s\p{P}\p{S}]/u;
    Q = /[^\s\p{P}\p{S}]/u;
    je = h(/^((?![*_])punctSpace)/, "u").replace(/punctSpace/g, B).getRegex();
    Fe = /[\p{Pi}\p{Ps}"']/u;
    fe = /(?!~)[\p{P}\p{S}]/u;
    Ue = /(?!~)[\s\p{P}\p{S}]/u;
    Ke = /(?:[^\s\p{P}\p{S}]|~)/u;
    We = h(/link|precode-code|html/, "g").replace("link", /\[(?:[^\[\]`]|(?<a>`+)[^`]+\k<a>(?!`))*?\]\((?:\\[\s\S]|[^\\\(\)]|\((?:\\[\s\S]|[^\\\(\)])*\))*\)/).replace("precode-", _e ? "(?<!`)()" : "(^^|[^`])").replace("code", /(?<b>`+)[^`]+\k<b>(?!`)/).replace("html", /<(?! )[^<>]*?>/).getRegex();
    me = /^(?:\*+(?:((?!\*)punct)|([^\s*]))?)|^_+(?:((?!_)punct)|([^\s_]))?/;
    Xe = h(me, "u").replace(/punct/g, $).getRegex();
    Je = h(me, "u").replace(/punct/g, fe).getRegex();
    Ve = /^(?:\*+(?:((?!\*)(?!openQuote)punct)|([^\s*]))?)|^_+(?:((?!_)(?!openQuote)punct)|([^\s_]))?/;
    Ye = h(Ve, "u").replace(/openQuote/g, Fe).replace(/punct/g, $).getRegex();
    xe = "^[^_*]*?__[^_*]*?\\*[^_*]*?(?=__)|[^*]+(?=[^*])|(?!\\*)punct(\\*+)(?=[\\s]|$)|notPunctSpace(\\*+)(?!\\*)(?=punctSpace|$)|(?!\\*)punctSpace(\\*+)(?=notPunctSpace)|[\\s](\\*+)(?!\\*)(?=punct)|(?!\\*)punct(\\*+)(?!\\*)(?=punct)|notPunctSpace(\\*+)(?=notPunctSpace)";
    et2 = h(xe, "gu").replace(/notPunctSpace/g, Q).replace(/punctSpace/g, B).replace(/punct/g, $).getRegex();
    tt = h(xe, "gu").replace(/notPunctSpace/g, Ke).replace(/punctSpace/g, Ue).replace(/punct/g, fe).getRegex();
    nt = "^[^_*]*?__[^_*]*?\\*[^_*]*?(?=__)|[^*]+(?=[^*])|(?!\\*)punct(\\*+)(?=[\\s]|$)|notPunctSpace(\\*+)(?!\\*)(?=punctSpace|$)|(?!\\*)[\\s](\\*+)(?=notPunctSpace)|[\\s](\\*+)(?!\\*)(?=punct)|(?!\\*)punct(\\*+)(?!\\*)(?=punct)|(?:(?!\\*)punct|notPunctSpace)(\\*+)(?!\\*)(?=notPunctSpace)";
    rt = h(nt, "gu").replace(/notPunctSpace/g, Q).replace(/punctSpace/g, B).replace(/punct/g, $).getRegex();
    st = h("^[^_*]*?\\*\\*[^_*]*?_[^_*]*?(?=\\*\\*)|[^_]+(?=[^_])|(?!_)punct(_+)(?=[\\s]|$)|notPunctSpace(_+)(?!_)(?=punctSpace|$)|(?!_)punctSpace(_+)(?=notPunctSpace)|[\\s](_+)(?!_)(?=punct)|(?!_)punct(_+)(?!_)(?=punct)", "gu").replace(/notPunctSpace/g, Q).replace(/punctSpace/g, B).replace(/punct/g, $).getRegex();
    it = "^[^_*]*?\\*\\*[^_*]*?_[^_*]*?(?=\\*\\*)|[^_]+(?=[^_])|(?!_)punct(_+)(?=[\\s]|$)|notPunctSpace(_+)(?!_)(?=punctSpace|$)|(?!_)[\\s](_+)(?=notPunctSpace)|[\\s](_+)(?!_)(?=punct)|(?!_)punct(_+)(?!_)(?=punct)|(?:(?!_)punct|notPunctSpace)(_+)(?!_)(?=notPunctSpace)";
    ot = h(it, "gu").replace(/notPunctSpace/g, Q).replace(/punctSpace/g, B).replace(/punct/g, $).getRegex();
    at = h(/^~~?(?:((?!~)punct)|[^\s~])/, "u").replace(/punct/g, $).getRegex();
    lt = "^[^~]+(?=[^~])|(?!~)punct(~~?)(?=[\\s]|$)|notPunctSpace(~~?)(?!~)(?=punctSpace|$)|(?!~)punctSpace(~~?)(?=notPunctSpace)|[\\s](~~?)(?!~)(?=punct)|(?!~)punct(~~?)(?!~)(?=punct)|notPunctSpace(~~?)(?=notPunctSpace)";
    ut = h(lt, "gu").replace(/notPunctSpace/g, Q).replace(/punctSpace/g, B).replace(/punct/g, $).getRegex();
    pt = h(/\\(punct)/, "gu").replace(/punct/g, $).getRegex();
    ct = h(/^<(scheme:[^\s\x00-\x1f<>]*|email)>/).replace("scheme", /[a-zA-Z][a-zA-Z0-9+.-]{1,31}/).replace("email", /[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+(@)[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+(?![-_])/).getRegex();
    ht = h(ee).replace("(?:-->|$)", "-->").getRegex();
    dt = h("^comment|^</[a-zA-Z][a-zA-Z0-9-]*\\s*>|^<[a-zA-Z][a-zA-Z0-9-]*(?:attribute)*?\\s*/?>|^<\\?[\\s\\S]*?\\?>|^<![a-zA-Z]+\\s[\\s\\S]*?>|^<!\\[CDATA\\[[\\s\\S]*?\\]\\]>").replace("comment", ht).replace("attribute", /\s+[a-zA-Z:_][\w.:-]*(?:\s*=\s*"[^"]*"|\s*=\s*'[^']*'|\s*=\s*[^\s"'=<>`]+)?/).getRegex();
    be = /\[(?:\\[\s\S]|[^\[\]\\])*\]/;
    U = h(/(?:\[(?:brackets|\\[\s\S]|[^\[\]\\])*\]|\\[\s\S]|`+(?!`)[^`]*?`+(?!`)|``+(?=\])|[^\[\]\\`])*?/).replace("brackets", be).getRegex();
    kt = h(/^!?\[(label)\]\([ \t\n]*(href)(?:(?:[ \t]+(?:\n[ \t]*)?|\n[ \t]*)(title))?[ \t\n]*\)/).replace("label", U).replace("href", /<(?:\\.|[^\n<>\\])+>|[^ \t\n\x00-\x1f]+|(?=\))/).replace("title", /"(?:\\"?|[^"\\])*"|'(?:\\'?|[^'\\])*'|\((?:\\\)?|[^)\\])*\)/).getRegex();
    gt = h(/^!?\[(label)\]\[(ref)\]/).replace("label", U).replace("ref", Y).getRegex();
    ft = h(/^!?\[(ref)\](?:\[\])?/).replace("ref", Y).getRegex();
    pe = /(?!\s*\])(?:\\[\s\S]|[^\[\]\\]){1,999}/;
    mt = h(/(?:[^\[\]\\`]*(?:\[(?:brackets|\\[\s\S]|[^\[\]\\])*\]|\\[\s\S]|`+(?!`)[^`]*?`+(?!`)|``+(?=\]))){0,999}?[^\[\]\\`]*?/).replace("brackets", be).getRegex();
    xt = h("reflink|nolink(?!\\()", "g").replace("reflink", h(/^!?\[(label)\]\[(ref)\]/).replace("label", mt).replace("ref", pe).getRegex()).replace("nolink", h(/^!?\[(ref)\](?:\[\])?/).replace("ref", pe).getRegex()).getRegex();
    ce = /[hH][tT][tT][pP][sS]?|[fF][tT][pP]/;
    bt = /[A-Za-z0-9._+-]+@[a-zA-Z0-9-_]+(?:\.[a-zA-Z0-9-_]*[a-zA-Z0-9])+(?![\w-])/;
    Rt = h(/(?:mailto:email|xmpp:email(?:\/[A-Za-z0-9@.]+)?)/).replace(/email/g, bt).getRegex();
    ne = { _backpedal: A, anyPunctuation: pt, autolink: ct, blockSkip: We, br: ge, code: Ne, del: A, delLDelim: A, delRDelim: A, emStrongLDelim: Xe, emStrongRDelimAst: et2, emStrongRDelimUnd: st, escape: Ge, link: kt, nolink: ft, punctuation: je, reflink: gt, reflinkSearch: xt, tag: dt, text: Qe, url: A };
    Tt = { ...ne, emStrongLDelim: Ye, emStrongRDelimAst: rt, emStrongRDelimUnd: ot, link: h(/^!?\[(label)\]\((.*?)\)/).replace("label", U).getRegex(), reflink: h(/^!?\[(label)\]\s*\[([^\]]*)\]/).replace("label", U).getRegex() };
    X = { ...ne, emStrongRDelimAst: tt, emStrongLDelim: Je, delLDelim: at, delRDelim: ut, url: h(/^emailProtocol|^((?:protocol):\/\/|www\.)(?:[a-zA-Z0-9\-]+\.?)+[^\s<]*|^email/).replace("emailProtocol", Rt).replace("protocol", ce).replace("email", /[A-Za-z0-9._+-]+(@)[a-zA-Z0-9-_]+(?:\.[a-zA-Z0-9-_]*[a-zA-Z0-9])+(?![\w-])/).getRegex(), _backpedal: /(?:[^?!.,:;*_'"~()&]+|\([^)]*\)|&(?![a-zA-Z0-9]+;$)|[?!.,:;*_'"~)]+(?!$))+/, del: /^(~~?)(?=[^\s~])((?:\\[\s\S]|[^\\])*?(?:\\[\s\S]|[^\s~\\]))\1(?=[^~]|$)/, text: h(/^(?:[^a-zA-Z0-9](?=emailProtocol)|(`+|~+|[^`~])(?:(?=[`~])|(?= {2,}\n)|(?=[a-zA-Z0-9.!#$%&'*+\/=?_`{\|}~-]+@)|[\s\S]*?(?:(?=[\\<!\[`*~_]|\b_|protocol:\/\/|www\.|$)|[^ ](?= {2,}\n)|[^a-zA-Z0-9](?=emailProtocol)|[^a-zA-Z0-9.!#$%&'*+\/=?_`{\|}~-](?=[a-zA-Z0-9.!#$%&'*+\/=?_`{\|}~-]+@))))/).replace("protocol", ce).replace(/emailProtocol/g, /(?:mailto|xmpp):/).getRegex() };
    Ot = { ...X, br: h(ge).replace("{2,}", "*").getRegex(), text: h(X.text).replace("\\b_", "\\b_| {2,}\\n").replace(/\{2,\}/g, "*").getRegex() };
    j = { normal: te, gfm: Ze, pedantic: He };
    D = { normal: ne, gfm: X, breaks: Ot, pedantic: Tt };
    wt = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
    Re = (l3) => wt[l3];
    y = class {
      options;
      rules;
      lexer;
      constructor(e) {
        this.options = e || P;
      }
      space(e) {
        let t = this.rules.block.newline.exec(e);
        if (t && t[0].length > 0) return { type: "space", raw: t[0] };
      }
      code(e) {
        let t = this.rules.block.code.exec(e);
        if (t) {
          let n = this.options.pedantic ? t[0] : ie(t[0]), s = n.replace(this.rules.other.codeRemoveIndent, "");
          return { type: "code", raw: n, codeBlockStyle: "indented", text: s };
        }
      }
      fences(e) {
        let t = this.rules.block.fences.exec(e);
        if (t) {
          let n = t[0], s = Pt(n, t[3] || "", this.rules);
          return { type: "code", raw: n, lang: t[2] ? t[2].trim().replace(this.rules.inline.anyPunctuation, "$1") : t[2], text: s };
        }
      }
      heading(e) {
        let t = this.rules.block.heading.exec(e);
        if (t) {
          let n = t[2].trim();
          if (this.rules.other.endingHash.test(n)) {
            let s = L(n, "#");
            (this.options.pedantic || !s || this.rules.other.endingSpaceTabChar.test(s)) && (n = s.trim());
          }
          return { type: "heading", raw: L(t[0], `
`), depth: t[1].length, text: n, tokens: this.lexer.inline(n) };
        }
      }
      hr(e) {
        let t = this.rules.block.hr.exec(e);
        if (t) return { type: "hr", raw: L(t[0], `
`) };
      }
      blockquote(e) {
        let t = this.rules.block.blockquote.exec(e);
        if (t) {
          let n = L(t[0], `
`).split(`
`), s = "", r = "", o = [];
          for (; n.length > 0; ) {
            let i2 = false, u = [], a;
            for (a = 0; a < n.length; a++) if (this.rules.other.blockquoteStart.test(n[a])) u.push(n[a]), i2 = true;
            else if (!i2) u.push(n[a]);
            else break;
            n = n.slice(a);
            let p = u.join(`
`), c = p.replace(this.rules.other.blockquoteSetextReplace, `
    $1`).replace(this.rules.other.blockquoteSetextReplace2, "");
            s = s ? `${s}
${p}` : p, r = r ? `${r}
${c}` : c;
            let d = this.lexer.state.top;
            if (this.lexer.state.top = true, this.lexer.blockTokens(c, o, true), this.lexer.state.top = d, n.length === 0) break;
            let m = o.at(-1);
            if (m?.type === "code") break;
            if (m?.type === "blockquote") {
              let b = m, g = n.join(`
`), w = b.raw + `
` + g.replace(this.rules.other.blockquoteSetextReplace2, ""), f = this.blockquote(w);
              o[o.length - 1] = f;
              let M = w.substring(f.raw.length).replace(/^\n/, ""), v = M ? M.split(`
`).length : 0, Z = v ? n.slice(0, -v) : n;
              Z.length > 0 && (s = `${s}
${Z.join(`
`)}`), r = r.substring(0, r.length - b.text.length) + f.text;
              break;
            } else if (m?.type === "list") {
              let b = m, g = b.raw + `
` + n.join(`
`), w = this.list(g);
              o[o.length - 1] = w, s = s.substring(0, s.length - m.raw.length) + w.raw, r = r.substring(0, r.length - b.raw.length) + w.raw, n = g.substring(o.at(-1).raw.length).split(`
`);
              continue;
            }
          }
          return { type: "blockquote", raw: s, tokens: o, text: r };
        }
      }
      list(e) {
        let t = this.rules.block.list.exec(e);
        if (t) {
          let n = t[1].trim(), s = n.length > 1, r = { type: "list", raw: "", ordered: s, start: s ? +n.slice(0, -1) : "", loose: false, items: [] };
          n = s ? `\\d{1,9}\\${n.slice(-1)}` : `\\${n}`, this.options.pedantic && (n = s ? n : "[*+-]");
          let o = this.rules.other.listItemRegex(n), i2 = false;
          for (; e; ) {
            let a = false, p = "", c = "";
            if (!(t = o.exec(e)) || this.rules.block.hr.test(e)) break;
            p = t[0], e = e.substring(p.length);
            let d = t[2].split(`
`, 1)[0], m = t[1].length, b = this.options.pedantic ? ae(d, m) : d.replace(this.rules.other.leadingSpaceTab, (M) => ae(M, m)), g = e.split(`
`, 1)[0], w = !b.trim(), f = 0;
            if (this.options.pedantic ? (f = 2, c = b.trimStart()) : w ? f = m + 1 : (f = b.search(this.rules.other.nonSpaceChar), f = f > 4 ? 1 : f, c = b.slice(f), f += m), w && this.rules.other.blankLine.test(g) && (p += g + `
`, e = e.substring(g.length + 1), a = true), !a) {
              let M = this.rules.other.nextBulletRegex(f), v = this.rules.other.hrRegex(f), Z = this.rules.other.fencesBeginRegex(f), le = this.rules.other.headingBeginRegex(f), Pe = this.rules.other.htmlBeginRegex(f), ye = this.rules.other.blockquoteBeginRegex(f);
              for (; e; ) {
                let K = e.split(`
`, 1)[0], H;
                if (g = K, this.options.pedantic ? (g = g.replace(this.rules.other.listReplaceNesting, "  "), H = g) : H = g.replace(this.rules.other.leadingSpaceTab, (Se) => Se.replace(this.rules.other.tabCharGlobal, "    ")), Z.test(g) || le.test(g) || Pe.test(g) || ye.test(g) || M.test(g) || v.test(g)) break;
                if (H.search(this.rules.other.nonSpaceChar) >= f || !g.trim()) c += `
` + H.slice(f);
                else {
                  if (w || b.replace(this.rules.other.tabCharGlobal, "    ").search(this.rules.other.nonSpaceChar) >= 4 || Z.test(b) || le.test(b) || v.test(b)) break;
                  c += `
` + g;
                }
                w = !g.trim(), p += K + `
`, e = e.substring(K.length + 1), b = H.slice(f);
              }
            }
            r.loose || (i2 ? r.loose = true : this.rules.other.doubleBlankLine.test(p) && (i2 = true)), r.items.push({ type: "list_item", raw: p, task: !!this.options.gfm && this.rules.other.listIsTask.test(c), loose: false, text: c, tokens: [] }), r.raw += p;
          }
          let u = r.items.at(-1);
          if (u) u.raw = u.raw.trimEnd(), u.text = u.text.trimEnd();
          else return;
          r.raw = r.raw.trimEnd();
          for (let a of r.items) if (this.lexer.state.top = false, a.tokens = this.lexer.blockTokens(a.text, []), !r.loose) {
            let p = a.tokens.filter((d) => d.type === "space"), c = p.length > 0 && p.some((d) => this.rules.other.anyLine.test(d.raw));
            r.loose = c;
          }
          for (let a of r.items) {
            let p = a.tokens[0];
            if (a.task && (p?.type === "text" || p?.type === "paragraph")) {
              a.text = a.text.replace(this.rules.other.listReplaceTask, ""), p.raw = p.raw.replace(this.rules.other.listReplaceTask, ""), p.text = p.text.replace(this.rules.other.listReplaceTask, "");
              for (let d = this.lexer.inlineQueue.length - 1; d >= 0; d--) if (this.rules.other.listIsTask.test(this.lexer.inlineQueue[d].src)) {
                this.lexer.inlineQueue[d].src = this.lexer.inlineQueue[d].src.replace(this.rules.other.listReplaceTask, "");
                break;
              }
              let c = this.rules.other.listTaskCheckbox.exec(a.raw);
              if (c) {
                let d = { type: "checkbox", raw: c[0] + " ", checked: c[0] !== "[ ]" };
                a.checked = d.checked, r.loose ? a.tokens[0] && ["paragraph", "text"].includes(a.tokens[0].type) && "tokens" in a.tokens[0] && a.tokens[0].tokens ? (a.tokens[0].raw = d.raw + a.tokens[0].raw, a.tokens[0].text = d.raw + a.tokens[0].text, a.tokens[0].tokens.unshift(d)) : a.tokens.unshift({ type: "paragraph", raw: d.raw, text: d.raw, tokens: [d] }) : a.tokens.unshift(d);
              }
            } else a.task && (a.task = false);
          }
          if (r.loose) for (let a of r.items) {
            a.loose = true;
            for (let p of a.tokens) p.type === "text" && (p.type = "paragraph");
          }
          return r;
        }
      }
      html(e) {
        let t = this.rules.block.html.exec(e);
        if (t) {
          let n = ie(t[0]);
          return { type: "html", block: true, raw: n, pre: t[1] === "pre" || t[1] === "script" || t[1] === "style", text: n };
        }
      }
      def(e) {
        let t = this.rules.block.def.exec(e);
        if (t) {
          if (!this.rules.other.startAngleBracket.test(t[2]) && oe(t[2], "()") !== -1) return;
          let n = q(t[1]).replace(this.rules.other.multipleSpaceGlobal, " "), s = t[2] ? t[2].replace(this.rules.other.hrefBrackets, "$1").replace(this.rules.inline.anyPunctuation, "$1") : "", r = t[3] ? t[3].substring(1, t[3].length - 1).replace(this.rules.inline.anyPunctuation, "$1") : t[3];
          return { type: "def", tag: n, raw: L(t[0], `
`), href: s, title: r };
        }
      }
      table(e) {
        let t = this.rules.block.table.exec(e);
        if (!t || !this.rules.other.tableDelimiter.test(t[2])) return;
        let n = se(t[1]), s = t[2].replace(this.rules.other.tableAlignChars, "").split("|"), r = t[3]?.trim() ? t[3].replace(this.rules.other.tableRowBlankLine, "").split(`
`) : [], o = { type: "table", raw: L(t[0], `
`), header: [], align: [], rows: [] };
        if (n.length === s.length) {
          for (let i2 of s) this.rules.other.tableAlignRight.test(i2) ? o.align.push("right") : this.rules.other.tableAlignCenter.test(i2) ? o.align.push("center") : this.rules.other.tableAlignLeft.test(i2) ? o.align.push("left") : o.align.push(null);
          for (let i2 = 0; i2 < n.length; i2++) o.header.push({ text: n[i2], tokens: this.lexer.inline(n[i2]), header: true, align: o.align[i2] });
          for (let i2 of r) o.rows.push(se(i2, o.header.length).map((u, a) => ({ text: u, tokens: this.lexer.inline(u), header: false, align: o.align[a] })));
          return o;
        }
      }
      lheading(e) {
        let t = this.rules.block.lheading.exec(e);
        if (t) {
          let n = t[1].trim();
          return { type: "heading", raw: L(t[0], `
`), depth: t[2].charAt(0) === "=" ? 1 : 2, text: n, tokens: this.lexer.inline(n) };
        }
      }
      paragraph(e) {
        let t = this.rules.block.paragraph.exec(e);
        if (t) {
          let n = t[1].charAt(t[1].length - 1) === `
` ? t[1].slice(0, -1) : t[1];
          return { type: "paragraph", raw: t[0], text: n, tokens: this.lexer.inline(n) };
        }
      }
      text(e) {
        let t = this.rules.block.text.exec(e);
        if (t) return { type: "text", raw: t[0], text: t[0], tokens: this.lexer.inline(t[0]) };
      }
      escape(e) {
        let t = this.rules.inline.escape.exec(e);
        if (t) return { type: "escape", raw: t[0], text: t[1] };
      }
      tag(e) {
        let t = this.rules.inline.tag.exec(e);
        if (t) return !this.lexer.state.inLink && this.rules.other.startATag.test(t[0]) ? this.lexer.state.inLink = true : this.lexer.state.inLink && this.rules.other.endATag.test(t[0]) && (this.lexer.state.inLink = false), !this.lexer.state.inRawBlock && this.rules.other.startPreScriptTag.test(t[0]) ? this.lexer.state.inRawBlock = true : this.lexer.state.inRawBlock && this.rules.other.endPreScriptTag.test(t[0]) && (this.lexer.state.inRawBlock = false), { type: "html", raw: t[0], inLink: this.lexer.state.inLink, inRawBlock: this.lexer.state.inRawBlock, block: false, text: t[0] };
      }
      link(e) {
        if (this.lexer.state.linkParenPossible === false) return;
        let t = this.rules.inline.link.exec(e);
        if (t) {
          let n = t[0].charAt(0) === "!" ? 2 : 1;
          if (!this.options.pedantic && we(e, t[1], n, this.rules)) return;
          let s = t[2].trim();
          if (!this.options.pedantic && this.rules.other.startAngleBracket.test(s)) {
            if (!this.rules.other.endAngleBracket.test(s)) return;
            let i2 = L(s.slice(0, -1), "\\");
            if ((s.length - i2.length) % 2 === 0) return;
          } else {
            let i2 = oe(t[2], "()");
            if (i2 === -2) return;
            if (i2 > -1) {
              let a = (t[0].indexOf("!") === 0 ? 5 : 4) + t[1].length + i2;
              t[2] = t[2].substring(0, i2), t[0] = t[0].substring(0, a).trim(), t[3] = "";
            }
          }
          let r = t[2], o = "";
          if (this.options.pedantic) {
            let i2 = this.rules.other.pedanticHrefTitle.exec(r);
            i2 && (r = i2[1], o = i2[3]);
          } else o = t[3] ? t[3].slice(1, -1) : "";
          return r = r.trim(), this.rules.other.startAngleBracket.test(r) && (this.options.pedantic && !this.rules.other.endAngleBracket.test(s) ? r = r.slice(1) : r = r.slice(1, -1)), Oe(t, { href: r && r.replace(this.rules.inline.anyPunctuation, "$1"), title: o && o.replace(this.rules.inline.anyPunctuation, "$1") }, t[0], this.lexer, this.rules);
        }
      }
      reflink(e, t) {
        let n;
        if ((n = this.rules.inline.reflink.exec(e)) || (n = this.rules.inline.nolink.exec(e))) {
          let s = n[0].charAt(0) === "!" ? 2 : 1;
          if (!this.options.pedantic && we(e, n[1], s, this.rules)) return;
          let r = (n[2] || n[1]).replace(this.rules.other.multipleSpaceGlobal, " "), o = t[q(r)];
          if (!o) {
            let i2 = n[0].charAt(0);
            return { type: "text", raw: i2, text: i2 };
          }
          return Oe(n, o, n[0], this.lexer, this.rules);
        }
      }
      emStrong(e, t, n = "") {
        let s = this.rules.inline.emStrongLDelim.exec(e);
        if (!s || !s[1] && !s[2] && !s[3] && !s[4] || s[4] && n.match(this.rules.other.unicodeAlphaNumeric)) return;
        if (!(s[1] || s[3] || "") || !n || this.rules.inline.punctuation.exec(n)) {
          let o = [...s[0]].length - 1, i2, u, a = o, p = 0, c = s[0][0], d = n === c, m = c === "*" ? this.rules.inline.emStrongRDelimAst : this.rules.inline.emStrongRDelimUnd;
          for (m.lastIndex = 0, t = t.slice(-1 * e.length + o); (s = m.exec(t)) !== null; ) {
            if (i2 = s[1] || s[2] || s[3] || s[4] || s[5] || s[6], !i2) continue;
            if (u = [...i2].length, s[3] || s[4]) {
              a += u;
              continue;
            } else if (s[5] || s[6]) {
              if (o % 3 && !((o + u) % 3)) {
                p += u;
                continue;
              }
              if (d) break;
            }
            if (a -= u, a > 0) continue;
            u = Math.min(u, u + a + p);
            let b = [...s[0]][0].length, g = e.slice(0, o + s.index + b + u);
            if (Math.min(o, u) % 2) {
              let f = g.slice(1, -1);
              return { type: "em", raw: g, text: f, tokens: this.lexer.inlineTokens(f) };
            }
            let w = g.slice(2, -2);
            return { type: "strong", raw: g, text: w, tokens: this.lexer.inlineTokens(w) };
          }
        }
      }
      codespan(e) {
        let t = this.rules.inline.code.exec(e);
        if (t) {
          let n = t[2].replace(this.rules.other.newLineCharGlobal, " "), s = this.rules.other.nonSpaceChar.test(n), r = this.rules.other.startingSpaceChar.test(n) && this.rules.other.endingSpaceChar.test(n);
          return s && r && (n = n.substring(1, n.length - 1)), { type: "codespan", raw: t[0], text: n };
        }
      }
      br(e) {
        let t = this.rules.inline.br.exec(e);
        if (t) return { type: "br", raw: t[0] };
      }
      del(e, t, n = "") {
        let s = this.rules.inline.delLDelim.exec(e);
        if (!s) return;
        if (!(s[1] || "") || !n || this.rules.inline.punctuation.exec(n)) {
          let o = [...s[0]].length - 1, i2, u, a = o, p = this.rules.inline.delRDelim;
          for (p.lastIndex = 0, t = t.slice(-1 * e.length + o); (s = p.exec(t)) !== null; ) {
            if (i2 = s[1] || s[2] || s[3] || s[4] || s[5] || s[6], !i2 || (u = [...i2].length, u !== o)) continue;
            if (s[3] || s[4]) {
              a += u;
              continue;
            }
            if (a -= u, a > 0) continue;
            u = Math.min(u, u + a);
            let c = [...s[0]][0].length, d = e.slice(0, o + s.index + c + u), m = d.slice(o, -o);
            return { type: "del", raw: d, text: m, tokens: this.lexer.inlineTokens(m) };
          }
        }
      }
      autolink(e) {
        let t = this.rules.inline.autolink.exec(e);
        if (t) {
          let n, s;
          return t[2] === "@" ? (n = t[1], s = "mailto:" + n) : (n = t[1], s = n), { type: "link", raw: t[0], text: n, href: s, autolink: true, tokens: [{ type: "text", raw: n, text: n }] };
        }
      }
      url(e) {
        let t;
        if (t = this.rules.inline.url.exec(e)) {
          let n, s;
          if (t[2] === "@") n = t[0], s = "mailto:" + n;
          else {
            let r;
            do
              r = t[0], t[0] = this.rules.inline._backpedal.exec(t[0])?.[0] ?? "";
            while (r !== t[0]);
            n = t[0], t[1] === "www." ? s = "http://" + t[0] : s = t[0];
          }
          return { type: "link", raw: t[0], text: n, href: s, autolink: true, tokens: [{ type: "text", raw: n, text: n }] };
        }
      }
      inlineText(e) {
        let t = this.rules.inline.text.exec(e);
        if (t) {
          let n = this.lexer.state.inRawBlock;
          return { type: "text", raw: t[0], text: n ? t[0] : Te(t[0]), escaped: n };
        }
      }
    };
    R = class l {
      tokens;
      options;
      state;
      inlineQueue;
      tokenizer;
      constructor(e) {
        this.tokens = [], this.tokens.links = /* @__PURE__ */ Object.create(null), this.options = e || P, this.options.tokenizer = this.options.tokenizer || new y(), this.tokenizer = this.options.tokenizer, this.tokenizer.options = this.options, this.tokenizer.lexer = this, this.inlineQueue = [], this.state = { inLink: false, inRawBlock: false, linkEmitted: false, linkParenPossible: true, top: true };
        let t = { other: x2, block: j.normal, inline: D.normal };
        this.options.pedantic ? (t.block = j.pedantic, t.inline = D.pedantic) : this.options.gfm && (t.block = j.gfm, this.options.breaks ? t.inline = D.breaks : t.inline = D.gfm), this.tokenizer.rules = t;
      }
      static get rules() {
        return { block: j, inline: D };
      }
      static lex(e, t) {
        return new l(t).lex(e);
      }
      static lexInline(e, t) {
        return new l(t).inlineTokens(e);
      }
      lex(e) {
        e = e.replace(x2.carriageReturn, `
`), this.blockTokens(e, this.tokens);
        for (let t = 0; t < this.inlineQueue.length; t++) {
          let n = this.inlineQueue[t];
          this.inlineTokens(n.src, n.tokens);
        }
        return this.inlineQueue = [], this.tokens;
      }
      blockTokens(e, t = [], n = false) {
        this.tokenizer.lexer = this, this.options.pedantic && (e = e.replace(x2.tabCharGlobal, "    ").replace(x2.spaceLine, ""));
        let s = 1 / 0;
        for (; e; ) {
          if (e.length < s) s = e.length;
          else {
            this.infiniteLoopError(e.charCodeAt(0));
            break;
          }
          let r;
          if (this.options.extensions?.block?.some((i2) => (r = i2.call({ lexer: this }, e, t)) ? (e = e.substring(r.raw.length), t.push(r), true) : false)) continue;
          if (r = this.tokenizer.space(e)) {
            e = e.substring(r.raw.length);
            let i2 = t.at(-1);
            r.raw.length === 1 && i2 !== void 0 ? i2.raw += `
` : t.push(r);
            continue;
          }
          if (r = this.tokenizer.code(e)) {
            e = e.substring(r.raw.length);
            let i2 = t.at(-1);
            i2?.type === "paragraph" || i2?.type === "text" ? (i2.raw += (i2.raw.endsWith(`
`) ? "" : `
`) + r.raw, i2.text += `
` + r.text, this.inlineQueue.at(-1).src = i2.text) : t.push(r);
            continue;
          }
          if (r = this.tokenizer.fences(e)) {
            e = e.substring(r.raw.length), t.push(r);
            continue;
          }
          if (r = this.tokenizer.heading(e)) {
            e = e.substring(r.raw.length), t.push(r);
            continue;
          }
          if (r = this.tokenizer.hr(e)) {
            e = e.substring(r.raw.length), t.push(r);
            continue;
          }
          if (r = this.tokenizer.blockquote(e)) {
            e = e.substring(r.raw.length), t.push(r);
            continue;
          }
          if (r = this.tokenizer.list(e)) {
            e = e.substring(r.raw.length), t.push(r);
            continue;
          }
          if (r = this.tokenizer.html(e)) {
            e = e.substring(r.raw.length), t.push(r);
            continue;
          }
          if (r = this.tokenizer.def(e)) {
            e = e.substring(r.raw.length);
            let i2 = t.at(-1);
            i2?.type === "paragraph" || i2?.type === "text" ? (i2.raw += (i2.raw.endsWith(`
`) ? "" : `
`) + r.raw, i2.text += `
` + r.raw, this.inlineQueue.at(-1).src = i2.text) : this.tokens.links[r.tag] || (this.tokens.links[r.tag] = { href: r.href, title: r.title }, t.push(r));
            continue;
          }
          if (r = this.tokenizer.table(e)) {
            e = e.substring(r.raw.length), t.push(r);
            continue;
          }
          if (r = this.tokenizer.lheading(e)) {
            e = e.substring(r.raw.length), t.push(r);
            continue;
          }
          let o = e;
          if (this.options.extensions?.startBlock) {
            let i2 = 1 / 0, u = e.slice(1), a;
            this.options.extensions.startBlock.forEach((p) => {
              a = p.call({ lexer: this }, u), typeof a == "number" && a >= 0 && (i2 = Math.min(i2, a));
            }), i2 < 1 / 0 && i2 >= 0 && (o = e.substring(0, i2 + 1));
          }
          if (this.state.top && (r = this.tokenizer.paragraph(o))) {
            let i2 = t.at(-1);
            n && i2?.type === "paragraph" ? (i2.raw += (i2.raw.endsWith(`
`) ? "" : `
`) + r.raw, i2.text += `
` + r.text, this.inlineQueue.pop(), this.inlineQueue.at(-1).src = i2.text) : t.push(r), n = o.length !== e.length, e = e.substring(r.raw.length);
            continue;
          }
          if (r = this.tokenizer.text(e)) {
            e = e.substring(r.raw.length);
            let i2 = t.at(-1);
            i2?.type === "text" ? (i2.raw += (i2.raw.endsWith(`
`) ? "" : `
`) + r.raw, i2.text += `
` + r.text, this.inlineQueue.pop(), this.inlineQueue.at(-1).src = i2.text) : t.push(r);
            continue;
          }
          if (e) {
            this.infiniteLoopError(e.charCodeAt(0));
            break;
          }
        }
        return this.state.top = true, t;
      }
      inline(e, t = []) {
        return this.inlineQueue.push({ src: e, tokens: t }), t;
      }
      linkInText(e) {
        if (!e.includes("[")) return false;
        let t = this.tokenizer.rules.inline.link;
        for (let n of e.matchAll(this.tokenizer.rules.inline.blockSkip)) if (t.test(n[0]) && e.charAt(n.index - 1) !== "!") return true;
        for (let n of e.matchAll(this.tokenizer.rules.inline.reflinkSearch)) {
          let s = n[0], r = s.lastIndexOf("[");
          if (!(s.charAt(0) === "!" || !Object.hasOwn(this.tokens.links, q(s.slice(r + 1, -1)))) && !(r > 1 && this.linkInText(s.slice(1, r - 1)))) return true;
        }
        return false;
      }
      inlineTokens(e, t = []) {
        this.tokenizer.lexer = this;
        let n = this.state.linkParenPossible;
        this.state.linkParenPossible = n && e.includes(")");
        try {
          return this.#e(e, t);
        } finally {
          this.state.linkParenPossible = n;
        }
      }
      #e(e, t) {
        let n = e;
        if (this.tokens.links && e.includes("[")) {
          let i2 = this.tokenizer.rules.inline.reflinkSearch, u = (a) => {
            let p = a.lastIndexOf("[");
            if (!Object.hasOwn(this.tokens.links, q(a.slice(p + 1, -1)))) return a;
            if (p > 1 && a.charAt(0) !== "!") {
              let c = a.slice(1, p - 1);
              if (this.linkInText(c)) return "[" + c.replace(i2, u) + "][" + "a".repeat(a.length - p - 2) + "]";
            }
            return "[" + "a".repeat(a.length - 2) + "]";
          };
          n = n.replace(i2, u);
        }
        n = n.replace(this.tokenizer.rules.inline.anyPunctuation, (i2) => "+".repeat(i2.length)), n = n.replace(this.tokenizer.rules.inline.blockSkip, (i2, u, a) => {
          let p = a ? a.length : 0;
          return i2.slice(0, p) + "[" + "a".repeat(i2.length - p - 2) + "]";
        }), n = this.options.hooks?.emStrongMask?.call({ lexer: this }, n) ?? n;
        let s = false, r = "", o = 1 / 0;
        for (; e; ) {
          if (e.length < o) o = e.length;
          else {
            this.infiniteLoopError(e.charCodeAt(0));
            break;
          }
          s || (r = ""), s = false;
          let i2;
          if (this.options.extensions?.inline?.some((a) => (i2 = a.call({ lexer: this }, e, t)) ? (e = e.substring(i2.raw.length), t.push(i2), true) : false)) continue;
          if (i2 = this.tokenizer.escape(e)) {
            e = e.substring(i2.raw.length), t.push(i2);
            continue;
          }
          if (i2 = this.tokenizer.tag(e)) {
            e = e.substring(i2.raw.length), t.push(i2);
            continue;
          }
          if (i2 = this.tokenizer.link(e)) {
            e = e.substring(i2.raw.length), t.push(i2);
            continue;
          }
          if (i2 = this.tokenizer.reflink(e, this.tokens.links)) {
            e = e.substring(i2.raw.length);
            let a = t.at(-1);
            i2.type === "text" && a?.type === "text" ? (a.raw += i2.raw, a.text += i2.text) : t.push(i2);
            continue;
          }
          if (i2 = this.tokenizer.emStrong(e, n, r)) {
            e = e.substring(i2.raw.length), t.push(i2);
            continue;
          }
          if (i2 = this.tokenizer.codespan(e)) {
            e = e.substring(i2.raw.length), t.push(i2);
            continue;
          }
          if (i2 = this.tokenizer.br(e)) {
            e = e.substring(i2.raw.length), t.push(i2);
            continue;
          }
          if (i2 = this.tokenizer.del(e, n, r)) {
            e = e.substring(i2.raw.length), t.push(i2);
            continue;
          }
          if (i2 = this.tokenizer.autolink(e)) {
            e = e.substring(i2.raw.length), t.push(i2);
            continue;
          }
          if (!this.state.inLink && (i2 = this.tokenizer.url(e))) {
            e = e.substring(i2.raw.length), t.push(i2);
            continue;
          }
          let u = e;
          if (this.options.extensions?.startInline) {
            let a = 1 / 0, p = e.slice(1), c;
            this.options.extensions.startInline.forEach((d) => {
              c = d.call({ lexer: this }, p), typeof c == "number" && c >= 0 && (a = Math.min(a, c));
            }), a < 1 / 0 && a >= 0 && (u = e.substring(0, a + 1));
          }
          if (i2 = this.tokenizer.inlineText(u)) {
            e = e.substring(i2.raw.length), i2.raw.slice(-1) !== "_" && (r = i2.raw.slice(-1)), s = true;
            let a = t.at(-1);
            a?.type === "text" ? (a.raw += i2.raw, a.text += i2.text) : t.push(i2);
            continue;
          }
          if (e) {
            this.infiniteLoopError(e.charCodeAt(0));
            break;
          }
        }
        return t;
      }
      infiniteLoopError(e) {
        let t = "Infinite loop on byte: " + e;
        if (this.options.silent) console.error(t);
        else throw new Error(t);
      }
    };
    S = class {
      options;
      parser;
      constructor(e) {
        this.options = e || P;
      }
      space(e) {
        return "";
      }
      code({ text: e, lang: t, escaped: n }) {
        let s = (t || "").match(x2.notSpaceStart)?.[0], r = e ? e.replace(x2.endingNewline, "") + `
` : "";
        return s ? '<pre><code class="language-' + O(s) + '">' + (n ? r : O(r, true)) + `</code></pre>
` : "<pre><code>" + (n ? r : O(r, true)) + `</code></pre>
`;
      }
      blockquote({ tokens: e }) {
        return `<blockquote>
${this.parser.parse(e)}</blockquote>
`;
      }
      html({ text: e }) {
        return e;
      }
      def(e) {
        return "";
      }
      heading({ tokens: e, depth: t }) {
        return `<h${t}>${this.parser.parseInline(e)}</h${t}>
`;
      }
      hr(e) {
        return `<hr>
`;
      }
      list(e) {
        let t = e.ordered, n = e.start, s = "";
        for (let i2 = 0; i2 < e.items.length; i2++) {
          let u = e.items[i2];
          s += this.listitem(u);
        }
        let r = t ? "ol" : "ul", o = t && n !== 1 ? ' start="' + n + '"' : "";
        return "<" + r + o + `>
` + s + "</" + r + `>
`;
      }
      listitem(e) {
        return `<li>${this.parser.parse(e.tokens)}</li>
`;
      }
      checkbox({ checked: e }) {
        return "<input " + (e ? 'checked="" ' : "") + 'disabled="" type="checkbox"> ';
      }
      paragraph({ tokens: e }) {
        return `<p>${this.parser.parseInline(e)}</p>
`;
      }
      table(e) {
        let t = "", n = "";
        for (let r = 0; r < e.header.length; r++) n += this.tablecell(e.header[r]);
        t += this.tablerow({ text: n });
        let s = "";
        for (let r = 0; r < e.rows.length; r++) {
          let o = e.rows[r];
          n = "";
          for (let i2 = 0; i2 < o.length; i2++) n += this.tablecell(o[i2]);
          s += this.tablerow({ text: n });
        }
        return s && (s = `<tbody>${s}</tbody>`), `<table>
<thead>
` + t + `</thead>
` + s + `</table>
`;
      }
      tablerow({ text: e }) {
        return `<tr>
${e}</tr>
`;
      }
      tablecell(e) {
        let t = this.parser.parseInline(e.tokens), n = e.header ? "th" : "td";
        return (e.align ? `<${n} align="${e.align}">` : `<${n}>`) + t + `</${n}>
`;
      }
      strong({ tokens: e }) {
        return `<strong>${this.parser.parseInline(e)}</strong>`;
      }
      em({ tokens: e }) {
        return `<em>${this.parser.parseInline(e)}</em>`;
      }
      codespan({ text: e }) {
        return `<code>${O(e, true)}</code>`;
      }
      br(e) {
        return "<br>";
      }
      del({ tokens: e }) {
        return `<del>${this.parser.parseInline(e)}</del>`;
      }
      link({ href: e, title: t, text: n, tokens: s, autolink: r }) {
        let o = r ? O(n, true) : this.parser.parseInline(s), i2 = re(e);
        if (i2 === null) return o;
        e = O(i2, r);
        let u = '<a href="' + e + '"';
        return t && (u += ' title="' + O(t) + '"'), u += ">" + o + "</a>", u;
      }
      image({ href: e, title: t, text: n, tokens: s }) {
        s && (n = this.parser.parseInline(s, this.parser.textRenderer));
        let r = re(e);
        if (r === null) return O(n);
        e = r;
        let o = `<img src="${O(e)}" alt="${O(n)}"`;
        return t && (o += ` title="${O(t)}"`), o += ">", o;
      }
      text(e) {
        return "tokens" in e && e.tokens ? this.parser.parseInline(e.tokens) : "escaped" in e && e.escaped ? e.text : O(e.text);
      }
    };
    z12 = class {
      strong({ text: e }) {
        return e;
      }
      em({ text: e }) {
        return e;
      }
      codespan({ text: e }) {
        return e;
      }
      del({ text: e }) {
        return e;
      }
      html({ text: e }) {
        return e;
      }
      text({ text: e }) {
        return e;
      }
      link({ text: e }) {
        return "" + e;
      }
      image({ text: e }) {
        return "" + e;
      }
      br() {
        return "";
      }
      checkbox({ raw: e }) {
        return e;
      }
    };
    T = class l2 {
      options;
      renderer;
      textRenderer;
      constructor(e) {
        this.options = e || P, this.options.renderer = this.options.renderer || new S(), this.renderer = this.options.renderer, this.renderer.options = this.options, this.renderer.parser = this, this.textRenderer = new z12();
      }
      static parse(e, t) {
        return new l2(t).parse(e);
      }
      static parseInline(e, t) {
        return new l2(t).parseInline(e);
      }
      parse(e) {
        this.renderer.parser = this;
        let t = "";
        for (let n = 0; n < e.length; n++) {
          let s = e[n];
          if (this.options.extensions?.renderers?.[s.type]) {
            let o = s, i2 = this.options.extensions.renderers[o.type].call({ parser: this }, o);
            if (i2 !== false || !["space", "hr", "heading", "code", "table", "blockquote", "list", "checkbox", "html", "def", "paragraph", "text"].includes(o.type)) {
              t += i2 || "";
              continue;
            }
          }
          let r = s;
          switch (r.type) {
            case "space": {
              t += this.renderer.space(r);
              break;
            }
            case "hr": {
              t += this.renderer.hr(r);
              break;
            }
            case "heading": {
              t += this.renderer.heading(r);
              break;
            }
            case "code": {
              t += this.renderer.code(r);
              break;
            }
            case "table": {
              t += this.renderer.table(r);
              break;
            }
            case "blockquote": {
              t += this.renderer.blockquote(r);
              break;
            }
            case "list": {
              t += this.renderer.list(r);
              break;
            }
            case "checkbox": {
              t += this.renderer.checkbox(r);
              break;
            }
            case "html": {
              t += this.renderer.html(r);
              break;
            }
            case "def": {
              t += this.renderer.def(r);
              break;
            }
            case "paragraph": {
              t += this.renderer.paragraph(r);
              break;
            }
            case "text": {
              t += this.renderer.text(r);
              break;
            }
            default: {
              let o = 'Token with "' + r.type + '" type was not found.';
              if (this.options.silent) return console.error(o), "";
              throw new Error(o);
            }
          }
        }
        return t;
      }
      parseInline(e, t = this.renderer) {
        this.renderer.parser = this;
        let n = "";
        for (let s = 0; s < e.length; s++) {
          let r = e[s];
          if (this.options.extensions?.renderers?.[r.type]) {
            let i2 = this.options.extensions.renderers[r.type].call({ parser: this }, r);
            if (i2 !== false || !["escape", "html", "link", "image", "checkbox", "strong", "em", "codespan", "br", "del", "text"].includes(r.type)) {
              n += i2 || "";
              continue;
            }
          }
          let o = r;
          switch (o.type) {
            case "escape": {
              n += t.text(o);
              break;
            }
            case "html": {
              n += t.html(o);
              break;
            }
            case "link": {
              n += t.link(o);
              break;
            }
            case "image": {
              n += t.image(o);
              break;
            }
            case "checkbox": {
              n += t.checkbox(o);
              break;
            }
            case "strong": {
              n += t.strong(o);
              break;
            }
            case "em": {
              n += t.em(o);
              break;
            }
            case "codespan": {
              n += t.codespan(o);
              break;
            }
            case "br": {
              n += t.br(o);
              break;
            }
            case "del": {
              n += t.del(o);
              break;
            }
            case "text": {
              n += t.text(o);
              break;
            }
            default: {
              let i2 = 'Token with "' + o.type + '" type was not found.';
              if (this.options.silent) return console.error(i2), "";
              throw new Error(i2);
            }
          }
        }
        return n;
      }
    };
    _ = class {
      options;
      block;
      constructor(e) {
        this.options = e || P;
      }
      static passThroughHooks = /* @__PURE__ */ new Set(["preprocess", "postprocess", "processAllTokens", "emStrongMask"]);
      static passThroughHooksRespectAsync = /* @__PURE__ */ new Set(["preprocess", "postprocess", "processAllTokens"]);
      preprocess(e) {
        return e;
      }
      postprocess(e) {
        return e;
      }
      processAllTokens(e) {
        return e;
      }
      emStrongMask(e) {
        return e;
      }
      provideLexer(e = this.block) {
        return e ? R.lex : R.lexInline;
      }
      provideParser(e = this.block) {
        return e ? T.parse : T.parseInline;
      }
    };
    F = class {
      defaults = I();
      options = this.setOptions;
      parse = this.parseMarkdown(true);
      parseInline = this.parseMarkdown(false);
      Parser = T;
      Renderer = S;
      TextRenderer = z12;
      Lexer = R;
      Tokenizer = y;
      Hooks = _;
      constructor(...e) {
        this.use(...e);
      }
      walkTokens(e, t) {
        let n = [];
        for (let s of e) switch (n = n.concat(t.call(this, s)), s.type) {
          case "table": {
            let r = s;
            for (let o of r.header) n = n.concat(this.walkTokens(o.tokens, t));
            for (let o of r.rows) for (let i2 of o) n = n.concat(this.walkTokens(i2.tokens, t));
            break;
          }
          case "list": {
            let r = s;
            n = n.concat(this.walkTokens(r.items, t));
            break;
          }
          default: {
            let r = s;
            this.defaults.extensions?.childTokens?.[r.type] ? this.defaults.extensions.childTokens[r.type].forEach((o) => {
              let i2 = r[o].flat(1 / 0);
              n = n.concat(this.walkTokens(i2, t));
            }) : r.tokens && (n = n.concat(this.walkTokens(r.tokens, t)));
          }
        }
        return n;
      }
      use(...e) {
        let t = this.defaults.extensions || { renderers: {}, childTokens: {} };
        return e.forEach((n) => {
          let s = { ...n };
          if (s.async = this.defaults.async || s.async || false, n.extensions && (n.extensions.forEach((r) => {
            if (!r.name) throw new Error("extension name required");
            if ("renderer" in r) {
              let o = t.renderers[r.name];
              o ? t.renderers[r.name] = function(...i2) {
                let u = r.renderer.apply(this, i2);
                return u === false && (u = o.apply(this, i2)), u;
              } : t.renderers[r.name] = r.renderer;
            }
            if ("tokenizer" in r) {
              if (!r.level || r.level !== "block" && r.level !== "inline") throw new Error("extension level must be 'block' or 'inline'");
              let o = t[r.level];
              o ? o.unshift(r.tokenizer) : t[r.level] = [r.tokenizer], r.start && (r.level === "block" ? t.startBlock ? t.startBlock.push(r.start) : t.startBlock = [r.start] : r.level === "inline" && (t.startInline ? t.startInline.push(r.start) : t.startInline = [r.start]));
            }
            "childTokens" in r && r.childTokens && (t.childTokens[r.name] = r.childTokens);
          }), s.extensions = t), n.renderer) {
            let r = this.defaults.renderer || new S(this.defaults);
            for (let o in n.renderer) {
              if (!(o in r)) throw new Error(`renderer '${o}' does not exist`);
              if (["options", "parser"].includes(o)) continue;
              let i2 = o, u = n.renderer[i2], a = r[i2];
              r[i2] = (...p) => {
                let c = u.apply(r, p);
                return c === false && (c = a.apply(r, p)), c || "";
              };
            }
            s.renderer = r;
          }
          if (n.tokenizer) {
            let r = this.defaults.tokenizer || new y(this.defaults);
            for (let o in n.tokenizer) {
              if (!(o in r)) throw new Error(`tokenizer '${o}' does not exist`);
              if (["options", "rules", "lexer"].includes(o)) continue;
              let i2 = o, u = n.tokenizer[i2], a = r[i2];
              r[i2] = (...p) => {
                let c = u.apply(r, p);
                return c === false && (c = a.apply(r, p)), c;
              };
            }
            s.tokenizer = r;
          }
          if (n.hooks) {
            let r = this.defaults.hooks || new _();
            for (let o in n.hooks) {
              if (!(o in r)) throw new Error(`hook '${o}' does not exist`);
              if (["options", "block"].includes(o)) continue;
              let i2 = o, u = n.hooks[i2], a = r[i2];
              _.passThroughHooks.has(o) ? r[i2] = (p) => {
                if (this.defaults.async && _.passThroughHooksRespectAsync.has(o)) return (async () => {
                  let d = await u.call(r, p);
                  return a.call(r, d);
                })();
                let c = u.call(r, p);
                return a.call(r, c);
              } : r[i2] = (...p) => {
                if (this.defaults.async) return (async () => {
                  let d = await u.apply(r, p);
                  return d === false && (d = await a.apply(r, p)), d;
                })();
                let c = u.apply(r, p);
                return c === false && (c = a.apply(r, p)), c;
              };
            }
            s.hooks = r;
          }
          if (n.walkTokens) {
            let r = this.defaults.walkTokens, o = n.walkTokens;
            s.walkTokens = function(i2) {
              let u = [];
              return u.push(o.call(this, i2)), r && (u = u.concat(r.call(this, i2))), u;
            };
          }
          this.defaults = { ...this.defaults, ...s };
        }), this;
      }
      setOptions(e) {
        return this.defaults = { ...this.defaults, ...e }, this;
      }
      lexer(e, t) {
        return R.lex(e, t ?? this.defaults);
      }
      parser(e, t) {
        return T.parse(e, t ?? this.defaults);
      }
      parseMarkdown(e) {
        return (n, s) => {
          let r = { ...s }, o = { ...this.defaults, ...r }, i2 = this.onError(!!o.silent, !!o.async);
          if (this.defaults.async === true && r.async === false) return i2(new Error("marked(): The async option was set to true by an extension. Remove async: false from the parse options object to return a Promise."));
          if (typeof n > "u" || n === null) return i2(new Error("marked(): input parameter is undefined or null"));
          if (typeof n != "string") return i2(new Error("marked(): input parameter is of type " + Object.prototype.toString.call(n) + ", string expected"));
          if (o.hooks && (o.hooks.options = o, o.hooks.block = e), o.async) return (async () => {
            let u = o.hooks ? await o.hooks.preprocess(n) : n, p = await (o.hooks ? await o.hooks.provideLexer(e) : e ? R.lex : R.lexInline)(u, o), c = o.hooks ? await o.hooks.processAllTokens(p) : p;
            o.walkTokens && await Promise.all(this.walkTokens(c, o.walkTokens));
            let m = await (o.hooks ? await o.hooks.provideParser(e) : e ? T.parse : T.parseInline)(c, o);
            return o.hooks ? await o.hooks.postprocess(m) : m;
          })().catch(i2);
          try {
            o.hooks && (n = o.hooks.preprocess(n));
            let a = (o.hooks ? o.hooks.provideLexer(e) : e ? R.lex : R.lexInline)(n, o);
            o.hooks && (a = o.hooks.processAllTokens(a)), o.walkTokens && this.walkTokens(a, o.walkTokens);
            let c = (o.hooks ? o.hooks.provideParser(e) : e ? T.parse : T.parseInline)(a, o);
            return o.hooks && (c = o.hooks.postprocess(c)), c;
          } catch (u) {
            return i2(u);
          }
        };
      }
      onError(e, t) {
        return (n) => {
          if (n.message += `
Please report this to https://github.com/markedjs/marked.`, e) {
            let s = "<p>An error occurred:</p><pre>" + O(n.message + "", true) + "</pre>";
            return t ? Promise.resolve(s) : s;
          }
          if (t) return Promise.reject(n);
          throw n;
        };
      }
    };
    E = new F();
    k.options = k.setOptions = function(l3) {
      return E.setOptions(l3), k.defaults = E.defaults, W(k.defaults), k;
    };
    k.getDefaults = I;
    k.defaults = P;
    k.use = yt;
    k.walkTokens = function(l3, e) {
      return E.walkTokens(l3, e);
    };
    k.parseInline = E.parseInline;
    k.Parser = T;
    k.parser = T.parse;
    k.Renderer = S;
    k.TextRenderer = z12;
    k.Lexer = R;
    k.lexer = R.lex;
    k.Tokenizer = y;
    k.Hooks = _;
    k.parse = k;
    gn = k.options;
    fn = k.setOptions;
    mn = k.walkTokens;
    xn = k.parseInline;
    bn = k;
    Rn = T.parse;
    Tn = R.lex;
  }
});

// ../../node_modules/.pnpm/ipaddr.js@2.5.0/node_modules/ipaddr.js/lib/ipaddr.js
var require_ipaddr = __commonJS({
  "../../node_modules/.pnpm/ipaddr.js@2.5.0/node_modules/ipaddr.js/lib/ipaddr.js"(exports, module) {
    (function(root) {
      "use strict";
      const ipv4Part = "(0?\\d+|0x[a-f0-9]+)";
      const ipv4Regexes = {
        fourOctet: new RegExp(`^${ipv4Part}\\.${ipv4Part}\\.${ipv4Part}\\.${ipv4Part}$`, "i"),
        threeOctet: new RegExp(`^${ipv4Part}\\.${ipv4Part}\\.${ipv4Part}$`, "i"),
        twoOctet: new RegExp(`^${ipv4Part}\\.${ipv4Part}$`, "i"),
        longValue: new RegExp(`^${ipv4Part}$`, "i")
      };
      const octalRegex = new RegExp(`^0[0-7]+$`, "i");
      const hexRegex = new RegExp(`^0x[a-f0-9]+$`, "i");
      const zoneIndex = "%[0-9a-z]{1,}";
      const ipv6Part = "(?:[0-9a-f]+::?)+";
      const ipv6Regexes = {
        zoneIndex: new RegExp(zoneIndex, "i"),
        "native": new RegExp(`^(::)?(${ipv6Part})?([0-9a-f]+)?(::)?(${zoneIndex})?$`, "i"),
        deprecatedTransitional: new RegExp(`^(?:::)(${ipv4Part}\\.${ipv4Part}\\.${ipv4Part}\\.${ipv4Part}(${zoneIndex})?)$`, "i"),
        transitional: new RegExp(`^((?:${ipv6Part})|(?:::)(?:${ipv6Part})?)${ipv4Part}\\.${ipv4Part}\\.${ipv4Part}\\.${ipv4Part}(${zoneIndex})?$`, "i")
      };
      function expandIPv6(string, parts) {
        if (string.indexOf("::") !== string.lastIndexOf("::")) {
          return null;
        }
        let colonCount = 0;
        let lastColon = -1;
        let zoneId = (string.match(ipv6Regexes.zoneIndex) || [])[0];
        let replacement, replacementCount;
        if (zoneId) {
          zoneId = zoneId.substring(1);
          string = string.replace(/%.+$/, "");
        }
        while ((lastColon = string.indexOf(":", lastColon + 1)) >= 0) {
          colonCount++;
        }
        if (string.substr(0, 2) === "::") {
          colonCount--;
        }
        if (string.substr(-2, 2) === "::") {
          colonCount--;
        }
        if (colonCount >= parts) {
          return null;
        }
        replacementCount = parts - colonCount;
        replacement = ":";
        while (replacementCount--) {
          replacement += "0:";
        }
        string = string.replace("::", replacement);
        if (string[0] === ":") {
          string = string.slice(1);
        }
        if (string[string.length - 1] === ":") {
          string = string.slice(0, -1);
        }
        parts = (function() {
          const ref = string.split(":");
          const results2 = [];
          for (let i2 = 0; i2 < ref.length; i2++) {
            results2.push(ref[i2].length > 4 ? NaN : parseInt(ref[i2], 16));
          }
          return results2;
        })();
        return {
          parts,
          zoneId
        };
      }
      function matchCIDR(first, second, partSize, cidrBits) {
        if (first.length !== second.length) {
          throw new Error("ipaddr: cannot match CIDR for objects with different lengths");
        }
        let part = 0;
        let shift;
        while (cidrBits > 0) {
          shift = partSize - cidrBits;
          if (shift < 0) {
            shift = 0;
          }
          if (first[part] >> shift !== second[part] >> shift) {
            return false;
          }
          cidrBits -= partSize;
          part += 1;
        }
        return true;
      }
      function parseIntAuto(string) {
        if (hexRegex.test(string)) {
          return parseInt(string, 16);
        }
        if (string[0] === "0" && !isNaN(parseInt(string[1], 10))) {
          if (octalRegex.test(string)) {
            return parseInt(string, 8);
          }
          throw new Error(`ipaddr: cannot parse ${string} as octal`);
        }
        return parseInt(string, 10);
      }
      function padPart(part, length) {
        while (part.length < length) {
          part = `0${part}`;
        }
        return part;
      }
      const ipaddr2 = {};
      ipaddr2.IPv4 = (function() {
        function IPv4(octets) {
          if (octets.length !== 4) {
            throw new Error("ipaddr: ipv4 octet count should be 4");
          }
          let i2, octet;
          for (i2 = 0; i2 < octets.length; i2++) {
            octet = octets[i2];
            if (!(0 <= octet && octet <= 255)) {
              throw new Error("ipaddr: ipv4 octet should fit in 8 bits");
            }
          }
          this.octets = octets;
        }
        IPv4.prototype.SpecialRanges = {
          unspecified: [[new IPv4([0, 0, 0, 0]), 8]],
          broadcast: [[new IPv4([255, 255, 255, 255]), 32]],
          // RFC3171
          multicast: [[new IPv4([224, 0, 0, 0]), 4]],
          // RFC3927
          linkLocal: [[new IPv4([169, 254, 0, 0]), 16]],
          // RFC5735
          loopback: [[new IPv4([127, 0, 0, 0]), 8]],
          // RFC6598
          carrierGradeNat: [[new IPv4([100, 64, 0, 0]), 10]],
          // RFC1918
          "private": [
            [new IPv4([10, 0, 0, 0]), 8],
            [new IPv4([172, 16, 0, 0]), 12],
            [new IPv4([192, 168, 0, 0]), 16]
          ],
          // Reserved and testing-only ranges; RFCs 5735, 5737, 2544, 1700
          reserved: [
            [new IPv4([192, 0, 0, 0]), 24],
            [new IPv4([192, 0, 2, 0]), 24],
            [new IPv4([192, 88, 99, 0]), 24],
            [new IPv4([198, 18, 0, 0]), 15],
            [new IPv4([198, 51, 100, 0]), 24],
            [new IPv4([203, 0, 113, 0]), 24],
            [new IPv4([240, 0, 0, 0]), 4]
          ],
          // RFC7534, RFC7535
          as112: [
            [new IPv4([192, 175, 48, 0]), 24],
            [new IPv4([192, 31, 196, 0]), 24]
          ],
          // RFC7450
          amt: [
            [new IPv4([192, 52, 193, 0]), 24]
          ]
        };
        IPv4.prototype.kind = function() {
          return "ipv4";
        };
        IPv4.prototype.match = function(other, cidrRange) {
          let ref;
          if (cidrRange === void 0) {
            ref = other;
            other = ref[0];
            cidrRange = ref[1];
          }
          if (other.kind() !== "ipv4") {
            throw new Error("ipaddr: cannot match ipv4 address with non-ipv4 one");
          }
          return matchCIDR(this.octets, other.octets, 8, cidrRange);
        };
        IPv4.prototype.prefixLengthFromSubnetMask = function() {
          let cidr = 0;
          let stop = false;
          const zerotable = {
            0: 8,
            128: 7,
            192: 6,
            224: 5,
            240: 4,
            248: 3,
            252: 2,
            254: 1,
            255: 0
          };
          let i2, octet, zeros;
          for (i2 = 3; i2 >= 0; i2 -= 1) {
            octet = this.octets[i2];
            if (octet in zerotable) {
              zeros = zerotable[octet];
              if (stop && zeros !== 0) {
                return null;
              }
              if (zeros !== 8) {
                stop = true;
              }
              cidr += zeros;
            } else {
              return null;
            }
          }
          return 32 - cidr;
        };
        IPv4.prototype.range = function() {
          return ipaddr2.subnetMatch(this, this.SpecialRanges);
        };
        IPv4.prototype.toByteArray = function() {
          return this.octets.slice(0);
        };
        IPv4.prototype.toIPv4MappedAddress = function() {
          return ipaddr2.IPv6.parse(`::ffff:${this.toString()}`);
        };
        IPv4.prototype.toNormalizedString = function() {
          return this.toString();
        };
        IPv4.prototype.toString = function() {
          return this.octets.join(".");
        };
        return IPv4;
      })();
      ipaddr2.IPv4.broadcastAddressFromCIDR = function(string) {
        try {
          const cidr = this.parseCIDR(string);
          const ipInterfaceOctets = cidr[0].toByteArray();
          const subnetMaskOctets = this.subnetMaskFromPrefixLength(cidr[1]).toByteArray();
          const octets = [];
          let i2 = 0;
          while (i2 < 4) {
            octets.push(parseInt(ipInterfaceOctets[i2], 10) | parseInt(subnetMaskOctets[i2], 10) ^ 255);
            i2++;
          }
          return new this(octets);
        } catch (e) {
          throw new Error("ipaddr: the address does not have IPv4 CIDR format", { cause: e });
        }
      };
      ipaddr2.IPv4.isIPv4 = function(string) {
        return this.parser(string) !== null;
      };
      ipaddr2.IPv4.isValid = function(string) {
        try {
          new this(this.parser(string));
          return true;
        } catch {
          return false;
        }
      };
      ipaddr2.IPv4.isValidCIDR = function(string) {
        try {
          this.parseCIDR(string);
          return true;
        } catch {
          return false;
        }
      };
      ipaddr2.IPv4.isValidFourPartDecimal = function(string) {
        if (ipaddr2.IPv4.isValid(string) && string.match(/^(0|[1-9]\d*)(\.(0|[1-9]\d*)){3}$/)) {
          return true;
        } else {
          return false;
        }
      };
      ipaddr2.IPv4.isValidCIDRFourPartDecimal = function(string) {
        const match = string.match(/^(.+)\/(\d+)$/);
        if (!ipaddr2.IPv4.isValidCIDR(string) || !match) {
          return false;
        }
        return ipaddr2.IPv4.isValidFourPartDecimal(match[1]);
      };
      ipaddr2.IPv4.networkAddressFromCIDR = function(string) {
        let cidr, i2, ipInterfaceOctets, octets, subnetMaskOctets;
        try {
          cidr = this.parseCIDR(string);
          ipInterfaceOctets = cidr[0].toByteArray();
          subnetMaskOctets = this.subnetMaskFromPrefixLength(cidr[1]).toByteArray();
          octets = [];
          i2 = 0;
          while (i2 < 4) {
            octets.push(parseInt(ipInterfaceOctets[i2], 10) & parseInt(subnetMaskOctets[i2], 10));
            i2++;
          }
          return new this(octets);
        } catch (e) {
          throw new Error("ipaddr: the address does not have IPv4 CIDR format", { cause: e });
        }
      };
      ipaddr2.IPv4.parse = function(string) {
        const parts = this.parser(string);
        if (parts === null) {
          throw new Error("ipaddr: string is not formatted like an IPv4 Address");
        }
        return new this(parts);
      };
      ipaddr2.IPv4.parseCIDR = function(string) {
        let match;
        if (match = string.match(/^(.+)\/(\d+)$/)) {
          const maskLength = parseInt(match[2]);
          if (maskLength >= 0 && maskLength <= 32) {
            const parsed = [this.parse(match[1]), maskLength];
            Object.defineProperty(parsed, "toString", {
              value: function() {
                return this.join("/");
              }
            });
            return parsed;
          }
        }
        throw new Error("ipaddr: string is not formatted like an IPv4 CIDR range");
      };
      ipaddr2.IPv4.parser = function(string) {
        let match, part, value;
        if (match = string.match(ipv4Regexes.fourOctet)) {
          return (function() {
            const ref = match.slice(1, 6);
            const results2 = [];
            for (let i2 = 0; i2 < ref.length; i2++) {
              part = ref[i2];
              results2.push(parseIntAuto(part));
            }
            return results2;
          })();
        } else if (match = string.match(ipv4Regexes.longValue)) {
          value = parseIntAuto(match[1]);
          if (value > 4294967295 || value < 0) {
            throw new Error("ipaddr: address outside defined range");
          }
          return (function() {
            const results2 = [];
            let shift;
            for (shift = 0; shift <= 24; shift += 8) {
              results2.push(value >> shift & 255);
            }
            return results2;
          })().reverse();
        } else if (match = string.match(ipv4Regexes.twoOctet)) {
          return (function() {
            const ref = match.slice(1, 4);
            const results2 = [];
            value = parseIntAuto(ref[1]);
            if (value > 16777215 || value < 0) {
              throw new Error("ipaddr: address outside defined range");
            }
            results2.push(parseIntAuto(ref[0]));
            results2.push(value >> 16 & 255);
            results2.push(value >> 8 & 255);
            results2.push(value & 255);
            return results2;
          })();
        } else if (match = string.match(ipv4Regexes.threeOctet)) {
          return (function() {
            const ref = match.slice(1, 5);
            const results2 = [];
            value = parseIntAuto(ref[2]);
            if (value > 65535 || value < 0) {
              throw new Error("ipaddr: address outside defined range");
            }
            results2.push(parseIntAuto(ref[0]));
            results2.push(parseIntAuto(ref[1]));
            results2.push(value >> 8 & 255);
            results2.push(value & 255);
            return results2;
          })();
        } else {
          return null;
        }
      };
      ipaddr2.IPv4.subnetMaskFromPrefixLength = function(prefix) {
        prefix = parseInt(prefix);
        if (Number.isNaN(prefix) || prefix < 0 || prefix > 32) {
          throw new Error("ipaddr: invalid IPv4 prefix length");
        }
        const octets = [0, 0, 0, 0];
        let j2 = 0;
        const filledOctetCount = Math.floor(prefix / 8);
        while (j2 < filledOctetCount) {
          octets[j2] = 255;
          j2++;
        }
        if (filledOctetCount < 4) {
          octets[filledOctetCount] = Math.pow(2, prefix % 8) - 1 << 8 - prefix % 8;
        }
        return new this(octets);
      };
      ipaddr2.IPv6 = (function() {
        function IPv6(parts, zoneId) {
          let i2, part;
          if (parts.length === 16) {
            this.parts = [];
            for (i2 = 0; i2 <= 14; i2 += 2) {
              this.parts.push(parts[i2] << 8 | parts[i2 + 1]);
            }
          } else if (parts.length === 8) {
            this.parts = parts;
          } else {
            throw new Error("ipaddr: ipv6 part count should be 8 or 16");
          }
          for (i2 = 0; i2 < this.parts.length; i2++) {
            part = this.parts[i2];
            if (!(0 <= part && part <= 65535)) {
              throw new Error("ipaddr: ipv6 part should fit in 16 bits");
            }
          }
          if (zoneId) {
            this.zoneId = zoneId;
          }
        }
        IPv6.prototype.SpecialRanges = {
          // RFC4291, here and after
          unspecified: [new IPv6([0, 0, 0, 0, 0, 0, 0, 0]), 128],
          linkLocal: [new IPv6([65152, 0, 0, 0, 0, 0, 0, 0]), 10],
          multicast: [new IPv6([65280, 0, 0, 0, 0, 0, 0, 0]), 8],
          loopback: [new IPv6([0, 0, 0, 0, 0, 0, 0, 1]), 128],
          uniqueLocal: [new IPv6([64512, 0, 0, 0, 0, 0, 0, 0]), 7],
          ipv4Mapped: [new IPv6([0, 0, 0, 0, 0, 65535, 0, 0]), 96],
          // RFC3879
          deprecatedSiteLocal: [new IPv6([65216, 0, 0, 0, 0, 0, 0, 0]), 10],
          // RFC6666
          discard: [new IPv6([256, 0, 0, 0, 0, 0, 0, 0]), 64],
          // RFC6145
          rfc6145: [new IPv6([0, 0, 0, 0, 65535, 0, 0, 0]), 96],
          rfc6052: [
            // RFC6052
            [new IPv6([100, 65435, 0, 0, 0, 0, 0, 0]), 96],
            // RFC8215
            [new IPv6([100, 65435, 1, 0, 0, 0, 0, 0]), 48]
          ],
          // RFC3056
          "6to4": [new IPv6([8194, 0, 0, 0, 0, 0, 0, 0]), 16],
          // RFC6052, RFC6146
          teredo: [new IPv6([8193, 0, 0, 0, 0, 0, 0, 0]), 32],
          // RFC5180
          benchmarking: [new IPv6([8193, 2, 0, 0, 0, 0, 0, 0]), 48],
          // RFC7450
          amt: [new IPv6([8193, 3, 0, 0, 0, 0, 0, 0]), 32],
          as112v6: [
            // RFC7535
            [new IPv6([8193, 4, 274, 0, 0, 0, 0, 0]), 48],
            // RFC7534
            [new IPv6([9760, 79, 32768, 0, 0, 0, 0, 0]), 48]
          ],
          // RFC4843
          deprecatedOrchid: [new IPv6([8193, 16, 0, 0, 0, 0, 0, 0]), 28],
          // RFC7343
          orchid2: [new IPv6([8193, 32, 0, 0, 0, 0, 0, 0]), 28],
          // RFC9374
          droneRemoteIdProtocolEntityTags: [new IPv6([8193, 48, 0, 0, 0, 0, 0, 0]), 28],
          // RFC9602
          segmentRouting: [new IPv6([24320, 0, 0, 0, 0, 0, 0, 0]), 16],
          reserved: [
            // RFC3849
            [new IPv6([8193, 0, 0, 0, 0, 0, 0, 0]), 23],
            // RFC2928
            [new IPv6([8193, 3512, 0, 0, 0, 0, 0, 0]), 32],
            // RFC9637
            [new IPv6([16383, 0, 0, 0, 0, 0, 0, 0]), 20]
          ]
        };
        IPv6.prototype.isIPv4MappedAddress = function() {
          return this.range() === "ipv4Mapped";
        };
        IPv6.prototype.kind = function() {
          return "ipv6";
        };
        IPv6.prototype.match = function(other, cidrRange) {
          let ref;
          if (cidrRange === void 0) {
            ref = other;
            other = ref[0];
            cidrRange = ref[1];
          }
          if (other.kind() !== "ipv6") {
            throw new Error("ipaddr: cannot match ipv6 address with non-ipv6 one");
          }
          return matchCIDR(this.parts, other.parts, 16, cidrRange);
        };
        IPv6.prototype.prefixLengthFromSubnetMask = function() {
          let cidr = 0;
          let stop = false;
          const zerotable = {
            0: 16,
            32768: 15,
            49152: 14,
            57344: 13,
            61440: 12,
            63488: 11,
            64512: 10,
            65024: 9,
            65280: 8,
            65408: 7,
            65472: 6,
            65504: 5,
            65520: 4,
            65528: 3,
            65532: 2,
            65534: 1,
            65535: 0
          };
          let part, zeros;
          for (let i2 = 7; i2 >= 0; i2 -= 1) {
            part = this.parts[i2];
            if (part in zerotable) {
              zeros = zerotable[part];
              if (stop && zeros !== 0) {
                return null;
              }
              if (zeros !== 16) {
                stop = true;
              }
              cidr += zeros;
            } else {
              return null;
            }
          }
          return 128 - cidr;
        };
        IPv6.prototype.range = function() {
          return ipaddr2.subnetMatch(this, this.SpecialRanges);
        };
        IPv6.prototype.toByteArray = function() {
          let part;
          const bytes = [];
          const ref = this.parts;
          for (let i2 = 0; i2 < ref.length; i2++) {
            part = ref[i2];
            bytes.push(part >> 8);
            bytes.push(part & 255);
          }
          return bytes;
        };
        IPv6.prototype.toFixedLengthString = function() {
          const addr = (function() {
            const results2 = [];
            for (let i2 = 0; i2 < this.parts.length; i2++) {
              results2.push(padPart(this.parts[i2].toString(16), 4));
            }
            return results2;
          }).call(this).join(":");
          let suffix = "";
          if (this.zoneId) {
            suffix = `%${this.zoneId}`;
          }
          return addr + suffix;
        };
        IPv6.prototype.toIPv4Address = function() {
          if (!this.isIPv4MappedAddress()) {
            throw new Error("ipaddr: trying to convert a generic ipv6 address to ipv4");
          }
          const ref = this.parts.slice(-2);
          const high = ref[0];
          const low = ref[1];
          return new ipaddr2.IPv4([high >> 8, high & 255, low >> 8, low & 255]);
        };
        IPv6.prototype.toNormalizedString = function() {
          const addr = (function() {
            const results2 = [];
            for (let i2 = 0; i2 < this.parts.length; i2++) {
              results2.push(this.parts[i2].toString(16));
            }
            return results2;
          }).call(this).join(":");
          let suffix = "";
          if (this.zoneId) {
            suffix = `%${this.zoneId}`;
          }
          return addr + suffix;
        };
        IPv6.prototype.toRFC5952String = function() {
          const regex = /((^|:)(0(:|$)){2,})/g;
          let suffix = "";
          if (this.zoneId) {
            suffix = `%${this.zoneId}`;
          }
          const normalized = this.toNormalizedString();
          const string = normalized.slice(0, normalized.length - suffix.length);
          let bestMatchIndex = 0;
          let bestMatchLength = -1;
          let bestMatchGroups = -1;
          let match;
          while (match = regex.exec(string)) {
            const groups = (match[0].match(/0/g) || []).length;
            if (groups > bestMatchGroups) {
              bestMatchGroups = groups;
              bestMatchIndex = match.index;
              bestMatchLength = match[0].length;
            }
          }
          if (bestMatchLength < 0) {
            return string + suffix;
          }
          return `${string.substring(0, bestMatchIndex)}::${string.substring(bestMatchIndex + bestMatchLength)}${suffix}`;
        };
        IPv6.prototype.toString = function() {
          return this.toRFC5952String();
        };
        return IPv6;
      })();
      ipaddr2.IPv6.broadcastAddressFromCIDR = function(string) {
        try {
          const cidr = this.parseCIDR(string);
          const ipInterfaceOctets = cidr[0].toByteArray();
          const subnetMaskOctets = this.subnetMaskFromPrefixLength(cidr[1]).toByteArray();
          const octets = [];
          let i2 = 0;
          while (i2 < 16) {
            octets.push(parseInt(ipInterfaceOctets[i2], 10) | parseInt(subnetMaskOctets[i2], 10) ^ 255);
            i2++;
          }
          return new this(octets);
        } catch (e) {
          throw new Error("ipaddr: the address does not have IPv6 CIDR format", { cause: e });
        }
      };
      ipaddr2.IPv6.isIPv6 = function(string) {
        return this.parser(string) !== null;
      };
      ipaddr2.IPv6.isValid = function(string) {
        if (typeof string === "string" && string.indexOf(":") === -1) {
          return false;
        }
        try {
          const addr = this.parser(string);
          new this(addr.parts, addr.zoneId);
          return true;
        } catch {
          return false;
        }
      };
      ipaddr2.IPv6.isValidCIDR = function(string) {
        if (typeof string === "string" && string.indexOf(":") === -1) {
          return false;
        }
        try {
          this.parseCIDR(string);
          return true;
        } catch {
          return false;
        }
      };
      ipaddr2.IPv6.networkAddressFromCIDR = function(string) {
        let cidr, i2, ipInterfaceOctets, octets, subnetMaskOctets;
        try {
          cidr = this.parseCIDR(string);
          ipInterfaceOctets = cidr[0].toByteArray();
          subnetMaskOctets = this.subnetMaskFromPrefixLength(cidr[1]).toByteArray();
          octets = [];
          i2 = 0;
          while (i2 < 16) {
            octets.push(parseInt(ipInterfaceOctets[i2], 10) & parseInt(subnetMaskOctets[i2], 10));
            i2++;
          }
          return new this(octets);
        } catch (e) {
          throw new Error("ipaddr: the address does not have IPv6 CIDR format", { cause: e });
        }
      };
      ipaddr2.IPv6.parse = function(string) {
        const addr = this.parser(string);
        if (addr === null) {
          throw new Error("ipaddr: string is not formatted like an IPv6 Address");
        }
        return new this(addr.parts, addr.zoneId);
      };
      ipaddr2.IPv6.parseCIDR = function(string) {
        let maskLength, match, parsed;
        if (match = string.match(/^(.+)\/(\d+)$/)) {
          maskLength = parseInt(match[2]);
          if (maskLength >= 0 && maskLength <= 128) {
            parsed = [this.parse(match[1]), maskLength];
            Object.defineProperty(parsed, "toString", {
              value: function() {
                return this.join("/");
              }
            });
            return parsed;
          }
        }
        throw new Error("ipaddr: string is not formatted like an IPv6 CIDR range");
      };
      ipaddr2.IPv6.parser = function(string) {
        let addr, i2, match, octet, octets, zoneId;
        if (match = string.match(ipv6Regexes.deprecatedTransitional)) {
          return this.parser(`::ffff:${match[1]}`);
        }
        if (ipv6Regexes.native.test(string)) {
          return expandIPv6(string, 8);
        }
        if (match = string.match(ipv6Regexes.transitional)) {
          zoneId = match[6] || "";
          addr = match[1];
          if (!match[1].endsWith("::")) {
            addr = addr.slice(0, -1);
          }
          addr = expandIPv6(addr + zoneId, 6);
          if (addr && addr.parts) {
            octets = [
              parseInt(match[2]),
              parseInt(match[3]),
              parseInt(match[4]),
              parseInt(match[5])
            ];
            for (i2 = 0; i2 < octets.length; i2++) {
              octet = octets[i2];
              if (!(0 <= octet && octet <= 255)) {
                return null;
              }
            }
            addr.parts.push(octets[0] << 8 | octets[1]);
            addr.parts.push(octets[2] << 8 | octets[3]);
            return {
              parts: addr.parts,
              zoneId: addr.zoneId
            };
          }
        }
        return null;
      };
      ipaddr2.IPv6.subnetMaskFromPrefixLength = function(prefix) {
        prefix = parseInt(prefix);
        if (Number.isNaN(prefix) || prefix < 0 || prefix > 128) {
          throw new Error("ipaddr: invalid IPv6 prefix length");
        }
        const octets = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
        let j2 = 0;
        const filledOctetCount = Math.floor(prefix / 8);
        while (j2 < filledOctetCount) {
          octets[j2] = 255;
          j2++;
        }
        if (filledOctetCount < 16) {
          octets[filledOctetCount] = Math.pow(2, prefix % 8) - 1 << 8 - prefix % 8;
        }
        return new this(octets);
      };
      ipaddr2.fromByteArray = function(bytes) {
        const length = bytes.length;
        if (length === 4) {
          return new ipaddr2.IPv4(bytes);
        } else if (length === 16) {
          return new ipaddr2.IPv6(bytes);
        } else {
          throw new Error("ipaddr: the binary input is neither an IPv6 nor IPv4 address");
        }
      };
      ipaddr2.isValid = function(string) {
        return ipaddr2.IPv6.isValid(string) || ipaddr2.IPv4.isValid(string);
      };
      ipaddr2.isValidCIDR = function(string) {
        return ipaddr2.IPv6.isValidCIDR(string) || ipaddr2.IPv4.isValidCIDR(string);
      };
      ipaddr2.parse = function(string) {
        if (ipaddr2.IPv6.isValid(string)) {
          return ipaddr2.IPv6.parse(string);
        } else if (ipaddr2.IPv4.isValid(string)) {
          return ipaddr2.IPv4.parse(string);
        } else {
          throw new Error("ipaddr: the address has neither IPv6 nor IPv4 format");
        }
      };
      ipaddr2.parseCIDR = function(string) {
        try {
          return ipaddr2.IPv6.parseCIDR(string);
        } catch {
          try {
            return ipaddr2.IPv4.parseCIDR(string);
          } catch (e) {
            throw new Error("ipaddr: the address has neither IPv6 nor IPv4 CIDR format", { cause: e });
          }
        }
      };
      ipaddr2.process = function(string) {
        const addr = this.parse(string);
        if (addr.kind() === "ipv6" && addr.isIPv4MappedAddress()) {
          return addr.toIPv4Address();
        } else {
          return addr;
        }
      };
      ipaddr2.subnetMatch = function(address, rangeList, defaultName) {
        let i2, rangeName, rangeSubnets, subnet;
        if (defaultName === void 0 || defaultName === null) {
          defaultName = "unicast";
        }
        for (rangeName in rangeList) {
          if (Object.prototype.hasOwnProperty.call(rangeList, rangeName)) {
            rangeSubnets = rangeList[rangeName];
            if (rangeSubnets[0] && !(rangeSubnets[0] instanceof Array)) {
              rangeSubnets = [rangeSubnets];
            }
            for (i2 = 0; i2 < rangeSubnets.length; i2++) {
              subnet = rangeSubnets[i2];
              if (address.kind() === subnet[0].kind() && address.match.apply(address, subnet)) {
                return rangeName;
              }
            }
          }
        }
        return defaultName;
      };
      if (typeof module !== "undefined" && module.exports) {
        module.exports = ipaddr2;
      } else {
        root.ipaddr = ipaddr2;
      }
    })(exports);
  }
});

// src/index.ts
import { fileURLToPath as fileURLToPath2 } from "node:url";

// src/plugins.ts
import npa2 from "npm-package-arg";

// ../../packages/server/src/config.ts
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
var DEFAULT_PORT = 17371;
var CONFIG_DIR = process.env.INFINITE_CANVAS_CONFIG_DIR || path.join(os.homedir(), ".infinite-canvas");
var CONFIG_FILE = path.join(CONFIG_DIR, "canvas-mcp.json");
var VERSION = readPackageVersion();
var AGENT_PROMPT = fs.readFileSync(new URL("../agent-instructions.md", import.meta.url), "utf8");
function loadConfig(create = false) {
  try {
    const { url } = JSON.parse(fs.readFileSync(CONFIG_FILE, "utf8"));
    return { url };
  } catch {
    const config2 = { url: `http://127.0.0.1:${Number(process.env.PORT) || DEFAULT_PORT}` };
    if (create) saveConfig(config2);
    return config2;
  }
}
function saveConfig(config2) {
  writeConfigFile(CONFIG_DIR, CONFIG_FILE, config2);
}
function writeConfigFile(dir, file, config2) {
  fs.mkdirSync(dir, { recursive: true, mode: 448 });
  fs.writeFileSync(file, JSON.stringify(config2, null, 2), { mode: 384 });
  fs.chmodSync(dir, 448);
  fs.chmodSync(file, 384);
}
function readPackageVersion() {
  try {
    const pkg = JSON.parse(fs.readFileSync(new URL("../package.json", import.meta.url), "utf8"));
    return pkg.version || "0.0.0";
  } catch {
    return "0.0.0";
  }
}

// ../../packages/server/src/plugins/manager.ts
import { createHash, randomUUID as randomUUID2 } from "node:crypto";
import { mkdir as mkdir2, readFile as readFile2, readdir, realpath, rename as rename2, rm as rm2, stat, writeFile as writeFile2 } from "node:fs/promises";
import path4 from "node:path";
import { gunzipSync } from "node:zlib";

// ../../node_modules/.pnpm/modern-tar@0.8.6/node_modules/modern-tar/dist/packer-By1HVV7Z.js
var FILE = "file";
var LINK = "link";
var SYMLINK = "symlink";
var DIRECTORY = "directory";
var FLAGTYPE = {
  48: FILE,
  49: LINK,
  50: SYMLINK,
  51: "character-device",
  52: "block-device",
  53: DIRECTORY,
  54: "fifo",
  120: "pax-header",
  103: "pax-global-header",
  76: "gnu-long-name",
  75: "gnu-long-link-name"
};
var EMPTY = /* @__PURE__ */ new Uint8Array(0);
var encoder = new TextEncoder();
var decoder = new TextDecoder();
function readString(view, offset, size) {
  if (view[offset] === 0) return "";
  const end = view.indexOf(0, offset);
  const sliceEnd = end === -1 || end > offset + size ? offset + size : end;
  return decoder.decode(view.subarray(offset, sliceEnd));
}
function readOctal(view, offset, size) {
  let value = 0;
  const end = offset + size;
  for (let i2 = offset; i2 < end; i2++) {
    const charCode = view[i2];
    if (charCode === 0) break;
    if (charCode === 32) continue;
    if (charCode < 48 || charCode > 55) throw new Error("Invalid tar number.");
    value = value * 8 + (charCode - 48);
  }
  return value;
}
function readNumeric(view, offset, size) {
  if (view[offset] & 128) {
    let result2 = 0;
    result2 = view[offset] & 127;
    for (let i2 = 1; i2 < size; i2++) result2 = result2 * 256 + view[offset + i2];
    if (!Number.isSafeInteger(result2)) throw new Error("TAR number too large");
    return result2;
  }
  return readOctal(view, offset, size);
}
var isBodyless = (header) => header.type === "directory" || header.type === "symlink" || header.type === "link" || header.type === "character-device" || header.type === "block-device" || header.type === "fifo";
var stripPath = (p, n) => {
  const parts = p.split("/").filter(Boolean);
  return n >= parts.length ? "" : parts.slice(n).join("/");
};
function transformHeader(header, options) {
  const { strip, filter, map } = options;
  if (!strip && !filter && !map) return header;
  const h2 = { ...header };
  if (strip && strip > 0) {
    const newName = stripPath(h2.name, strip);
    if (!newName) return null;
    h2.name = h2.type === "directory" && !newName.endsWith("/") ? `${newName}/` : newName;
    if (h2.linkname) {
      const isAbsolute = h2.linkname.startsWith("/");
      if (isAbsolute || h2.type === "link") {
        const stripped = stripPath(h2.linkname, strip);
        h2.linkname = isAbsolute ? `/${stripped}` || "/" : stripped;
      }
    }
  }
  if (filter?.(h2) === false) return null;
  const result2 = map ? map(h2) : h2;
  if (result2 && (!result2.name?.trim() || result2.name === "." || result2.name === "/")) return null;
  return result2;
}
var INITIAL_CAPACITY = 256;
function createChunkQueue() {
  let chunks = new Array(INITIAL_CAPACITY);
  let capacityMask = chunks.length - 1;
  let head = 0;
  let tail = 0;
  let totalAvailable = 0;
  const consumeFromHead = (count) => {
    const chunk = chunks[head];
    if (count === chunk.length) {
      chunks[head] = EMPTY;
      head = head + 1 & capacityMask;
    } else chunks[head] = chunk.subarray(count);
    totalAvailable -= count;
    if (totalAvailable === 0 && chunks.length > INITIAL_CAPACITY) {
      chunks = new Array(INITIAL_CAPACITY);
      capacityMask = 255;
      head = 0;
      tail = 0;
    }
  };
  function pull(bytes, callback) {
    if (callback) {
      let fed = 0;
      let remaining2 = Math.min(bytes, totalAvailable);
      while (remaining2 > 0) {
        const chunk = chunks[head];
        const toFeed = Math.min(remaining2, chunk.length);
        const segment = toFeed === chunk.length ? chunk : chunk.subarray(0, toFeed);
        consumeFromHead(toFeed);
        remaining2 -= toFeed;
        fed += toFeed;
        if (!callback(segment)) break;
      }
      return fed;
    }
    if (totalAvailable < bytes) return null;
    if (bytes === 0) return EMPTY;
    const firstChunk = chunks[head];
    if (firstChunk.length >= bytes) {
      const view = firstChunk.length === bytes ? firstChunk : firstChunk.subarray(0, bytes);
      consumeFromHead(bytes);
      return view;
    }
    const result2 = new Uint8Array(bytes);
    let copied = 0;
    let remaining = bytes;
    while (remaining > 0) {
      const chunk = chunks[head];
      const toCopy = Math.min(remaining, chunk.length);
      result2.set(toCopy === chunk.length ? chunk : chunk.subarray(0, toCopy), copied);
      copied += toCopy;
      remaining -= toCopy;
      consumeFromHead(toCopy);
    }
    return result2;
  }
  return {
    push: (chunk) => {
      if (chunk.length === 0) return;
      let nextTail = tail + 1 & capacityMask;
      if (nextTail === head) {
        const oldLen = chunks.length;
        const newLen = oldLen * 2;
        const newChunks = new Array(newLen);
        const count = tail - head + oldLen & oldLen - 1;
        if (head < tail) for (let i2 = 0; i2 < count; i2++) newChunks[i2] = chunks[head + i2];
        else {
          const firstPart = oldLen - head;
          for (let i2 = 0; i2 < firstPart; i2++) newChunks[i2] = chunks[head + i2];
          for (let i2 = 0; i2 < tail; i2++) newChunks[firstPart + i2] = chunks[i2];
        }
        chunks = newChunks;
        capacityMask = newLen - 1;
        head = 0;
        tail = count;
        nextTail = tail + 1 & capacityMask;
      }
      chunks[tail] = chunk;
      tail = nextTail;
      totalAvailable += chunk.length;
    },
    available: () => totalAvailable,
    peek: (bytes) => {
      if (totalAvailable < bytes) return null;
      if (bytes === 0) return EMPTY;
      const firstChunk = chunks[head];
      if (firstChunk.length >= bytes) return firstChunk.length === bytes ? firstChunk : firstChunk.subarray(0, bytes);
      const result2 = new Uint8Array(bytes);
      let copied = 0;
      let index = head;
      while (copied < bytes) {
        const chunk = chunks[index];
        const toCopy = Math.min(bytes - copied, chunk.length);
        if (toCopy === chunk.length) result2.set(chunk, copied);
        else result2.set(chunk.subarray(0, toCopy), copied);
        copied += toCopy;
        index = index + 1 & capacityMask;
      }
      return result2;
    },
    discard: (bytes) => {
      if (bytes > totalAvailable) throw new Error("Too many bytes consumed");
      if (bytes === 0) return;
      let remaining = bytes;
      while (remaining > 0) {
        const chunk = chunks[head];
        const toConsume = Math.min(remaining, chunk.length);
        consumeFromHead(toConsume);
        remaining -= toConsume;
      }
    },
    pull
  };
}
var CHECKSUM_SPACE = 32;
function validateChecksum(block) {
  const stored = readOctal(block, 148, 8);
  let sum = 0;
  for (let i2 = 0; i2 < block.length; i2++) if (i2 >= 148 && i2 < 156) sum += CHECKSUM_SPACE;
  else sum += block[i2];
  return stored === sum;
}
function parseUstarHeader(block, strict) {
  if (strict && !validateChecksum(block)) throw new Error("Invalid tar header checksum.");
  const header = {
    name: readString(block, 0, 100),
    mode: readOctal(block, 100, 8),
    uid: readNumeric(block, 108, 8),
    gid: readNumeric(block, 116, 8),
    size: readNumeric(block, 124, 12),
    mtime: /* @__PURE__ */ new Date(readNumeric(block, 136, 12) * 1e3),
    type: FLAGTYPE[block[156]] || "file",
    linkname: readString(block, 157, 100)
  };
  const magic = readString(block, 257, 6);
  if (magic.trim() === "ustar") {
    header.uname = readString(block, 265, 32);
    header.gname = readString(block, 297, 32);
  }
  if (magic === "ustar") header.prefix = readString(block, 345, 155);
  return header;
}
var PAX_MAPPING = {
  path: ["name", (v) => v],
  linkpath: ["linkname", (v) => v],
  size: ["size", (v) => /^\d+$/.test(v) && Number.isSafeInteger(+v) ? +v : NaN],
  mtime: ["mtime", parseFloat],
  uid: ["uid", (v) => parseInt(v, 10)],
  gid: ["gid", (v) => parseInt(v, 10)],
  uname: ["uname", (v) => v],
  gname: ["gname", (v) => v]
};
function parsePax(buffer2) {
  const overrides = /* @__PURE__ */ Object.create(null);
  const pax = /* @__PURE__ */ Object.create(null);
  let isPax = false;
  let offset = 0;
  while (offset < buffer2.length) {
    const spaceIndex = buffer2.indexOf(32, offset);
    if (spaceIndex === -1) break;
    const length = parseInt(decoder.decode(buffer2.subarray(offset, spaceIndex)), 10);
    if (!(length > 0)) break;
    const recordEnd = offset + length;
    const recordStr = decoder.decode(buffer2.subarray(spaceIndex + 1, recordEnd - 1));
    const equalsIndex = recordStr.indexOf("=");
    if (equalsIndex > 0) {
      const key2 = recordStr.slice(0, equalsIndex);
      const value = recordStr.slice(equalsIndex + 1);
      pax[key2] = value;
      isPax = true;
      if (Object.hasOwn(PAX_MAPPING, key2)) {
        const [targetKey, parser] = PAX_MAPPING[key2];
        const parsedValue = parser(value);
        if (typeof parsedValue === "string" || !Number.isNaN(parsedValue)) overrides[targetKey] = parsedValue;
      }
    }
    offset = recordEnd;
  }
  if (isPax) overrides.pax = pax;
  return overrides;
}
function applyOverrides(header, overrides) {
  if (overrides.name !== void 0) header.name = overrides.name;
  if (overrides.linkname !== void 0) header.linkname = overrides.linkname;
  if (overrides.size !== void 0) header.size = overrides.size;
  if (overrides.mtime !== void 0) header.mtime = /* @__PURE__ */ new Date(overrides.mtime * 1e3);
  if (overrides.uid !== void 0) header.uid = overrides.uid;
  if (overrides.gid !== void 0) header.gid = overrides.gid;
  if (overrides.uname !== void 0) header.uname = overrides.uname;
  if (overrides.gname !== void 0) header.gname = overrides.gname;
  if (overrides.pax) header.pax = Object.assign({}, header.pax ?? {}, overrides.pax);
}
function getMetaParser(type) {
  switch (type) {
    case "pax-global-header":
    case "pax-header":
      return parsePax;
    case "gnu-long-name":
      return (data) => ({ name: readString(data, 0, data.length) });
    case "gnu-long-link-name":
      return (data) => ({ linkname: readString(data, 0, data.length) });
    default:
      return;
  }
}
var STATE_HEADER = 0;
var STATE_BODY = 1;
var MAX_META_SIZE = 8388608;
var MAX_GLOBAL_PAX_KEYS = 512;
var truncateErr = /* @__PURE__ */ new Error("Tar archive is truncated.");
function createUnpacker(options = {}) {
  const strict = options.strict ?? false;
  const { available, peek, push, discard, pull } = createChunkQueue();
  let state = STATE_HEADER;
  let ended = false;
  let done = false;
  let eof = false;
  let currentEntry = null;
  const paxGlobals = {};
  let nextEntryOverrides = {};
  const unpacker = {
    isEntryActive: () => state === STATE_BODY,
    isBodyComplete: () => !currentEntry || currentEntry.remaining === 0,
    canFinish: () => !currentEntry || available() >= currentEntry.remaining + currentEntry.padding,
    bodyBytes: () => currentEntry && currentEntry.remaining > 0 ? Math.min(currentEntry.remaining, available()) : 0,
    available,
    write(chunk) {
      if (ended) throw new Error("Archive already ended.");
      if (eof) {
        if (strict) checkPadding(chunk);
        return;
      }
      push(chunk);
    },
    end() {
      ended = true;
    },
    readHeader() {
      if (state !== STATE_HEADER) throw new Error("Cannot read header while an entry is active");
      if (done) return void 0;
      while (!done) {
        if (available() < 512) {
          if (ended) {
            if (available() > 0 && strict) throw truncateErr;
            done = true;
            return;
          }
          return null;
        }
        const headerBlock = peek(512);
        if (isZeroBlock(headerBlock)) {
          if (available() < 1024) {
            if (ended) {
              if (strict) throw truncateErr;
              done = true;
              return;
            }
            return null;
          }
          if (isZeroBlock(peek(1024).subarray(512))) {
            discard(1024);
            done = true;
            eof = true;
            if (strict) pull(available(), checkPadding);
            else discard(available());
            return;
          }
          if (strict) throw new Error("Invalid tar header.");
          discard(512);
          continue;
        }
        let internalHeader;
        try {
          internalHeader = parseUstarHeader(headerBlock, strict);
        } catch (err2) {
          if (strict) throw err2;
          discard(512);
          continue;
        }
        const metaParser = getMetaParser(internalHeader.type);
        if (metaParser) {
          if (internalHeader.size > MAX_META_SIZE) throw new Error("Tar metadata entry exceeds maximum size.");
          const paddedSize = internalHeader.size + (-internalHeader.size & 511);
          if (available() < 512 + paddedSize) {
            if (ended && strict) throw truncateErr;
            return null;
          }
          discard(512);
          const overrides = metaParser(pull(paddedSize).subarray(0, internalHeader.size));
          if (nextEntryOverrides.pax) nextEntryOverrides = {};
          const target = internalHeader.type === "pax-global-header" ? paxGlobals : nextEntryOverrides;
          if (target === paxGlobals && overrides.pax && Object.keys(overrides.pax).length > MAX_GLOBAL_PAX_KEYS) throw new Error("Too many global attributes.");
          for (const key2 in overrides) target[key2] = overrides[key2];
          continue;
        }
        discard(512);
        const header = internalHeader;
        if (internalHeader.prefix) header.name = `${internalHeader.prefix}/${header.name}`;
        applyOverrides(header, paxGlobals);
        applyOverrides(header, nextEntryOverrides);
        let archiveSize = header.size;
        if (isBodyless(header)) {
          archiveSize = 0;
          header.size = 0;
        } else if (header.name.endsWith("/") && header.type === "file") {
          header.type = DIRECTORY;
          header.size = 0;
        }
        nextEntryOverrides = {};
        currentEntry = {
          header,
          remaining: archiveSize,
          padding: -archiveSize & 511
        };
        state = STATE_BODY;
        return header;
      }
    },
    streamBody(callback) {
      if (state !== STATE_BODY || !currentEntry || currentEntry.remaining === 0) return 0;
      const bytesToFeed = Math.min(currentEntry.remaining, available());
      if (bytesToFeed === 0) return 0;
      const fed = pull(bytesToFeed, callback);
      currentEntry.remaining -= fed;
      return fed;
    },
    skipPadding() {
      if (state !== STATE_BODY || !currentEntry) return true;
      if (currentEntry.remaining > 0) throw new Error("Body not fully consumed");
      if (available() < currentEntry.padding) return false;
      discard(currentEntry.padding);
      currentEntry = null;
      state = STATE_HEADER;
      return true;
    },
    skipEntry() {
      if (state !== STATE_BODY || !currentEntry) return true;
      const toDiscard = Math.min(currentEntry.remaining, available());
      if (toDiscard > 0) {
        discard(toDiscard);
        currentEntry.remaining -= toDiscard;
      }
      if (currentEntry.remaining > 0) return false;
      return unpacker.skipPadding();
    },
    finish() {
      if (strict && !eof) throw truncateErr;
    }
  };
  return unpacker;
}
function isZeroBlock(block) {
  if (block.length === 0) return true;
  if (block[0] !== 0) return false;
  if (block.byteOffset % 8 === 0 && block.length % 8 === 0) {
    const view = new BigUint64Array(block.buffer, block.byteOffset, block.length / 8);
    for (let i2 = 0; i2 < view.length; i2++) if (view[i2] !== 0n) return false;
    return true;
  }
  for (let i2 = 0; i2 < block.length; i2++) if (block[i2] !== 0) return false;
  return true;
}
function checkPadding(chunk) {
  if (!isZeroBlock(chunk)) throw new Error("Invalid EOF.");
  return true;
}

// ../../node_modules/.pnpm/modern-tar@0.8.6/node_modules/modern-tar/dist/web/index.js
async function streamToBuffer(stream) {
  const chunks = [];
  const reader = stream.getReader();
  let totalLength = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      totalLength += value.length;
    }
    const result2 = new Uint8Array(totalLength);
    let offset = 0;
    for (const chunk of chunks) {
      result2.set(chunk, offset);
      offset += chunk.length;
    }
    return result2;
  } finally {
    reader.releaseLock();
  }
}
var drain = (stream) => stream.pipeTo(new WritableStream());
var BUFFER_LIMIT = 1048576;
var RESUME_LIMIT = BUFFER_LIMIT / 2;
function createTarDecoder(options = {}) {
  const unpacker = createUnpacker(options);
  const strict = options.strict ?? false;
  let controller = null;
  let bodyController = null;
  let pumping = false;
  let blocked = false;
  let resume = null;
  let abortHooked = false;
  let eofReached = false;
  let sourceEnded = false;
  let closed = false;
  const unblock = () => {
    resume?.();
    resume = null;
  };
  const closeBody = () => {
    try {
      bodyController?.close();
    } catch {
    }
    bodyController = null;
  };
  const fail = (reason) => {
    if (closed) return;
    closed = true;
    try {
      bodyController?.error(reason);
    } catch {
    }
    bodyController = null;
    try {
      controller.error(reason);
    } catch {
    }
    controller = null;
    unblock();
  };
  const finish = () => {
    if (closed) return;
    closed = true;
    closeBody();
    try {
      controller.close();
    } catch {
    }
    controller = null;
    unblock();
  };
  const truncateOrFinish = () => {
    if (strict) throw new Error("Tar archive is truncated.");
    finish();
  };
  const pump = () => {
    if (pumping || closed || !controller) return;
    blocked = false;
    pumping = true;
    try {
      while (true) {
        if (eofReached) {
          if (sourceEnded) finish();
          break;
        }
        if (unpacker.isEntryActive()) {
          if (sourceEnded && !unpacker.canFinish()) {
            truncateOrFinish();
            break;
          }
          if (bodyController) {
            if ((bodyController.desiredSize ?? 1) <= 0) {
              blocked = true;
              break;
            }
            if (unpacker.streamBody((c) => (bodyController.enqueue(c), (bodyController.desiredSize ?? 1) > 0)) === 0 && !unpacker.isBodyComplete()) {
              if (sourceEnded) truncateOrFinish();
              break;
            }
          } else if (!unpacker.skipEntry()) {
            if (sourceEnded) truncateOrFinish();
            break;
          }
          if (unpacker.isBodyComplete()) {
            closeBody();
            if (!unpacker.skipPadding()) {
              if (sourceEnded) truncateOrFinish();
              break;
            }
          }
        } else {
          if ((controller.desiredSize ?? 0) < 0) {
            blocked = true;
            break;
          }
          const header = unpacker.readHeader();
          if (header === null) {
            if (sourceEnded) finish();
            break;
          }
          if (header === void 0) {
            if (sourceEnded) {
              unpacker.finish();
              finish();
              break;
            }
            eofReached = true;
            break;
          }
          controller.enqueue({
            header,
            body: new ReadableStream({
              start(c) {
                if (header.size === 0) c.close();
                else bodyController = c;
              },
              pull: pump,
              cancel() {
                bodyController = null;
                pump();
              }
            })
          });
        }
      }
    } catch (error) {
      fail(error);
      throw error;
    } finally {
      pumping = false;
    }
    if (resume && (!blocked || unpacker.available() < RESUME_LIMIT)) unblock();
  };
  return {
    readable: new ReadableStream({
      start(c) {
        controller = c;
      },
      pull: pump,
      cancel(reason) {
        unpacker.end();
        if (reason !== void 0) fail(reason);
        else finish();
      }
    }, { highWaterMark: 2 }),
    writable: new WritableStream({
      write(chunk, controller2) {
        try {
          unpacker.write(chunk);
          pump();
          if (blocked && unpacker.available() >= BUFFER_LIMIT) {
            if (!abortHooked) {
              controller2.signal.onabort = unblock;
              abortHooked = true;
            }
            return new Promise((resolve) => resume = resolve);
          }
        } catch (error) {
          fail(error);
          throw error;
        }
      },
      close() {
        try {
          sourceEnded = true;
          unpacker.end();
          pump();
        } catch (error) {
          fail(error);
          throw error;
        }
      },
      abort(reason) {
        fail(reason);
      }
    })
  };
}
async function unpackTar(archive, options = {}) {
  if (!(archive instanceof ReadableStream)) return unpackTarBuffer(archive instanceof Uint8Array ? archive : new Uint8Array(archive), options);
  const results2 = [];
  const reader = archive.pipeThrough(createTarDecoder(options)).getReader();
  try {
    while (true) {
      const { done, value: entry } = await reader.read();
      if (done) break;
      let processedHeader;
      try {
        processedHeader = transformHeader(entry.header, options);
      } catch (error) {
        await entry.body.cancel();
        throw error;
      }
      if (processedHeader === null) {
        await drain(entry.body);
        continue;
      }
      if (isBodyless(processedHeader)) {
        await drain(entry.body);
        results2.push({ header: processedHeader });
      } else results2.push({
        header: processedHeader,
        data: await streamToBuffer(entry.body)
      });
    }
  } catch (error) {
    await reader.cancel(error).catch(() => {
    });
    throw error;
  } finally {
    reader.releaseLock();
  }
  return results2;
}
function unpackTarBuffer(archive, options) {
  const unpacker = createUnpacker(options);
  const strict = options.strict ?? false;
  const results2 = [];
  unpacker.write(archive);
  unpacker.end();
  while (true) {
    const header = unpacker.readHeader();
    if (header === void 0) break;
    if (header === null) {
      if (strict) throw new Error("Tar archive is truncated.");
      break;
    }
    const processedHeader = transformHeader(header, options);
    if (processedHeader === null) {
      const skipped = unpacker.skipEntry();
      if (!skipped && strict) throw new Error("Tar archive is truncated.");
      if (!skipped) break;
      continue;
    }
    if (isBodyless(processedHeader)) {
      const skipped = unpacker.skipEntry();
      if (!skipped && strict) throw new Error("Tar archive is truncated.");
      results2.push({ header: processedHeader });
      if (!skipped) break;
      continue;
    }
    let size = header.size;
    if (size < 0 || !unpacker.canFinish()) {
      if (strict) throw new Error("Tar archive is truncated.");
      size = unpacker.bodyBytes();
    }
    const data = new Uint8Array(size);
    let offset = 0;
    unpacker.streamBody((chunk) => {
      data.set(chunk, offset);
      offset += chunk.length;
      return true;
    });
    const bodyComplete = unpacker.isBodyComplete();
    let paddingComplete = true;
    if (bodyComplete) {
      paddingComplete = unpacker.skipPadding();
      if (!paddingComplete && strict) throw new Error("Tar archive is truncated.");
    }
    results2.push({
      header: processedHeader,
      data
    });
    if (!bodyComplete || !paddingComplete) break;
  }
  unpacker.finish();
  return results2;
}

// ../../packages/server/src/plugins/manager.ts
import npa from "npm-package-arg";

// ../../packages/shared/src/plugins.ts
import { z } from "zod";
import { maxSatisfying, satisfies } from "semver";
var DEFAULT_PLUGIN_REGISTRY = "";
var PLUGIN_API_VERSION = 3;
var PLUGIN_PACKAGE_MAX_BYTES = 30 * 1024 * 1024;
var PLUGIN_ARCHIVE_MAX_BYTES = 128 * 1024 * 1024;
var entrySchema = z.string().regex(/^(?!\/)(?!.*(?:^|\/)\.\.(?:\/|$))[^\\]+\.(?:m?js)$/);
var pluginIdSchema = z.string().regex(/^[a-z0-9][a-z0-9-]*$/).refine((id4) => !["plugin-manager", "builtin", "data", "files"].includes(id4));
var extensionIdSchema = z.string().regex(/^[a-z0-9][a-z0-9-]*:[^:\s]+$/);
var scopeSchema = z.enum(["application", "workspace", "project", "view"]);
var projectDomainDeclarationSchema = z.object({ id: z.string().regex(/^[a-z0-9][a-z0-9-]*$/), dataVersion: z.number().int().positive() }).strict();
var pluginManifestSchema = z.object({
  id: pluginIdSchema,
  name: z.string().min(1),
  client: entrySchema,
  // 包内展示资源，不依赖客户端插件运行。
  icon: z.string().regex(/^(?!\/)(?!.*(?:^|\/)\.\.(?:\/|$))[^\\?#%:]+\.(?:png|svg|webp|jpg|jpeg|ico)$/i).optional(),
  readme: z.string().regex(/^(?!\/)(?!.*(?:^|\/)\.\.(?:\/|$))[^\\?#%:]+\.md$/i).optional()
}).strict();
var pluginPackageSchema = z.object({
  name: z.string().min(1),
  version: z.string().min(1),
  description: z.string().optional(),
  author: z.string().optional(),
  infiniteCanvas: pluginManifestSchema
});
var pluginMetaSchema = z.object({ name: z.string().min(1), description: z.string().optional(), version: z.string().optional(), author: z.string().optional() });
var pluginInstallSchema = z.object({ name: z.string().min(1), version: z.string().min(1), host: z.string().min(1) }).strict();
var pluginVersionSchema = z.object({ tarball: z.string().min(1), integrity: z.string().min(1), host: z.string().min(1), pluginApi: z.number().int().positive() }).strict();
var pluginIndexSchema = z.object({
  version: z.literal(1),
  plugins: z.array(z.object({ name: z.string().min(1), title: z.string().min(1), description: z.string().optional(), author: z.string().optional(), icon: z.string().optional(), versions: z.record(z.string(), pluginVersionSchema) }).strict())
}).strict();
var pluginRegistrySchema = z.object({ registry: z.string().url().refine((value) => ["http:", "https:"].includes(new URL(value).protocol) && new URL(value).pathname.endsWith(".json")) }).strict();
var pluginJsonSchema = z.lazy(() => z.union([z.null(), z.boolean(), z.number().finite(), z.string(), z.array(pluginJsonSchema), z.custom((value) => value !== null && typeof value === "object" && (Object.getPrototypeOf(value) === Object.prototype || Object.getPrototypeOf(value) === null)).pipe(z.record(pluginJsonSchema))]));
var clientPath = z.string().min(1).refine((path13) => !/[\\%:?#\p{Cc}]/u.test(path13) && path13.split("/").every((part) => part && part !== "." && part !== ".."));
var clientIndex = z.object({ files: z.array(clientPath), styles: z.array(clientPath) }).strict();
function readPluginClientFiles(pkg, generation, index) {
  const entry = pkg.infiniteCanvas.client;
  const parsed = clientIndex.safeParse(index === void 0 ? { files: [entry], styles: [] } : index);
  if (!generation || !parsed.success) throw new PluginError("PLUGIN_INVALID");
  const { files, styles } = parsed.data;
  const folder = entry.slice(0, entry.lastIndexOf("/") + 1);
  if (!files.includes(entry) || new Set(files).size !== files.length || new Set(styles).size !== styles.length || files.some((file) => !file.startsWith(folder) || file.endsWith(".map") || file.endsWith(".files.json") || file.split("/").includes("node_modules") || file.split("/").pop() === "package.json") || styles.some((file) => !file.endsWith(".css") || !files.includes(file))) throw new PluginError("PLUGIN_INVALID");
  return { generation, files, styles };
}
var pluginErrorMessages = {
  PLUGIN_INVALID: "\u8FD9\u4E2A\u8F6F\u4EF6\u5305\u4E0D\u662F\u53EF\u7528\u7684\u753B\u5E03\u63D2\u4EF6\uFF0C\u8BF7\u68C0\u67E5\u5305\u540D\u548C\u7248\u672C\u3002",
  PLUGIN_INCOMPATIBLE: "\u8FD9\u4E2A\u63D2\u4EF6\u6682\u65F6\u6CA1\u6709\u9002\u914D\u5F53\u524D\u8F6F\u4EF6\u7248\u672C\u7684\u7248\u672C\uFF0C\u8BF7\u66F4\u65B0\u8F6F\u4EF6\u540E\u518D\u5B89\u88C5\u3002",
  PLUGIN_DOWNLOAD_FAILED: "\u65E0\u6CD5\u83B7\u53D6\u63D2\u4EF6\uFF0C\u8BF7\u68C0\u67E5\u4E0B\u8F7D\u6E90\u5730\u5740\u548C\u7F51\u7EDC\u540E\u91CD\u8BD5\u3002",
  PLUGIN_INSTALL_FAILED: "\u63D2\u4EF6\u5B89\u88C5\u672A\u5B8C\u6210\uFF0C\u8BF7\u68C0\u67E5\u63D2\u4EF6\u540D\u79F0\u3001\u7248\u672C\u548C\u4E0B\u8F7D\u6E90\u540E\u91CD\u8BD5\u3002",
  PLUGIN_PACKAGE_TOO_LARGE: "\u63D2\u4EF6\u5305\u8D85\u8FC7 30 MB\uFF0C\u8BF7\u7CBE\u7B80\u7D20\u6750\u540E\u91CD\u8BD5\u3002",
  PLUGIN_PACKAGE_INVALID: "\u65E0\u6CD5\u8BFB\u53D6\u63D2\u4EF6\u5305\uFF0C\u8BF7\u786E\u8BA4\u4E0A\u4F20\u7684\u662F pnpm pack \u751F\u6210\u7684 .tgz \u6587\u4EF6\u3002",
  PLUGIN_LOAD_FAILED: "\u63D2\u4EF6\u542F\u52A8\u5931\u8D25\uFF0C\u8BF7\u505C\u7528\u540E\u91CD\u65B0\u542F\u7528\uFF0C\u6216\u66F4\u65B0\u63D2\u4EF6\u3002",
  PLUGIN_NOT_FOUND: "\u63D2\u4EF6\u5DF2\u4E0D\u53EF\u7528\uFF0C\u8BF7\u91CD\u65B0\u5B89\u88C5\u3002",
  PLUGIN_TASK_UNAVAILABLE: "\u65E0\u6CD5\u67E5\u770B\u8FD9\u9879\u4EFB\u52A1\uFF0C\u8BF7\u4F7F\u7528\u53D1\u8D77\u4EFB\u52A1\u7684\u63D2\u4EF6\u5E76\u6253\u5F00\u539F\u4F5C\u54C1\u3002",
  PLUGIN_CHAT_BUSY: "\u4F1A\u8BDD\u6B63\u5728\u4F7F\u7528\u3002\u8BF7\u5148\u5904\u7406\u672A\u53D1\u9001\u7684\u8349\u7A3F\uFF0C\u7B49\u56DE\u590D\u548C\u4FDD\u5B58\u7ED3\u675F\u540E\u91CD\u8BD5\u3002",
  PLUGIN_CONFLICT: "\u63D2\u4EF6\u7684\u529F\u80FD\u6807\u8BC6\u4E0E\u5DF2\u6709\u529F\u80FD\u91CD\u590D\uFF0C\u8BF7\u8054\u7CFB\u63D2\u4EF6\u4F5C\u8005\u8C03\u6574\u3002",
  PLUGIN_CONTRACT_MISMATCH: "\u63D2\u4EF6\u529F\u80FD\u4E0E\u5F53\u524D\u7248\u672C\u4E0D\u5339\u914D\uFF0C\u8BF7\u66F4\u65B0\u76F8\u5173\u63D2\u4EF6\u3002",
  PLUGIN_SCOPE_CLOSED: "\u5F53\u524D\u9875\u9762\u5DF2\u5173\u95ED\uFF0C\u63D2\u4EF6\u64CD\u4F5C\u5DF2\u53D6\u6D88\u3002",
  PLUGIN_INACTIVE: "\u63D2\u4EF6\u5DF2\u505C\u7528\uFF0C\u5F53\u524D\u64CD\u4F5C\u5DF2\u53D6\u6D88\u3002",
  PLUGIN_PROJECT_CHANGED: "\u753B\u5E03\u5DF2\u5207\u6362\uFF0C\u5F53\u524D\u64CD\u4F5C\u5DF2\u53D6\u6D88\u3002",
  PLUGIN_OPERATION_FAILED: "\u63D2\u4EF6\u64CD\u4F5C\u672A\u5B8C\u6210\uFF0C\u8BF7\u91CD\u8BD5\u6216\u8054\u7CFB\u63D2\u4EF6\u4F5C\u8005\u3002",
  PLUGIN_DEVELOPMENT_ONLY: "\u8BF7\u5728\u5F00\u53D1\u6A21\u5F0F\u4E2D\u52A0\u8F7D\u672C\u5730\u63D2\u4EF6\u3002"
};
var PluginError = class extends Error {
  constructor(code, options) {
    super(pluginErrorMessages[code], options);
    this.code = code;
  }
  code;
};
function readPluginPackage(value) {
  const result2 = pluginPackageSchema.safeParse(value);
  if (result2.success) return result2.data;
  throw new PluginError("PLUGIN_INVALID");
}
function getPluginErrorMessage(error) {
  return error instanceof PluginError ? pluginErrorMessages[error.code] : pluginErrorMessages.PLUGIN_OPERATION_FAILED;
}
function pluginIdFromName(name) {
  const id4 = name.replace(/^@[^/]+\//, "").replace(/^canvas-plugin-/, "");
  if (!pluginIdSchema.safeParse(id4).success) throw new PluginError("PLUGIN_INVALID");
  return id4;
}
function createPluginPackage(source, has, id4 = pluginIdFromName(source.name), meta) {
  const client = ["dist/client.js", "client.js"].find(has);
  if (!client) throw new PluginError("PLUGIN_INVALID");
  const author = meta?.author ?? (typeof source.author === "object" ? source.author.name : source.author);
  return readPluginPackage({
    name: source.name,
    version: meta?.version ?? source.version ?? "local",
    description: meta?.description ?? source.description,
    author,
    infiniteCanvas: { id: id4, name: meta?.name ?? id4, client, icon: ["icon.svg", "icon.png", "icon.webp"].find(has), readme: ["GUIDE.md", "README.md"].find(has) }
  });
}
function pluginArchiveFiles(entries) {
  const files = /* @__PURE__ */ new Map();
  for (const { header, data } of entries) {
    if (header.type !== "file") continue;
    const file = header.name.slice("package/".length);
    if (!header.name.startsWith("package/") || !data || !clientPath.safeParse(file).success || files.has(file)) throw new PluginError("PLUGIN_PACKAGE_INVALID");
    files.set(file, data);
  }
  if (!files.has("package.json")) throw new PluginError("PLUGIN_PACKAGE_INVALID");
  return files;
}
function readPluginArchive(files) {
  try {
    const read = (file) => JSON.parse(new TextDecoder().decode(files.get(file)));
    return createPluginPackage(read("package.json"), (file) => files.has(file), void 0, files.has("plugin.json") ? pluginMetaSchema.parse(read("plugin.json")) : void 0);
  } catch (error) {
    throw error instanceof PluginError ? error : new PluginError("PLUGIN_PACKAGE_INVALID", { cause: error });
  }
}
async function fetchPluginIndex(fetchResource2, registry, signal) {
  const result2 = pluginIndexSchema.safeParse(await (await fetchResource2(registry, signal)).json());
  if (!result2.success) throw new PluginError("PLUGIN_DOWNLOAD_FAILED", { cause: result2.error });
  return { ...result2.data, plugins: result2.data.plugins.map((entry) => ({ ...entry, icon: entry.icon && new URL(entry.icon, registry).href })) };
}
var isPluginVersionCompatible = (entry, host) => entry.pluginApi === PLUGIN_API_VERSION && satisfies(host, entry.host, { includePrerelease: true });
function selectPluginVersion(entry, version, host) {
  const compatible = Object.keys(entry.versions).filter((item) => isPluginVersionCompatible(entry.versions[item], host));
  return maxSatisfying(compatible, version === "latest" ? "*" : version) ?? void 0;
}
async function fetchPluginTarball(fetchResource2, registry, request2, signal) {
  const entry = (await fetchPluginIndex(fetchResource2, registry, signal)).plugins.find((item) => item.name === request2.name);
  if (!entry) throw new PluginError("PLUGIN_INVALID");
  const version = selectPluginVersion(entry, request2.version, request2.host);
  if (!version) throw new PluginError("PLUGIN_INCOMPATIBLE");
  const selected = entry.versions[version];
  const bytes = new Uint8Array(await (await fetchResource2(new URL(selected.tarball, registry).href, signal)).arrayBuffer());
  if (bytes.byteLength > PLUGIN_PACKAGE_MAX_BYTES) throw new PluginError("PLUGIN_PACKAGE_TOO_LARGE");
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-512", bytes));
  if (selected.integrity !== `sha512-${btoa(String.fromCharCode(...digest))}`) throw new PluginError("PLUGIN_INVALID");
  return { bytes, version };
}

// ../../packages/server/src/storage/records.ts
import { randomUUID } from "node:crypto";
import { mkdir, readFile, rename, rm, writeFile } from "node:fs/promises";
import path2 from "node:path";
async function readDiskJson(file) {
  try {
    return JSON.parse(await readFile(file, "utf8"));
  } catch (error) {
    if (error.code === "ENOENT") return null;
    throw error;
  }
}
async function writeDiskJson(file, value) {
  await mkdir(path2.dirname(file), { recursive: true, mode: 448 });
  const temporary = `${file}.${randomUUID()}.tmp`;
  try {
    await writeFile(temporary, JSON.stringify(value, null, 2), { mode: 384 });
    await rename(temporary, file);
  } finally {
    await rm(temporary, { force: true });
  }
}

// ../../packages/server/src/utils/logger.ts
import fs2 from "node:fs";
import os2 from "node:os";
import path3 from "node:path";
import { inspect } from "node:util";
import winston, { format, transports } from "winston";

// ../../packages/server/src/utils/date.ts
function formatDateForFilename(date = /* @__PURE__ */ new Date()) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

// ../../packages/server/src/utils/logger.ts
var Logger = class {
  enabled = process.argv.includes("--debug");
  filePath = this.enabled ? path3.join(os2.homedir(), ".infinite-canvas", "logs", `infinite-canvas-${formatDateForFilename()}.log`) : "";
  logger;
  /** 普通模式输出 Info 以上日志，Debug 模式额外输出 Debug 并写入文件。 */
  constructor() {
    const line = format.printf(({ level, message: message2, timestamp: timestamp3, details }) => `${timestamp3} ${level.toUpperCase()} ${message2}${formatDetails(details)}`);
    const output = format.combine(format.timestamp({ format: "YYYY-MM-DD HH:mm:ss" }), line);
    if (this.enabled) fs2.mkdirSync(path3.dirname(this.filePath), { recursive: true });
    this.logger = winston.createLogger({
      level: this.enabled ? "debug" : "info",
      transports: [
        new transports.Console({ format: output, stderrLevels: ["error"] }),
        ...this.enabled ? [new transports.File({ filename: this.filePath, format: output })] : []
      ]
    });
  }
  /** 输出 Debug 级别日志。 */
  debug(message2, details) {
    if (details === void 0) this.logger.debug(message2);
    else this.logger.debug(message2, { details: sanitize(details) });
  }
  /** 输出 Info 级别日志。 */
  info(message2, details) {
    if (details === void 0) this.logger.info(message2);
    else this.logger.info(message2, { details: sanitize(details) });
  }
  /** 输出 Warn 级别日志。 */
  warn(message2, details) {
    if (details === void 0) this.logger.warn(message2);
    else this.logger.warn(message2, { details: sanitize(details) });
  }
  /** 输出 Error 级别日志。 */
  error(message2, details) {
    if (details === void 0) this.logger.error(message2);
    else this.logger.error(message2, { details: sanitize(details) });
  }
};
function formatDetails(details) {
  if (details === void 0) return "";
  if (!details || typeof details !== "object" || Array.isArray(details)) return ` ${inspect(details, { depth: null, breakLength: Infinity })}`;
  const text2 = Object.entries(details).filter(([, value]) => value !== void 0).map(([key2, value]) => `${key2}=${inspect(value, { depth: null, breakLength: Infinity })}`).join(" ");
  return text2 ? ` ${text2}` : "";
}
function sanitize(value, key2 = "", seen = /* @__PURE__ */ new WeakSet()) {
  if (/token|authorization|api.?key|dataurl/i.test(key2)) return "[REDACTED]";
  if (typeof value === "string" && value.startsWith("data:")) return `[DATA URL ${value.length} chars]`;
  if (value instanceof Error) return { name: value.name, message: value.message, stack: value.stack };
  if (!value || typeof value !== "object") return value;
  if (seen.has(value)) return "[CIRCULAR]";
  seen.add(value);
  if (Array.isArray(value)) return value.map((item) => sanitize(item, key2, seen));
  return Object.fromEntries(Object.entries(value).map(([field, item]) => [field, sanitize(item, field, seen)]));
}
var logger = new Logger();

// ../../packages/server/src/plugins/manager.ts
function isPluginFolder(name) {
  try {
    return pluginIdFromName(name) === name;
  } catch {
    return false;
  }
}
async function fetchResource(url, signal) {
  const response = await fetch(url, { signal });
  if (!response.ok) throw new PluginError("PLUGIN_DOWNLOAD_FAILED");
  return response;
}
function unpackFiles(bytes) {
  if (bytes.byteLength > PLUGIN_PACKAGE_MAX_BYTES) throw new PluginError("PLUGIN_PACKAGE_TOO_LARGE");
  return Promise.resolve().then(() => unpackTar(
    gunzipSync(bytes, { maxOutputLength: PLUGIN_ARCHIVE_MAX_BYTES }), { strict: true }
  )).then(pluginArchiveFiles, (error) => {
    if (error.code === "ERR_BUFFER_TOO_LARGE") throw new PluginError("PLUGIN_PACKAGE_TOO_LARGE");
    throw new PluginError("PLUGIN_PACKAGE_INVALID", { cause: error });
  });
}
var PluginManager = class {
  constructor(storage, skipThirdPartyPlugins = false) {
    this.storage = storage;
    this.skipThirdPartyPlugins = skipThirdPartyPlugins;
  }
  storage;
  skipThirdPartyPlugins;
  queue = Promise.resolve();
  recoveryAllowed = /* @__PURE__ */ new Set();
  controller = new AbortController();
  recovered;
  get root() {
    return path4.join(this.storage.directory, "plugins");
  }
  async state() {
    const saved = (await this.storage.read("privateConfig", "plugin-manager"))?.value;
    return { config: saved?.config ?? { registry: DEFAULT_PLUGIN_REGISTRY }, installs: saved?.installs ?? {}, enabled: saved?.enabled ?? {} };
  }
  mutate(change) {
    if (this.controller.signal.aborted) return Promise.reject(new PluginError("PLUGIN_INACTIVE"));
    const result2 = this.queue.then(async () => {
      await this.storage.save("privateConfig", "plugin-manager", change(await this.state()), "plugin-manager");
    });
    this.queue = result2.catch(() => {
    });
    return result2;
  }
  async localDirectoryPath() {
    await mkdir2(this.root, { recursive: true });
    return this.root;
  }
  /** 读取插件目录并生成记录；没有入口文件的目录不是插件。 */
  async describe(state, id4, directory = path4.join(this.root, id4)) {
    const manifest2 = await readDiskJson(path4.join(directory, "package.json")) ?? {};
    const meta = await readDiskJson(path4.join(directory, "plugin.json"));
    const present = /* @__PURE__ */ new Set();
    for (const file of ["dist/client.js", "client.js", "icon.svg", "icon.png", "icon.webp", "GUIDE.md", "README.md"]) {
      if (await stat(path4.join(directory, file)).then((item) => item.isFile(), () => false)) present.add(file);
    }
    if (!present.has("dist/client.js") && !present.has("client.js")) return null;
    const pkg = createPluginPackage({ name: manifest2.name ?? id4, version: manifest2.version, description: manifest2.description, author: manifest2.author }, (file) => present.has(file), id4, meta === null ? void 0 : pluginMetaSchema.parse(meta));
    const entry = pkg.infiniteCanvas.client;
    const index = await readDiskJson(path4.join(directory, `${entry}.files.json`)) ?? void 0;
    const files = index?.files ?? [entry];
    const digest = createHash("sha256");
    for (const file of files) {
      const info = await stat(path4.join(directory, file));
      digest.update(`${file}:${info.size}:${info.mtimeMs};`);
    }
    const install = state.installs[id4];
    return {
      package: pkg,
      registry: install?.registry ?? "",
      enabled: state.enabled[id4] === true,
      installedAt: install?.installedAt ?? (await stat(path4.join(directory, entry))).mtime.toISOString(),
      ...install?.uploaded && { uploaded: true },
      clientFiles: readPluginClientFiles(pkg, digest.digest("hex").slice(0, 32), index)
    };
  }
  /** 清理崩溃残留：未完成的暂存目录直接删除，替换中断留下的旧版本备份在目标缺失时还原。 */
  async recover() {
    for (const name of await readdir(this.root).catch(() => [])) {
      const file = path4.join(this.root, name);
      if (name.startsWith(".install-")) await rm2(file, { recursive: true, force: true });
      else if (name.startsWith(".backup-")) await rename2(file, path4.join(this.root, name.slice(".backup-".length))).catch(() => rm2(file, { recursive: true, force: true }));
    }
  }
  async list() {
    await (this.recovered ??= this.recover());
    const state = await this.state();
    const names = await readdir(this.root).catch((error) => {
      if (error.code === "ENOENT") return [];
      throw error;
    });
    const records = await Promise.all(names.filter(isPluginFolder).map((id4) => this.describe(state, id4).catch((error) => {
      logger.error("\u8BFB\u53D6\u63D2\u4EF6\u76EE\u5F55\u5931\u8D25", { id: id4, error });
      return null;
    })));
    return records.filter((record2) => record2 !== null).map((record2) => this.skipThirdPartyPlugins && !this.recoveryAllowed.has(record2.package.infiniteCanvas.id) ? { ...record2, startupSkipped: true } : record2);
  }
  async index() {
    return { version: 1, plugins: [] };
  }
  async config() {
    return { ...(await this.state()).config, skipThirdPartyPlugins: this.skipThirdPartyPlugins };
  }
  configure(config2) {
    const parsed = pluginRegistrySchema.parse(config2);
    return this.mutate((state) => ({ ...state, config: parsed }));
  }
  async inspectPackage(bytes) {
    const pkg = readPluginArchive(await unpackFiles(bytes));
    return { id: pkg.infiniteCanvas.id, name: pkg.name, version: pkg.version };
  }
  /** 同名插件替换旧版本并保留启用状态；失败时清理临时目录，旧版本不受影响。 */
  async installFiles(files, registry, uploaded, signal) {
    const pkg = readPluginArchive(files);
    const id4 = pkg.infiniteCanvas.id;
    const staging = path4.join(this.root, `.install-${randomUUID2()}`);
    try {
      for (const [file, bytes] of files) {
        await mkdir2(path4.dirname(path4.join(staging, file)), { recursive: true, mode: 448 });
        await writeFile2(path4.join(staging, file), bytes, { mode: 384 });
      }
      const state = await this.state();
      const current = await this.describe(state, id4);
      if (current && current.package.name !== pkg.name) throw new PluginError("PLUGIN_CONFLICT");
      if (!await this.describe(state, id4, staging)) throw new PluginError("PLUGIN_INVALID");
      signal.throwIfAborted();
      const target = path4.join(this.root, id4), backup = path4.join(this.root, `.backup-${id4}`);
      await rm2(backup, { recursive: true, force: true });
      const replaced = await rename2(target, backup).then(() => true, (error) => {
        if (error.code === "ENOENT") return false;
        throw error;
      });
      try {
        await rename2(staging, target);
      } catch (error) {
        if (replaced) await rename2(backup, target);
        throw error;
      }
      if (replaced) await rm2(backup, { recursive: true, force: true });
      this.recoveryAllowed.add(id4);
      await this.mutate((latest) => ({ ...latest, installs: { ...latest.installs, [id4]: { registry, uploaded, installedAt: (/* @__PURE__ */ new Date()).toISOString() } }, enabled: { ...latest.enabled, [id4]: latest.enabled[id4] ?? true } }));
      return await this.describe(await this.state(), id4);
    } catch (error) {
      await rm2(staging, { recursive: true, force: true });
      if (signal.aborted) throw signal.reason;
      logger.error("\u63D2\u4EF6\u5B89\u88C5\u5931\u8D25", { error });
      throw error instanceof PluginError ? error : new PluginError("PLUGIN_INSTALL_FAILED", { cause: error });
    }
  }
  async install(request2, signal) {
    const spec = npa.resolve(request2.name, request2.version);
    if (!spec.registry || spec.name !== request2.name || !["version", "range", "tag"].includes(spec.type)) throw new PluginError("PLUGIN_INVALID");
    const cancellation = signal ? AbortSignal.any([this.controller.signal, signal]) : this.controller.signal;
    const state = await this.state();
    const registry = state.installs[pluginIdFromName(request2.name)]?.registry || state.config.registry;
    try {
      const { bytes } = await fetchPluginTarball(fetchResource, registry, request2, cancellation);
      const files = await unpackFiles(bytes);
      if (readPluginArchive(files).name !== request2.name) throw new PluginError("PLUGIN_INVALID");
      return await this.installFiles(files, registry, false, cancellation);
    } catch (error) {
      if (cancellation.aborted) throw cancellation.reason;
      throw error instanceof PluginError ? error : new PluginError("PLUGIN_INSTALL_FAILED", { cause: error });
    }
  }
  async installPackage(bytes, signal) {
    return this.installFiles(await unpackFiles(bytes), "", true, signal ? AbortSignal.any([this.controller.signal, signal]) : this.controller.signal);
  }
  async record(id4) {
    const record2 = isPluginFolder(id4) ? await this.describe(await this.state(), id4) : null;
    if (!record2) throw new PluginError("PLUGIN_NOT_FOUND");
    return record2;
  }
  async enable(id4, enabled) {
    await this.record(id4);
    this.recoveryAllowed.add(id4);
    return this.mutate((state) => ({ ...state, enabled: { ...state.enabled, [id4]: enabled } }));
  }
  async remove(id4) {
    await this.record(id4);
    await rm2(path4.join(this.root, id4), { recursive: true, force: true });
    return this.mutate((state) => {
      const { [id4]: install, ...installs } = state.installs;
      const { [id4]: enabled, ...rest } = state.enabled;
      return { ...state, installs, enabled: rest };
    });
  }
  async entry(record2, file) {
    const root = await realpath(path4.join(this.root, record2.package.infiniteCanvas.id));
    const target = await realpath(path4.join(root, file));
    const relative = path4.relative(root, target);
    if (relative.startsWith("..") || path4.isAbsolute(relative)) throw new PluginError("PLUGIN_INVALID");
    return target;
  }
  async packageRecord(id4, version, generation) {
    const record2 = await this.record(id4);
    if (record2.package.version !== version || generation !== void 0 && record2.clientFiles?.generation !== generation) throw new PluginError("PLUGIN_NOT_FOUND");
    return record2;
  }
  async readClientFile(id4, version, generation, file) {
    const record2 = await this.packageRecord(id4, version, generation);
    if (!record2.clientFiles?.files.includes(file)) throw new PluginError("PLUGIN_NOT_FOUND");
    return this.entry(record2, file);
  }
  async source(id4, version, generation) {
    const record2 = await this.packageRecord(id4, version, generation);
    return readFile2(await this.entry(record2, record2.package.infiniteCanvas.client), "utf8");
  }
  async asset(id4, version, kind, generation) {
    const record2 = await this.packageRecord(id4, version, generation);
    const file = record2.package.infiniteCanvas[kind];
    if (!file) throw new PluginError("PLUGIN_NOT_FOUND");
    const content = await readFile2(await this.entry(record2, file));
    if (kind === "readme") return content.toString("utf8");
    const extension = path4.extname(file).slice(1).toLowerCase();
    return `data:${extension === "svg" ? "image/svg+xml" : `image/${extension}`};base64,${content.toString("base64")}`;
  }
  async close() {
    this.controller.abort(new PluginError("PLUGIN_INACTIVE"));
    await this.queue;
  }
};

// ../../packages/server/src/storage/fs-storage.ts
import { createHash as createHash2, randomUUID as randomUUID3 } from "node:crypto";
import { constants, createWriteStream } from "node:fs";
import { mkdir as mkdir3, open, readFile as readFile3, readdir as readdir2, rename as rename3, rm as rm3, stat as stat2, statfs, writeFile as writeFile3 } from "node:fs/promises";
import path5 from "node:path";
import { tryLock } from "fs-native-extensions";
import { pipeline } from "node:stream/promises";
import { isDeepStrictEqual } from "node:util";
import { Readable } from "node:stream";

// ../../packages/shared/src/canvas/schema/canvas.ts
import { z as z2 } from "zod";
var CanvasNodeType = /* @__PURE__ */ ((CanvasNodeType2) => {
  CanvasNodeType2["Image"] = "image";
  CanvasNodeType2["Text"] = "text";
  CanvasNodeType2["Video"] = "video";
  CanvasNodeType2["Audio"] = "audio";
  CanvasNodeType2["Group"] = "group";
  return CanvasNodeType2;
})(CanvasNodeType || {});
var positionSchema = z2.object({ x: z2.number().finite(), y: z2.number().finite() });
var nodeStatusSchema = z2.enum(["idle", "success", "loading", "error"]);
var generationModeSchema = z2.enum(["text", "image", "video", "audio"]);
var nodeImageSchema = z2.object({
  id: z2.string(),
  status: nodeStatusSchema,
  errorDetails: z2.string().optional(),
  content: z2.string(),
  storageKey: z2.string().optional(),
  naturalWidth: z2.number(),
  naturalHeight: z2.number(),
  bytes: z2.number(),
  mimeType: z2.string()
});
var nodeTextSchema = z2.object({ id: z2.string(), status: nodeStatusSchema, errorDetails: z2.string().optional(), content: z2.string() });
var mediaKindSchema = z2.enum(["image", "video", "audio"]);
var canvasMediaReferenceSchema = z2.union([
  z2.object({ kind: mediaKindSchema, storageKey: z2.string().min(1) }).strict(),
  z2.object({ kind: mediaKindSchema, url: z2.string().min(1) }).strict()
]);
var webVideoTaskSchema = z2.object({
  projectId: z2.string().min(1),
  nodeId: z2.string().min(1),
  sourceId: z2.string().min(1),
  runId: z2.string().min(1),
  id: z2.string().min(1),
  model: z2.string().refine((value) => {
    const separator = value.indexOf("::");
    return separator > 0 && separator + 2 < value.length;
  }),
  scriptId: z2.string().min(1),
  script: z2.string().min(1),
  paused: z2.boolean()
}).strict();
var nodeMetadataSchema = z2.object({
  content: z2.string().optional(),
  composerContent: z2.string().optional(),
  prompt: z2.string().optional(),
  h3InputPrompt: z2.string().optional(),
  h3SubmittedPrompt: z2.string().optional(),
  h3PolishId: z2.string().optional(),
  h3PromptOverride: z2.object({ prompt: z2.string(), basis: z2.string() }).optional(),
  h3Fields: z2.object({ summary: z2.string().optional(), retention_analysis: z2.string().optional(), overall_soundscape: z2.string().optional(), non_diegetic_music: z2.string().optional() }).optional(),
  h3Summary: z2.object({ basis: z2.string(), text: z2.string(), decisionId: z2.string(), model: z2.string() }).optional(),
  status: nodeStatusSchema.optional(),
  errorDetails: z2.string().optional(),
  fontSize: z2.number().optional(),
  generationType: z2.enum(["generation", "edit"]).optional(),
  model: z2.string().optional(),
  reasoningEffort: z2.enum(["auto", "low", "medium", "high", "xhigh"]).optional(),
  size: z2.string().optional(),
  quality: z2.string().optional(),
  background: z2.string().optional(),
  count: z2.number().optional(),
  textCount: z2.number().optional(),
  texts: z2.array(nodeTextSchema).optional(),
  primaryTextId: z2.string().optional(),
  seconds: z2.string().optional(),
  videoSeed: z2.string().optional(),
  vquality: z2.string().optional(),
  generateAudio: z2.string().optional(),
  watermark: z2.string().optional(),
  videoMode: z2.string().optional(),
  audioVoice: z2.string().optional(),
  audioFormat: z2.string().optional(),
  audioSpeed: z2.string().optional(),
  audioInstructions: z2.string().optional(),
  references: z2.array(canvasMediaReferenceSchema).optional(),
  attachments: z2.array(z2.object({ slot: z2.string(), storageKey: z2.string() })).optional(),
  mediaKind: mediaKindSchema.optional(),
  naturalWidth: z2.number().optional(),
  naturalHeight: z2.number().optional(),
  freeResize: z2.boolean().optional(),
  images: z2.array(nodeImageSchema).optional(),
  primaryImageId: z2.string().optional(),
  storageKey: z2.string().optional(),
  mimeType: z2.string().optional(),
  bytes: z2.number().optional(),
  durationMs: z2.number().optional(),
  tasks: z2.array(z2.object({ taskId: z2.string(), projectId: z2.string(), nodeId: z2.string(), slotId: z2.string().optional(), sourceId: z2.string() })).optional(),
  fileImport: z2.object({
    asset: z2.string(),
    filename: z2.string(),
    bytes: z2.number(),
    mimeType: z2.string(),
    declaredOrigin: z2.enum(["unspecified", "own_work", "ai_generated", "other"])
  }).optional(),
  webVideoSubmissionId: z2.string().min(1).optional(),
  webVideoTask: webVideoTaskSchema.optional(),
  groupId: z2.string().optional(),
  interactive: z2.boolean().optional()
}).passthrough();
var canvasNodeSchema = z2.object({
  id: z2.string(),
  type: z2.string(),
  title: z2.string(),
  position: positionSchema,
  width: z2.number().finite().positive(),
  height: z2.number().finite().positive(),
  metadata: nodeMetadataSchema.optional()
});
var referenceRoleSchema = z2.enum(["general", "identity", "wardrobe", "environment", "first_frame", "last_frame"]);
var connectionSchema = z2.object({ id: z2.string(), fromNodeId: z2.string(), toNodeId: z2.string(), role: referenceRoleSchema.optional(), roleReason: z2.string().trim().min(1).max(500).optional() });
var canvasGraphSchema = z2.object({ nodes: z2.array(canvasNodeSchema), connections: z2.array(connectionSchema) });
var pluginProjectValueSchema = z2.custom((value) => pluginJsonSchema.safeParse(value).success);
var pluginProjectResourceSchema = z2.object({ slot: z2.string().min(1), collection: z2.literal("plugin-files"), owner: z2.string().min(1), key: z2.string().min(1), sha256: z2.string().regex(/^[0-9a-f]{64}$/).optional() }).strict();
var pluginProjectDomainRecordSchema = z2.object({
  owner: z2.string().min(1),
  packageName: z2.string().min(1).optional(),
  domain: projectDomainDeclarationSchema.shape.id,
  dataVersion: projectDomainDeclarationSchema.shape.dataVersion,
  value: pluginProjectValueSchema,
  resources: z2.array(pluginProjectResourceSchema).refine((resources) => new Set(resources.map((resource) => resource.slot)).size === resources.length, "DUPLICATE_RESOURCE_SLOT")
}).strict().refine((record2) => record2.resources.every((resource) => resource.owner === record2.owner && (!record2.packageName || resource.sha256 !== void 0)), "RESOURCE_OWNER_OR_DIGEST_MISMATCH");
var pluginDomainsSchema = z2.array(pluginProjectDomainRecordSchema).refine((records) => new Set(records.map(({ owner, domain }) => JSON.stringify([owner, domain]))).size === records.length, "DUPLICATE_PROJECT_DOMAIN");
var pluginStandaloneWorkSchema = z2.object({
  workId: z2.string().min(1),
  owner: z2.string().min(1),
  packageName: z2.string().min(1).optional(),
  title: z2.string().min(1),
  pluginDomains: pluginDomainsSchema
}).strict();
var canvasDocumentSchema = canvasGraphSchema.extend({
  schemaVersion: z2.literal(1),
  id: z2.string(),
  title: z2.string(),
  createdAt: z2.string(),
  updatedAt: z2.string(),
  pluginDomains: pluginDomainsSchema.optional()
}).passthrough();

// ../../packages/shared/src/storage-data.ts
var import_fast_json_stable_stringify = __toESM(require_fast_json_stable_stringify(), 1);
import { z as z4 } from "zod";

// ../../packages/shared/src/chat.ts
import { z as z3 } from "zod";
var id = z3.string().min(1);
var chatImage = z3.object({ storageKey: id, name: z3.string(), width: z3.number(), height: z3.number(), bytes: z3.number(), mimeType: z3.string() });
var chatItem = z3.object({ id, role: z3.enum(["user", "assistant", "tool", "error", "notice"]), text: z3.string(), images: z3.array(chatImage).optional() }).passthrough();
var message = z3.object({ role: z3.enum(["system", "user", "assistant", "tool"]), content: z3.union([z3.string(), z3.array(z3.object({ type: id }).passthrough())]) }).passthrough();
var archiveThreadSchema = z3.object({
  id,
  projectId: id,
  title: z3.string(),
  updatedAt: z3.string().datetime({ offset: true }).refine((value) => Number.isFinite(Date.parse(value))),
  items: z3.array(chatItem),
  messages: z3.array(message),
  contextMessages: z3.array(message).optional(),
  contextTokens: z3.number().optional()
}).strict();
function isChatImageKey(key2) {
  return key2.startsWith("image:") || key2.startsWith("draft-media:");
}
function isChatImageFile(part, known) {
  if (part.type !== "file" || typeof part.data !== "string") return false;
  if (part.data.startsWith("draft-media:") && typeof part.mediaType === "string" && !part.mediaType.startsWith("image/")) return false;
  return known.has(part.data) || isChatImageKey(part.data);
}
function chatImageKeys(thread) {
  const keys = /* @__PURE__ */ new Set();
  for (const item of thread.items) {
    for (const image of item.images ?? []) keys.add(image.storageKey);
  }
  for (const messages2 of [thread.messages, thread.contextMessages ?? []]) {
    for (const message2 of messages2) {
      if (message2.role !== "user" || !Array.isArray(message2.content)) continue;
      for (const part of message2.content) {
        if (isChatImageFile(part, keys)) keys.add(part.data);
      }
    }
  }
  return keys;
}

// ../../packages/shared/src/canvas/ops/archive-resources.ts
var builtinTypes = new Set(Object.values(CanvasNodeType));
function mapDomainFiles(records, map) {
  for (const record2 of records) for (const ref of record2.resources) {
    ref.key = map({ collection: "plugin-files", owner: ref.owner, key: ref.key });
  }
}
function withoutTemporaryUrl(url, hasFile, requireFiles) {
  if (url.startsWith("blob:")) {
    if (requireFiles && !hasFile) throw new Error("ARCHIVE_RESOURCE_MISSING");
    return "";
  }
  return hasFile && url.startsWith("data:") ? "" : url;
}
function visitNodeMedia(node, visit) {
  const meta = node.metadata;
  if (!meta) return;
  const kind = builtinTypes.has(node.type) ? node.type : meta.mediaKind;
  if (meta.storageKey && (kind === "image" || kind === "video" || kind === "audio")) {
    visit({ collection: kind === "image" ? "images" : "media", key: meta.storageKey }, meta);
  }
  for (const file of meta.attachments ?? []) visit({ collection: "media", key: file.storageKey }, file);
  for (const image of meta.images ?? []) if (image.storageKey) visit({ collection: "images", key: image.storageKey }, image);
  for (const ref of meta.references ?? []) if ("storageKey" in ref) visit({ collection: ref.kind === "image" ? "images" : "media", key: ref.storageKey }, ref);
}
function mapCanvasResources(doc, map, requireFiles = true) {
  const result2 = structuredClone(doc);
  for (const node of result2.nodes) {
    const meta = node.metadata;
    if (!meta) continue;
    const kind = builtinTypes.has(node.type) ? node.type : meta.mediaKind;
    if (kind === "image" || kind === "video" || kind === "audio") {
      if (meta.content !== void 0) meta.content = withoutTemporaryUrl(meta.content, !!meta.storageKey, requireFiles);
    }
    for (const image of meta.images ?? []) {
      image.content = withoutTemporaryUrl(image.content, !!image.storageKey, requireFiles);
    }
    if (meta.references) meta.references = meta.references.filter((ref) => {
      if ("storageKey" in ref) return true;
      return !!withoutTemporaryUrl(ref.url, false, requireFiles);
    });
    visitNodeMedia(node, (resource, field) => {
      field.storageKey = map(resource);
    });
  }
  if (result2.pluginDomains) mapDomainFiles(result2.pluginDomains, map);
  return result2;
}
function mapWorkResources(work2, map) {
  const result2 = structuredClone(work2);
  mapDomainFiles(result2.pluginDomains, map);
  return result2;
}

// ../../packages/shared/src/storage-data.ts
var storageWriteSchema = z4.object({ value: z4.unknown(), clientId: z4.string() });
var projectDeletionSchema = z4.union([
  z4.object({ deletedAt: z4.string().refine((value) => Number.isFinite(Date.parse(value))) }).strict(),
  z4.object({ expectedDocument: z4.custom((value) => canvasDocumentSchema.safeParse(value).success).nullable().optional() }).strict()
]);
function serializeStorageData(value) {
  return JSON.parse(JSON.stringify(value, function(key2, item) {
    if (["url", "dataUrl", "content", "coverUrl"].includes(key2) && typeof item === "string" && (item.startsWith("blob:") || this.storageKey && item.startsWith("data:"))) return "";
    return item;
  }));
}
function serializeCanvasDocument(document) {
  return JSON.parse(JSON.stringify(mapCanvasResources(document, (resource) => resource.key, false)));
}
function serializeStandaloneWork(key2, value) {
  const work2 = pluginStandaloneWorkSchema.safeParse(value);
  if (!work2.success || work2.data.workId !== key2) throw new StorageError("STORAGE_INVALID");
  return structuredClone(work2.data);
}
var recordTimeSchema = z4.string().datetime({ offset: true }).refine((value) => Number.isFinite(Date.parse(value)));
var chatThread = z4.custom((value) => archiveThreadSchema.safeParse(value).success);
var chatSyncRecordSchema = z4.object({
  id: z4.string().min(1),
  projectId: z4.string().min(1),
  updatedAt: recordTimeSchema,
  thread: chatThread.nullable()
}).strict().refine(({ id: id4, projectId: projectId2, updatedAt, thread }) => thread === null || id4 === thread.id && projectId2 === thread.projectId && Date.parse(updatedAt) === Date.parse(thread.updatedAt));
function storedChatSyncRecord(record2) {
  const live = record2.value;
  if (live === null && record2.projectId === void 0 && record2.key && recordTimeSchema.safeParse(record2.deletedAt).success) throw new StorageError("STORAGE_CHAT_PROJECT_MISSING");
  const parsed = chatSyncRecordSchema.safeParse({ id: record2.key, projectId: live ? live.projectId : record2.projectId, updatedAt: live ? live.updatedAt : record2.deletedAt, thread: live });
  if (!parsed.success) throw new StorageError("STORAGE_INVALID");
  return parsed.data;
}
function chatSyncBaseline({ id: id4, projectId: projectId2, updatedAt, thread }) {
  const time = Date.parse(updatedAt);
  return (0, import_fast_json_stable_stringify.default)([id4, projectId2, time, thread && { ...thread, updatedAt: time }]);
}
function sameChatSyncRecord(a, b) {
  return a === b || a.id === b.id && a.projectId === b.projectId && Date.parse(a.updatedAt) === Date.parse(b.updatedAt) && chatSyncBaseline(a) === chatSyncBaseline(b);
}
function canCompareChatSync(current, expected, next) {
  if (expected && expected.id !== next.id) throw new StorageError("STORAGE_INVALID");
  if (!current || !expected) return current === expected;
  if (current.projectId !== next.projectId || !sameChatSyncRecord(current, expected)) return false;
  const delta = Date.parse(next.updatedAt) - Date.parse(current.updatedAt);
  return delta > 0 || delta === 0 && (next.thread === null || sameChatSyncRecord(current, next));
}
function ordinaryChatWrite(current, next) {
  if (!current) return next;
  if (!next) return current.thread ? { ...current, updatedAt: nextRecordUpdatedAt(current.updatedAt), thread: null } : current;
  if (current.id !== next.id || current.projectId !== next.projectId) throw new StorageError("STORAGE_INVALID");
  const delta = Date.parse(next.updatedAt) - Date.parse(current.updatedAt);
  if (!next.thread) {
    if (delta < 0 || current.thread && delta === 0) throw new StorageError("STORAGE_INVALID");
    return next;
  }
  if (!current.thread) throw new StorageError("STORAGE_CHAT_DELETED");
  if (delta > 0) return next;
  if (sameChatSyncRecord(current, { ...next, updatedAt: current.updatedAt, thread: { ...next.thread, updatedAt: current.updatedAt } })) return current;
  const updatedAt = nextRecordUpdatedAt(current.updatedAt);
  return { ...next, updatedAt, thread: { ...next.thread, updatedAt } };
}
var workSyncRecordSchema = z4.object({ id: z4.string().min(1), updatedAt: recordTimeSchema, work: pluginStandaloneWorkSchema }).strict().refine(({ id: id4, work: work2 }) => id4 === work2.workId);
var workSyncChangeSchema = z4.object({ expected: workSyncRecordSchema.nullable(), next: workSyncRecordSchema }).strict();
function nextRecordUpdatedAt(previous) {
  if (previous === void 0) return (/* @__PURE__ */ new Date()).toISOString();
  if (!recordTimeSchema.safeParse(previous).success) throw new StorageError("STORAGE_INVALID");
  const next = new Date(Math.max(Date.now(), Date.parse(previous) + 1)).toISOString();
  if (!recordTimeSchema.safeParse(next).success) throw new StorageError("STORAGE_INVALID");
  return next;
}
function storedWorkSyncRecord(id4, work2, updatedAt) {
  const value = serializeStandaloneWork(id4, work2);
  if (updatedAt === void 0) throw new StorageError("STORAGE_WORK_TIME_MISSING");
  if (!recordTimeSchema.safeParse(updatedAt).success) throw new StorageError("STORAGE_INVALID");
  return { id: id4, work: value, updatedAt };
}
function workSyncBaseline(record2) {
  return (0, import_fast_json_stable_stringify.default)([record2.id, Date.parse(record2.updatedAt), record2.work]);
}
function sameWorkSyncRecord(a, b) {
  return a === b || a.id === b.id && Date.parse(a.updatedAt) === Date.parse(b.updatedAt) && workSyncBaseline(a) === workSyncBaseline(b);
}
function sameWorkOwner(a, b) {
  return a.owner === b.owner && a.packageName === b.packageName;
}
function canCompareWorkSync(current, expected, next) {
  if (expected && expected.id !== next.id) throw new StorageError("STORAGE_INVALID");
  if (!current || !expected) return current === expected;
  if (!sameWorkOwner(current.work, next.work) || !sameWorkSyncRecord(current, expected)) return false;
  return Date.parse(next.updatedAt) > Date.parse(current.updatedAt) || sameWorkSyncRecord(current, next);
}
var StorageError = class extends Error {
  constructor(code) {
    super({
      STORAGE_UNAVAILABLE: "\u6682\u65F6\u65E0\u6CD5\u4FDD\u5B58\u6216\u8BFB\u53D6\uFF0C\u8BF7\u786E\u8BA4\u672C\u5730\u7A0B\u5E8F\u4ECD\u5728\u8FD0\u884C\u3001\u76EE\u5F55\u53EF\u5199\uFF0C\u7136\u540E\u91CD\u8BD5\u3002",
      STORAGE_FILE_EXISTS: "\u6B64\u4F4D\u7F6E\u5DF2\u6709\u6587\u4EF6\uFF0C\u8BF7\u6838\u5BF9\u73B0\u6709\u5185\u5BB9\u3002",
      STORAGE_INVALID: "\u5185\u5BB9\u683C\u5F0F\u65E0\u6CD5\u8BFB\u53D6\uFF0C\u8BF7\u68C0\u67E5\u6240\u9009\u76EE\u5F55\u6216\u5BFC\u5165\u6587\u4EF6\u3002",
      STORAGE_WORK_TIME_MISSING: "\u6709\u72EC\u7ACB\u4F5C\u54C1\u7F3A\u5C11\u4FDD\u5B58\u65F6\u95F4\uFF0C\u8BF7\u6253\u5F00\u8BE5\u4F5C\u54C1\uFF0C\u7F16\u8F91\u5E76\u4FDD\u5B58\u540E\u518D\u540C\u6B65\u3002",
      STORAGE_CHAT_PROJECT_MISSING: "\u6709\u65E7\u4F1A\u8BDD\u5220\u9664\u8BB0\u5F55\u65E0\u6CD5\u786E\u8BA4\u6240\u5C5E\u753B\u5E03\u3002\u8BF7\u4FDD\u7559\u539F\u5DE5\u4F5C\u533A\uFF0C\u5C06\u9700\u8981\u7684\u753B\u5E03\u5BFC\u51FA\u5E76\u5BFC\u5165\u65B0\u5DE5\u4F5C\u533A\u540E\u518D\u540C\u6B65\u3002",
      STORAGE_CHAT_DELETED: "\u8FD9\u6BB5\u5BF9\u8BDD\u5DF2\u5220\u9664\uFF0C\u8BF7\u65B0\u5EFA\u5BF9\u8BDD\u540E\u7EE7\u7EED\u3002",
      WORKSPACE_LOCKED: "\u8FD9\u4E2A\u76EE\u5F55\u5DF2\u88AB\u5360\u7528\uFF0C\u8BF7\u5148\u9000\u51FA\u4F7F\u7528\u5B83\u7684\u672C\u5730\u7A0B\u5E8F\u3002"
    }[code]);
    this.code = code;
  }
  code;
};

// ../../packages/shared/src/storage-inspection.ts
var storageCategoryInfo = {
  state: { label: "\u5E94\u7528\u6570\u636E", kind: "records" },
  projects: { label: "\u753B\u5E03\u9879\u76EE", kind: "records" },
  works: { label: "\u72EC\u7ACB\u4F5C\u54C1", kind: "records" },
  preferences: { label: "\u663E\u793A\u504F\u597D", kind: "records" },
  images: { label: "\u56FE\u7247\u6587\u4EF6", kind: "images" },
  previews: { label: "\u56FE\u7247\u7F29\u7565\u56FE", kind: "images" },
  media: { label: "\u97F3\u89C6\u9891\u6587\u4EF6", kind: "media" },
  imageRecords: { label: "\u751F\u56FE\u8BB0\u5F55", kind: "records" },
  videoRecords: { label: "\u89C6\u9891\u8BB0\u5F55", kind: "records" },
  audioRecords: { label: "\u97F3\u9891\u8BB0\u5F55", kind: "records" },
  agentRecords: { label: "Agent \u8BB0\u5F55", kind: "records" },
  chats: { label: "\u52A9\u624B\u6D88\u606F", kind: "records" },
  promptCache: { label: "\u63D0\u793A\u8BCD\u7F13\u5B58", kind: "records" },
  library: { label: "\u7D20\u6750\u5E93", kind: "records" },
  scripts: { label: "\u8C03\u7528\u811A\u672C", kind: "records" },
  pluginPackages: { label: "\u5DF2\u5B89\u88C5\u63D2\u4EF6", kind: "summary" },
  pluginData: { label: "\u63D2\u4EF6\u6570\u636E", kind: "summary" },
  private: { label: "\u79C1\u6709\u914D\u7F6E\u4E0E\u4EFB\u52A1", kind: "summary" },
  other: { label: "\u5176\u4ED6\u6587\u4EF6", kind: "summary" }
};

// ../../packages/shared/src/sync-data.ts
import { z as z5 } from "zod";
var pluginSyncStoragePrefix = "builtin:sync-data:";
var id2 = z5.string().min(1);
var timestamp = z5.string().datetime({ offset: true });
function isSyncJson(value, parents) {
  if (value === null || typeof value === "string" || typeof value === "boolean") return true;
  if (typeof value === "number") return Number.isFinite(value);
  if (typeof value !== "object" || parents.has(value)) return false;
  const array = Array.isArray(value);
  if (!array && Object.getPrototypeOf(value) !== Object.prototype && Object.getPrototypeOf(value) !== null) return false;
  const keys = Object.keys(value);
  if (Reflect.ownKeys(value).length !== keys.length + (array ? 1 : 0)) return false;
  if (array && (keys.length !== value.length || keys.some((key2, index) => key2 !== String(index)))) return false;
  parents.add(value);
  const valid = keys.every((key2) => {
    const property = Object.getOwnPropertyDescriptor(value, key2);
    return "value" in property && isSyncJson(property.value, parents);
  });
  parents.delete(value);
  return valid;
}
function pluginSyncStorageKey(domainId) {
  return pluginSyncStoragePrefix + domainId;
}
var pluginSyncRecordSchema = z5.object({
  id: id2,
  updatedAt: timestamp,
  value: z5.custom((value) => isSyncJson(value, /* @__PURE__ */ new Set())),
  files: z5.array(z5.object({ slot: id2, key: id2 }).strict()).refine((files) => new Set(files.map((file) => file.slot)).size === files.length)
}).strict();
var pluginSyncSnapshotSchema = z5.object({
  dataVersion: z5.number().int().positive(),
  records: z5.array(pluginSyncRecordSchema),
  deleted: z5.array(z5.object({ id: id2, deletedAt: timestamp }).strict())
}).strict().refine(({ records, deleted }) => (/* @__PURE__ */ new Set([...records.map((item) => item.id), ...deleted.map((item) => item.id)])).size === records.length + deleted.length);

// ../../packages/shared/src/sync-records.ts
import { z as z7 } from "zod";

// ../../packages/shared/src/model-http.ts
import { z as z6 } from "zod";
var modelErrorMessages = {
  MODEL_LIST_AUTH: "\u65E0\u6CD5\u83B7\u53D6\u6A21\u578B\u5217\u8868\uFF0C\u8BF7\u68C0\u67E5\u5206\u7EC4\u5BC6\u94A5\u548C\u8BBF\u95EE\u6743\u9650\u3002",
  MODEL_LIST_LIMITED: "\u83B7\u53D6\u6A21\u578B\u5217\u8868\u7684\u8BF7\u6C42\u8FC7\u4E8E\u9891\u7E41\u6216\u989D\u5EA6\u4E0D\u8DB3\uFF0C\u8BF7\u7A0D\u540E\u91CD\u8BD5\u3002",
  MODEL_LIST_CONNECTION: "\u65E0\u6CD5\u8FDE\u63A5\u6A21\u578B\u670D\u52A1\uFF0C\u8BF7\u68C0\u67E5\u6E20\u9053\u5730\u5740\u548C\u7F51\u7EDC\u540E\u91CD\u8BD5\u3002",
  MODEL_PROXY: "\u672C\u6B21\u8BF7\u6C42\u4F7F\u7528\u4E86\u672C\u5730\u4EE3\u7406\uFF0C\u4F46\u65E0\u6CD5\u8FDE\u63A5\u3002\u8BF7\u542F\u52A8\u672C\u5730\u4EE3\u7406\uFF0C\u6216\u5728\u8BBE\u7F6E\u7684\u300C\u672C\u5730\u4EE3\u7406\u300D\u4E2D\u5173\u95ED\u4EE3\u7406\u6A21\u5F0F\u540E\u91CD\u8BD5\u3002",
  MODEL_LIST_FAILED: "\u6682\u65F6\u65E0\u6CD5\u83B7\u53D6\u6A21\u578B\u5217\u8868\uFF0C\u8BF7\u68C0\u67E5\u6E20\u9053\u5730\u5740\u548C\u5217\u8868\u683C\u5F0F\u540E\u91CD\u8BD5\u3002",
  MODEL_CONFIG_MISSING: "\u6240\u9009\u6A21\u578B\u7684\u914D\u7F6E\u5DF2\u4E0D\u53EF\u7528\uFF0C\u8BF7\u68C0\u67E5\u6E20\u9053\u3001\u5BC6\u94A5\u548C\u8C03\u7528\u65B9\u5F0F\u540E\u91CD\u8BD5\u3002",
  MODEL_REFERENCE_MISSING: "\u65E0\u6CD5\u8BFB\u53D6\u53C2\u8003\u7D20\u6750\uFF0C\u8BF7\u91CD\u65B0\u9009\u62E9\u7D20\u6750\u540E\u91CD\u8BD5\u3002",
  MODEL_FAILED: "\u672C\u6B21\u751F\u6210\u672A\u5B8C\u6210\uFF0C\u8BF7\u68C0\u67E5\u6A21\u578B\u914D\u7F6E\u6216\u7A0D\u540E\u91CD\u8BD5\u3002",
  MODEL_AUTH: "\u9274\u6743\u5931\u8D25\uFF0C\u8BF7\u68C0\u67E5 API Key\u3001\u5957\u9910\u6743\u9650\u6216\u6A21\u578B\u6743\u9650",
  MODEL_INVALID_KEY: "\u65E0\u6548\u7684\u4EE4\u724C\uFF0C\u8BF7\u68C0\u67E5 API Key \u662F\u5426\u6B63\u786E",
  MODEL_LIMITED: "\u8BF7\u6C42\u88AB\u9650\u6D41\u6216\u989D\u5EA6\u4E0D\u8DB3\uFF0C\u8BF7\u7A0D\u540E\u91CD\u8BD5",
  MODEL_NOT_FOUND: "\u63A5\u53E3\u5730\u5740\u4E0D\u5B58\u5728\uFF08404\uFF09\uFF0C\u8BF7\u68C0\u67E5 Base URL \u548C\u6A21\u578B\u9009\u62E9",
  MODEL_BAD_GATEWAY: "\u7F51\u5173\u9519\u8BEF\uFF08502\uFF09\uFF0C\u63A5\u53E3\u670D\u52A1\u6682\u65F6\u4E0D\u53EF\u7528\uFF0C\u8BF7\u7A0D\u540E\u91CD\u8BD5",
  MODEL_BUSY: "\u670D\u52A1\u7E41\u5FD9\uFF08503\uFF09\uFF0C\u8BF7\u7A0D\u540E\u91CD\u8BD5",
  MODEL_TIMEOUT: "\u8BF7\u6C42\u8D85\u65F6\uFF0C\u63A5\u53E3\u957F\u65F6\u95F4\u6CA1\u6709\u8FD4\u56DE\uFF0C\u8BF7\u7A0D\u540E\u91CD\u8BD5\u6216\u66F4\u6362\u6E20\u9053",
  MODEL_NETWORK: "Network Error",
  MODEL_TASK_INTERRUPTED: "\u672C\u5730\u7A0B\u5E8F\u5DF2\u505C\u6B62\uFF0C\u751F\u6210\u7ED3\u679C\u672A\u786E\u8BA4\u3002\u8BF7\u5148\u68C0\u67E5\u5DF2\u6709\u7ED3\u679C\uFF0C\u518D\u51B3\u5B9A\u662F\u5426\u91CD\u65B0\u751F\u6210\u3002",
  MODEL_TASK_CANCELLED: "\u5DF2\u505C\u6B62\u7B49\u5F85\u672C\u6B21\u751F\u6210\u3002",
  MODEL_TASK_PAUSED: "\u6682\u65F6\u65E0\u6CD5\u53D6\u5F97\u89C6\u9891\u7ED3\u679C\uFF0C\u53EF\u4EE5\u7A0D\u540E\u7EE7\u7EED\u67E5\u8BE2\u3002",
  MODEL_TASK_CONFLICT: "\u8FD9\u6B21\u751F\u6210\u4E0E\u5F53\u524D\u5185\u5BB9\u4E0D\u5339\u914D\uFF0C\u8BF7\u56DE\u5230\u539F\u753B\u5E03\u6216\u751F\u6210\u8BB0\u5F55\u67E5\u770B\u3002",
  MODEL_VIDEO_CONNECTION_CHANGED: "\u89C6\u9891\u4EFB\u52A1\u7684\u8FDE\u63A5\u5DF2\u66F4\u6539\u3002\u8BF7\u6062\u590D\u539F\u6E20\u9053\u5730\u5740\u548C\u51ED\u636E\u540E\uFF0C\u518D\u67E5\u8BE2\u539F\u4EFB\u52A1\u3002",
  MODEL_VIDEO_CONNECTION_UNVERIFIED: "\u65E0\u6CD5\u6838\u5B9E\u89C6\u9891\u4EFB\u52A1\u539F\u6765\u4F7F\u7528\u7684\u8FDE\u63A5\u3002\u8BF7\u5728\u8282\u70B9\u4FE1\u606F\u4E2D\u67E5\u770B\u4EFB\u52A1 ID\uFF0C\u5E76\u5230\u539F\u6E20\u9053\u67E5\u770B\u7ED3\u679C\u3002",
  MODEL_LOCAL_VIDEO_CONNECTION_UNVERIFIED: "\u65E0\u6CD5\u6838\u5B9E\u89C6\u9891\u4EFB\u52A1\u539F\u6765\u4F7F\u7528\u7684\u8FDE\u63A5\u3002\u8BF7\u5230\u63D0\u4EA4\u65F6\u6240\u7528\u6E20\u9053\uFF0C\u6839\u636E\u63D0\u4EA4\u65F6\u95F4\u548C\u5185\u5BB9\u67E5\u770B\u751F\u6210\u8BB0\u5F55\u3002",
  MODEL_VIDEO_RECEIPT_UNSAVED: "\u89C6\u9891\u4EFB\u52A1\u5DF2\u63D0\u4EA4\uFF0C\u6682\u65F6\u65E0\u6CD5\u786E\u8BA4\u4FDD\u5B58\u3002\u8BF7\u70B9\u51FB\u300C\u83B7\u53D6\u4EFB\u52A1\u72B6\u6001\u300D\u91CD\u8BD5\u3002",
  MODEL_TASK_FAILED: "\u89C6\u9891\u751F\u6210\u672A\u5B8C\u6210\uFF0C\u8BF7\u8C03\u6574\u5185\u5BB9\u6216\u53C2\u8003\u7D20\u6750\u540E\u91CD\u8BD5\u3002",
  MODEL_TASK_MISSING: "\u627E\u4E0D\u5230\u8FD9\u4E2A\u751F\u6210\u4EFB\u52A1\uFF0C\u8BF7\u786E\u8BA4\u5F53\u524D\u6253\u5F00\u7684\u662F\u63D0\u4EA4\u4EFB\u52A1\u65F6\u7684\u5DE5\u4F5C\u533A\u3002",
  MODEL_UNAVAILABLE: "\u65E0\u6CD5\u8FDE\u63A5\u672C\u5730\u7A0B\u5E8F\uFF0C\u8BF7\u91CD\u65B0\u6253\u5F00\u542F\u52A8\u65F6\u663E\u793A\u7684\u5730\u5740\u540E\u91CD\u8BD5\u3002",
  MODEL_RESULT_MISSING: "\u672A\u80FD\u8BFB\u53D6\u751F\u6210\u7ED3\u679C\uFF0C\u8BF7\u7A0D\u540E\u67E5\u8BE2\u4EFB\u52A1\u6216\u68C0\u67E5\u6A21\u578B\u914D\u7F6E\u3002",
  SCRIPT_STORAGE_REQUIRED: "\u6B64\u53C2\u8003\u7D20\u6750\u9700\u8981\u516C\u5F00\u94FE\u63A5\uFF0C\u8BF7\u5148\u5728\u8BBE\u7F6E\u7684\u300C\u5BF9\u8C61\u5B58\u50A8\u300D\u4E2D\u586B\u5199\u4E0A\u4F20\u4FE1\u606F\uFF0C\u6216\u6539\u7528\u516C\u5F00\u94FE\u63A5\u3002",
  SCRIPT_STORAGE_PUBLIC_URL_REQUIRED: "\u8BF7\u5728\u300C\u5BF9\u8C61\u5B58\u50A8\u300D\u4E2D\u586B\u5199\u53EF\u516C\u5F00\u8BBF\u95EE\u7684\u5730\u5740\uFF0C\u672C\u673A\u6216\u5185\u7F51\u5730\u5740\u65E0\u6CD5\u7528\u4E8E\u751F\u6210\u3002",
  SCRIPT_STORAGE_UPLOAD_FAILED: "\u53C2\u8003\u7D20\u6750\u4E0A\u4F20\u5931\u8D25\uFF0C\u8BF7\u68C0\u67E5\u5BF9\u8C61\u5B58\u50A8\u5730\u5740\u3001\u5BC6\u94A5\u3001\u5199\u5165\u6743\u9650\u548C\u8DE8\u57DF\u8BBE\u7F6E\u540E\u91CD\u8BD5\u3002",
  SCRIPT_VIDEO_REFERENCES_UNSUPPORTED: "\u6B64\u8C03\u7528\u65B9\u5F0F\u4E0D\u652F\u6301\u5F53\u524D\u53C2\u8003\u7D20\u6750\u7EC4\u5408\uFF0C\u8BF7\u6309\u811A\u672C\u8BF4\u660E\u8C03\u6574\u7D20\u6750\u6216\u66F4\u6362\u8C03\u7528\u65B9\u5F0F\u3002",
  SCRIPT_IMAGE_REQUIRED: "\u8BF7\u8FDE\u63A5\u4E00\u5F20\u53C2\u8003\u56FE\u7247\u540E\u91CD\u8BD5\u3002",
  SCRIPT_IMAGE_AUDIO_REQUIRED: "\u6B64\u8C03\u7528\u65B9\u5F0F\u9700\u8981\u4E00\u5F20\u56FE\u7247\u548C\u4E00\u6BB5\u97F3\u9891\uFF0C\u8BF7\u8C03\u6574\u53C2\u8003\u7D20\u6750\u540E\u91CD\u8BD5\u3002",
  SCRIPT_AUDIO_RESULT_MISSING: "\u8FD4\u56DE\u5185\u5BB9\u4E2D\u6CA1\u6709\u53EF\u64AD\u653E\u7684\u97F3\u9891\uFF0C\u8BF7\u786E\u8BA4\u6240\u9009\u6A21\u578B\u652F\u6301\u97F3\u9891\u751F\u6210\u3002",
  SCRIPT_REFERENCE_URL_REQUIRED: "\u6B64\u8C03\u7528\u65B9\u5F0F\u7684\u89C6\u9891\u53C2\u8003\u7D20\u6750\u9700\u8981\u516C\u5F00\u94FE\u63A5\uFF0C\u8BF7\u66FF\u6362\u672C\u5730\u6587\u4EF6\u540E\u91CD\u8BD5\u3002",
  SCRIPT_REFERENCE_READ_FAILED: "\u65E0\u6CD5\u8BFB\u53D6\u53C2\u8003\u7D20\u6750\uFF0C\u8BF7\u91CD\u65B0\u4E0A\u4F20\u7D20\u6750\uFF0C\u6216\u5728\u8BBE\u7F6E\u4E2D\u542F\u7528\u672C\u5730\u4EE3\u7406\u540E\u91CD\u8BD5\u3002",
  SCRIPT_IMAGE_SIZE_REQUIRED: "\u6B64\u8C03\u7528\u65B9\u5F0F\u9700\u8981\u6307\u5B9A\u56FE\u7247\u5C3A\u5BF8\uFF0C\u8BF7\u9009\u62E9\u5206\u8FA8\u7387\u548C\u6BD4\u4F8B\u540E\u91CD\u8BD5\u3002",
  SCRIPT_ENTRY_REQUIRED: "\u811A\u672C\u9700\u8981\u5B9A\u4E49 main(params)\uFF0C\u8BF7\u4F7F\u7528\u521D\u59CB\u6A21\u677F\u8865\u9F50\u3002",
  SCRIPT_NOT_IMPLEMENTED: "\u811A\u672C\u5C1A\u672A\u586B\u5199\u8C03\u7528\u5185\u5BB9\uFF0C\u8BF7\u5148\u7F16\u8F91\u5B8C\u6210\u540E\u91CD\u8BD5\u3002",
  SCRIPT_TEXT_INCOMPLETE: "\u6587\u672C\u5C1A\u672A\u751F\u6210\u5B8C\u6574\uFF0C\u8BF7\u7F29\u77ED\u5185\u5BB9\u8981\u6C42\u540E\u91CD\u8BD5\u3002"
};
var ModelExecutionError = class extends Error {
  constructor(code, detail) {
    super(detail ?? modelErrorMessages[code]);
    this.code = code;
    this.detail = detail;
  }
  code;
  detail;
};
var modelResourceSchema = z6.object({ collection: z6.enum(["images", "media"]), key: z6.string() });
var modelCallSchema = z6.object({
  groupId: z6.string(),
  model: z6.string(),
  scriptId: z6.string(),
  script: z6.string(),
  systemPrompt: z6.string(),
  reasoningEffort: z6.enum(["auto", "low", "medium", "high", "xhigh"])
}).strict();
var sourceSchema = z6.union([modelResourceSchema, z6.object({ url: z6.string().url() })]);
var localModelRequestSchema = z6.object({
  action: z6.enum(["image", "audio", "text", "video", "video-query"]),
  call: modelCallSchema,
  prompt: z6.string().optional(),
  images: z6.array(sourceSchema).optional(),
  videos: z6.array(sourceSchema).optional(),
  audios: z6.array(sourceSchema).optional(),
  messages: z6.array(z6.object({ role: z6.enum(["system", "user", "assistant"]), content: z6.union([z6.string(), z6.array(z6.union([z6.object({ type: z6.literal("text"), text: z6.string() }), z6.object({ type: z6.literal("image_url"), image_url: sourceSchema })]))]) })).optional(),
  options: z6.record(z6.unknown()).optional()
}).strict();
var pluginTaskTargetSchema = z6.object({ page: z6.literal("plugin"), pluginId: z6.string().min(1), packageName: z6.string().min(1), projectId: z6.string().min(1).optional(), workId: z6.string().min(1).optional() }).strict();
var remoteVideoIdentitySchema = z6.object({ id: z6.string().min(1), model: z6.string().min(1), scriptId: z6.string().min(1), script: z6.string().min(1) }).strict();
var videoChannelFingerprintSchema = z6.string().regex(/^[a-f0-9]{64}$/);
var pluginVideoResult = z6.object({
  storageKey: z6.string().min(1).optional(),
  url: z6.string().url().regex(/^https?:\/\//i).optional(),
  mimeType: z6.string().min(1),
  width: z6.number().optional(),
  height: z6.number().optional(),
  durationMs: z6.number().optional()
}).strict().refine((value) => value.storageKey !== void 0 !== (value.url !== void 0));
var pluginVideoReceiptSchema = z6.object({
  id: z6.string().regex(/^[a-f0-9]{64}$/),
  target: pluginTaskTargetSchema,
  state: z6.discriminatedUnion("status", [
    z6.object({ status: z6.literal("pending"), task: remoteVideoIdentitySchema, channelFingerprint: videoChannelFingerprintSchema }).strict(),
    z6.object({ status: z6.literal("failed") }).strict(),
    z6.object({ status: z6.literal("completed"), result: pluginVideoResult }).strict()
  ])
}).strict();
var modelTaskTargetSchema = z6.discriminatedUnion("page", [
  z6.object({ page: z6.literal("canvas"), projectId: z6.string(), nodeId: z6.string(), slotId: z6.string().optional() }).strict(),
  z6.object({ page: z6.enum(["image", "video"]), recordId: z6.string() }).strict(),
  pluginTaskTargetSchema
]);
var taskSubmissionSchema = z6.object({ taskId: z6.string().min(1), target: modelTaskTargetSchema.optional(), request: localModelRequestSchema }).strict();

// ../../packages/shared/src/sync-records.ts
var text = z7.string();
var number = z7.number();
var key = text.min(1).optional();
var media = z7.object({ storageKey: key, width: number, height: number, bytes: number, mimeType: text });
var defaultAssetFolderId = "default";
var asset = z7.object({
  id: text.min(1),
  title: text,
  coverUrl: text,
  createdAt: text,
  updatedAt: text,
  folderId: text.min(1).optional(),
  source: text.optional(),
  note: text.optional(),
  metadata: z7.custom((v) => typeof v === "object" && v !== null && !Array.isArray(v)).optional()
});
var assetFolderSchema = z7.object({
  id: text.min(1),
  name: text.min(1),
  parentId: text.min(1).nullable(),
  createdAt: text,
  updatedAt: text
}).strict();
var assetSchema = z7.discriminatedUnion("kind", [
  asset.extend({ kind: z7.literal("text"), data: z7.object({ content: text }) }),
  asset.extend({ kind: z7.literal("image"), data: media.extend({ dataUrl: text.optional() }) }),
  asset.extend({ kind: z7.literal("video"), data: media.extend({ url: text.optional() }) }),
  asset.extend({ kind: z7.literal("audio"), data: media.extend({ url: text.optional() }) })
]);
var assetLibraryFoldersSchema = z7.array(assetFolderSchema).optional();
var assetLibraryEditsSchema = z7.object({
  put: z7.array(assetSchema),
  remove: z7.array(z7.string().min(1)),
  folders: z7.object({ put: z7.array(assetFolderSchema), remove: z7.array(z7.string().min(1)) }).strict().optional()
}).strict();
var assetLibrarySchema = z7.object({ state: z7.object({ assets: z7.array(assetSchema), folders: assetLibraryFoldersSchema }), version: z7.number().optional() });
function currentAssetLibrary(library) {
  if (library === null) return { state: { assets: [], folders: void 0 }, version: 0 };
  const parsed = assetLibrarySchema.safeParse(library);
  if (!parsed.success || parsed.data.version !== void 0 && parsed.data.version !== 0 || new Set(parsed.data.state.assets.map((item) => item.id)).size !== parsed.data.state.assets.length) throw new StorageError("STORAGE_INVALID");
  if (parsed.data.state.folders) assertAssetFolders(parsed.data.state.folders);
  return library;
}
function assertAssetFolders(folders) {
  const byId = new Map(folders.map((folder) => [folder.id, folder]));
  if (byId.size !== folders.length || byId.has(defaultAssetFolderId)) throw new StorageError("STORAGE_INVALID");
  for (const folder of folders) {
    if (folder.parentId !== null && folder.parentId !== defaultAssetFolderId && !byId.has(folder.parentId)) throw new StorageError("STORAGE_INVALID");
    const seen = /* @__PURE__ */ new Set([folder.id]);
    let parentId = folder.parentId;
    while (parentId && parentId !== defaultAssetFolderId) {
      if (seen.has(parentId)) throw new StorageError("STORAGE_INVALID");
      seen.add(parentId);
      parentId = byId.get(parentId)?.parentId ?? null;
    }
  }
}
function applyFolderEdits(folders, edits, assets) {
  const changed = new Map(edits.put.map((item) => [item.id, item]));
  const removed = new Set(edits.remove);
  if (changed.size !== edits.put.length || edits.remove.some((id4) => changed.has(id4)) || removed.has(defaultAssetFolderId) || changed.has(defaultAssetFolderId)) throw new StorageError("STORAGE_INVALID");
  const next = folders.filter((item) => !removed.has(item.id)).map((item) => {
    const replacement = changed.get(item.id);
    changed.delete(item.id);
    return replacement ?? item;
  });
  const result2 = [...changed.values(), ...next];
  assertAssetFolders(result2);
  for (const id4 of removed) if (assets.some((item) => item.folderId === id4)) throw new StorageError("STORAGE_INVALID");
  return result2;
}
function applyAssetEdits(library, edits) {
  const current = currentAssetLibrary(library);
  const changed = new Map(edits.put.map((item) => [item.id, item]));
  const removed = new Set(edits.remove);
  if (changed.size !== edits.put.length || edits.remove.some((id4) => changed.has(id4))) throw new StorageError("STORAGE_INVALID");
  const assets = current.state.assets.filter((item) => !removed.has(item.id)).map((item) => {
    const next = changed.get(item.id);
    changed.delete(item.id);
    return next ?? item;
  });
  const nextAssets = [...changed.values(), ...assets];
  const folders = edits.folders ? applyFolderEdits(current.state.folders ?? [], edits.folders, nextAssets) : current.state.folders;
  return { ...current, state: { ...current.state, assets: nextAssets, ...folders !== void 0 && { folders } } };
}
function assetResources(asset2) {
  if (asset2.kind === "text") return [];
  if (asset2.data.storageKey) return [{ collection: asset2.kind === "image" ? "images" : "media", key: asset2.data.storageKey }];
  const url = asset2.kind === "image" ? asset2.data.dataUrl : asset2.data.url;
  if (!url || url.startsWith("blob:")) throw new StorageError("STORAGE_INVALID");
  return [];
}
function portableMedia(source) {
  const { url, dataUrl, ...item } = source;
  if (item.storageKey) return item;
  const remoteUrl = url && !url.startsWith("blob:") ? url : void 0;
  const inlineUrl = dataUrl && !dataUrl.startsWith("blob:") ? dataUrl : void 0;
  if (!remoteUrl && !inlineUrl) throw new StorageError("STORAGE_INVALID");
  return { ...item, ...remoteUrl && { url: remoteUrl }, ...inlineUrl && { dataUrl: inlineUrl } };
}
var reference = z7.object({ id: text, name: text, type: text, storageKey: key, url: text.optional(), dataUrl: text.optional() }).transform(portableMedia);
var result = media.extend({ id: text, durationMs: number });
var outputImage = result.extend({ dataUrl: text.optional() }).strict().refine((image) => image.storageKey ? image.dataUrl === void 0 : Boolean(image.dataUrl && /^https?:\/\//i.test(image.dataUrl)));
var outputVideo = result.extend({ url: text.optional() }).strict().refine((video) => video.storageKey ? video.url === void 0 : Boolean(video.url && /^https?:\/\//i.test(video.url)));
var workbenchVideoTask = remoteVideoIdentitySchema.extend({ channelFingerprint: videoChannelFingerprintSchema });
var outputAudio = result.extend({ url: text.optional() }).strict().refine((audio) => audio.storageKey ? audio.url === void 0 : Boolean(audio.url && /^https?:\/\//i.test(audio.url)));
var record = z7.object({
  id: text.min(1),
  createdAt: number,
  title: text,
  time: text,
  prompt: text,
  model: text,
  references: z7.array(reference),
  durationMs: number,
  size: text,
  status: z7.enum(["pending", "success", "failed", "interrupted"])
});
var config = z7.object({ model: text, size: text });
var generationRecordSchemas = {
  image: record.extend({
    config: config.extend({ imageModel: text, quality: text, count: text }),
    successCount: number,
    failCount: number,
    imageCount: number,
    quality: text,
    images: z7.array(result.extend({ dataUrl: text.optional() }).transform(portableMedia))
  }),
  video: record.extend({
    config: config.extend({ videoModel: text, vquality: text, videoSeconds: text, videoSeed: text.optional(), videoGenerateAudio: text, videoWatermark: text, videoMode: text }),
    resolution: text,
    seconds: text,
    video: result.extend({ url: text.optional() }).transform(portableMedia).optional()
  }),
  audio: record.extend({
    config: z7.object({ model: text, audioModel: text, audioVoice: text, audioFormat: text, audioSpeed: text }),
    audio: result.extend({ url: text.optional() }).transform(portableMedia).optional()
  })
};
function portableGenerationRecord(kind, value) {
  const parsed = generationRecordSchemas[kind].safeParse(value);
  if (!parsed.success) throw new StorageError("STORAGE_INVALID");
  const log = parsed.data;
  if (log.status === "pending") log.status = "interrupted";
  return log;
}
function generationResources(kind, log) {
  const files = [];
  for (const ref of log.references) if (ref.storageKey) files.push({ collection: "images", key: ref.storageKey });
  if (kind === "image" && "images" in log) {
    for (const image of log.images) if (image.storageKey) files.push({ collection: "images", key: image.storageKey });
  } else if ("video" in log && log.video?.storageKey) files.push({ collection: "media", key: log.video.storageKey });
  else if ("audio" in log && log.audio?.storageKey) files.push({ collection: "media", key: log.audio.storageKey });
  return files;
}

// ../../node_modules/.pnpm/fflate@0.8.3/node_modules/fflate/esm/index.mjs
import { createRequire } from "module";
var require2 = createRequire("/");
var _a;
var Worker;
var isMarkedAsUntransferable;
try {
  _a = require2("worker_threads"), Worker = _a.Worker, isMarkedAsUntransferable = _a.isMarkedAsUntransferable;
} catch (e) {
}
var u8 = Uint8Array;
var u16 = Uint16Array;
var i32 = Int32Array;
var fleb = new u8([
  0,
  0,
  0,
  0,
  0,
  0,
  0,
  0,
  1,
  1,
  1,
  1,
  2,
  2,
  2,
  2,
  3,
  3,
  3,
  3,
  4,
  4,
  4,
  4,
  5,
  5,
  5,
  5,
  0,
  /* unused */
  0,
  0,
  /* impossible */
  0
]);
var fdeb = new u8([
  0,
  0,
  0,
  0,
  1,
  1,
  2,
  2,
  3,
  3,
  4,
  4,
  5,
  5,
  6,
  6,
  7,
  7,
  8,
  8,
  9,
  9,
  10,
  10,
  11,
  11,
  12,
  12,
  13,
  13,
  /* unused */
  0,
  0
]);
var clim = new u8([16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]);
var freb = function(eb, start) {
  var b = new u16(31);
  for (var i2 = 0; i2 < 31; ++i2) {
    b[i2] = start += 1 << eb[i2 - 1];
  }
  var r = new i32(b[30]);
  for (var i2 = 1; i2 < 30; ++i2) {
    for (var j2 = b[i2]; j2 < b[i2 + 1]; ++j2) {
      r[j2] = j2 - b[i2] << 5 | i2;
    }
  }
  return { b, r };
};
var _a = freb(fleb, 2);
var fl = _a.b;
var revfl = _a.r;
fl[28] = 258, revfl[258] = 28;
var _b = freb(fdeb, 0);
var fd = _b.b;
var revfd = _b.r;
var rev = new u16(32768);
for (i = 0; i < 32768; ++i) {
  x = (i & 43690) >> 1 | (i & 21845) << 1;
  x = (x & 52428) >> 2 | (x & 13107) << 2;
  x = (x & 61680) >> 4 | (x & 3855) << 4;
  rev[i] = ((x & 65280) >> 8 | (x & 255) << 8) >> 1;
}
var x;
var i;
var hMap = (function(cd, mb, r) {
  var s = cd.length;
  var i2 = 0;
  var l3 = new u16(mb);
  for (; i2 < s; ++i2) {
    if (cd[i2])
      ++l3[cd[i2] - 1];
  }
  var le = new u16(mb);
  for (i2 = 1; i2 < mb; ++i2) {
    le[i2] = le[i2 - 1] + l3[i2 - 1] << 1;
  }
  var co;
  if (r) {
    co = new u16(1 << mb);
    var rvb = 15 - mb;
    for (i2 = 0; i2 < s; ++i2) {
      if (cd[i2]) {
        var sv = i2 << 4 | cd[i2];
        var r_1 = mb - cd[i2];
        var v = le[cd[i2] - 1]++ << r_1;
        for (var m = v | (1 << r_1) - 1; v <= m; ++v) {
          co[rev[v] >> rvb] = sv;
        }
      }
    }
  } else {
    co = new u16(s);
    for (i2 = 0; i2 < s; ++i2) {
      if (cd[i2]) {
        co[i2] = rev[le[cd[i2] - 1]++] >> 15 - cd[i2];
      }
    }
  }
  return co;
});
var flt = new u8(288);
for (i = 0; i < 144; ++i)
  flt[i] = 8;
var i;
for (i = 144; i < 256; ++i)
  flt[i] = 9;
var i;
for (i = 256; i < 280; ++i)
  flt[i] = 7;
var i;
for (i = 280; i < 288; ++i)
  flt[i] = 8;
var i;
var fdt = new u8(32);
for (i = 0; i < 32; ++i)
  fdt[i] = 5;
var i;
var flrm = /* @__PURE__ */ hMap(flt, 9, 1);
var fdrm = /* @__PURE__ */ hMap(fdt, 5, 1);
var max = function(a) {
  var m = a[0];
  for (var i2 = 1; i2 < a.length; ++i2) {
    if (a[i2] > m)
      m = a[i2];
  }
  return m;
};
var bits = function(d, p, m) {
  var o = p / 8 | 0;
  return (d[o] | d[o + 1] << 8) >> (p & 7) & m;
};
var bits16 = function(d, p) {
  var o = p / 8 | 0;
  return (d[o] | d[o + 1] << 8 | d[o + 2] << 16) >> (p & 7);
};
var shft = function(p) {
  return (p + 7) / 8 | 0;
};
var slc = function(v, s, e) {
  if (s == null || s < 0)
    s = 0;
  if (e == null || e > v.length)
    e = v.length;
  return new u8(v.subarray(s, e));
};
var ec = [
  "unexpected EOF",
  "invalid block type",
  "invalid length/literal",
  "invalid distance",
  "stream finished",
  "no stream handler",
  ,
  // determined by compression function
  "no callback",
  "invalid UTF-8 data",
  "extra field too long",
  "date not in range 1980-2099",
  "filename too long",
  "stream finishing",
  "invalid zip data"
  // determined by unknown compression method
];
var err = function(ind, msg, nt2) {
  var e = new Error(msg || ec[ind]);
  e.code = ind;
  if (Error.captureStackTrace)
    Error.captureStackTrace(e, err);
  if (!nt2)
    throw e;
  return e;
};
var inflt = function(dat, st2, buf, dict) {
  var sl = dat.length, dl = dict ? dict.length : 0;
  if (!sl || st2.f && !st2.l)
    return buf || new u8(0);
  var noBuf = !buf;
  var resize = noBuf || st2.i != 2;
  var noSt = st2.i;
  if (noBuf)
    buf = new u8(sl * 3);
  var cbuf = function(l4) {
    var bl = buf.length;
    if (l4 > bl) {
      var nbuf = new u8(Math.max(bl * 2, l4));
      nbuf.set(buf);
      buf = nbuf;
    }
  };
  var final = st2.f || 0, pos = st2.p || 0, bt2 = st2.b || 0, lm = st2.l, dm = st2.d, lbt = st2.m, dbt = st2.n;
  var tbts = sl * 8;
  do {
    if (!lm) {
      final = bits(dat, pos, 1);
      var type = bits(dat, pos + 1, 3);
      pos += 3;
      if (!type) {
        var s = shft(pos) + 4, l3 = dat[s - 4] | dat[s - 3] << 8, t = s + l3;
        if (t > sl) {
          if (noSt)
            err(0);
          break;
        }
        if (resize)
          cbuf(bt2 + l3);
        buf.set(dat.subarray(s, t), bt2);
        st2.b = bt2 += l3, st2.p = pos = t * 8, st2.f = final;
        continue;
      } else if (type == 1)
        lm = flrm, dm = fdrm, lbt = 9, dbt = 5;
      else if (type == 2) {
        var hLit = bits(dat, pos, 31) + 257, hcLen = bits(dat, pos + 10, 15) + 4;
        var tl = hLit + bits(dat, pos + 5, 31) + 1;
        pos += 14;
        var ldt = new u8(tl);
        var clt = new u8(19);
        for (var i2 = 0; i2 < hcLen; ++i2) {
          clt[clim[i2]] = bits(dat, pos + i2 * 3, 7);
        }
        pos += hcLen * 3;
        var clb = max(clt), clbmsk = (1 << clb) - 1;
        var clm = hMap(clt, clb, 1);
        for (var i2 = 0; i2 < tl; ) {
          var r = clm[bits(dat, pos, clbmsk)];
          pos += r & 15;
          var s = r >> 4;
          if (s < 16) {
            ldt[i2++] = s;
          } else {
            var c = 0, n = 0;
            if (s == 16)
              n = 3 + bits(dat, pos, 3), pos += 2, c = ldt[i2 - 1];
            else if (s == 17)
              n = 3 + bits(dat, pos, 7), pos += 3;
            else if (s == 18)
              n = 11 + bits(dat, pos, 127), pos += 7;
            while (n--)
              ldt[i2++] = c;
          }
        }
        var lt2 = ldt.subarray(0, hLit), dt2 = ldt.subarray(hLit);
        lbt = max(lt2);
        dbt = max(dt2);
        lm = hMap(lt2, lbt, 1);
        dm = hMap(dt2, dbt, 1);
      } else
        err(1);
      if (pos > tbts) {
        if (noSt)
          err(0);
        break;
      }
    }
    if (resize)
      cbuf(bt2 + 131072);
    var lms = (1 << lbt) - 1, dms = (1 << dbt) - 1;
    var lpos = pos;
    for (; ; lpos = pos) {
      var c = lm[bits16(dat, pos) & lms], sym = c >> 4;
      pos += c & 15;
      if (pos > tbts) {
        if (noSt)
          err(0);
        break;
      }
      if (!c)
        err(2);
      if (sym < 256)
        buf[bt2++] = sym;
      else if (sym == 256) {
        lpos = pos, lm = null;
        break;
      } else {
        var add = sym - 254;
        if (sym > 264) {
          var i2 = sym - 257, b = fleb[i2];
          add = bits(dat, pos, (1 << b) - 1) + fl[i2];
          pos += b;
        }
        var d = dm[bits16(dat, pos) & dms], dsym = d >> 4;
        if (!d)
          err(3);
        pos += d & 15;
        var dt2 = fd[dsym];
        if (dsym > 3) {
          var b = fdeb[dsym];
          dt2 += bits16(dat, pos) & (1 << b) - 1, pos += b;
        }
        if (pos > tbts) {
          if (noSt)
            err(0);
          break;
        }
        if (resize)
          cbuf(bt2 + 131072);
        var end = bt2 + add;
        if (bt2 < dt2) {
          var shift = dl - dt2, dend = Math.min(dt2, end);
          if (shift + bt2 < 0)
            err(3);
          for (; bt2 < dend; ++bt2)
            buf[bt2] = dict[shift + bt2];
        }
        for (; bt2 < end; ++bt2)
          buf[bt2] = buf[bt2 - dt2];
      }
    }
    st2.l = lm, st2.p = lpos, st2.b = bt2, st2.f = final;
    if (lm)
      final = 1, st2.m = lbt, st2.d = dm, st2.n = dbt;
  } while (!final);
  return bt2 != buf.length && noBuf ? slc(buf, 0, bt2) : buf.subarray(0, bt2);
};
var et = /* @__PURE__ */ new u8(0);
var b2 = function(d, b) {
  return d[b] | d[b + 1] << 8;
};
var b4 = function(d, b) {
  return (d[b] | d[b + 1] << 8 | d[b + 2] << 16 | d[b + 3] << 24) >>> 0;
};
var b8 = function(d, b) {
  return b4(d, b) + b4(d, b + 4) * 4294967296;
};
function inflateSync(data, opts) {
  return inflt(data, { i: 2 }, opts && opts.out, opts && opts.dictionary);
}
var td = typeof TextDecoder != "undefined" && /* @__PURE__ */ new TextDecoder();
var tds = 0;
try {
  td.decode(et, { stream: true });
  tds = 1;
} catch (e) {
}
var dutf8 = function(d) {
  for (var r = "", i2 = 0; ; ) {
    var c = d[i2++];
    var eb = (c > 127) + (c > 223) + (c > 239);
    if (i2 + eb > d.length)
      return { s: r, r: slc(d, i2 - 1) };
    if (!eb)
      r += String.fromCharCode(c);
    else if (eb == 3) {
      c = ((c & 15) << 18 | (d[i2++] & 63) << 12 | (d[i2++] & 63) << 6 | d[i2++] & 63) - 65536, r += String.fromCharCode(55296 | c >> 10, 56320 | c & 1023);
    } else if (eb & 1)
      r += String.fromCharCode((c & 31) << 6 | d[i2++] & 63);
    else
      r += String.fromCharCode((c & 15) << 12 | (d[i2++] & 63) << 6 | d[i2++] & 63);
  }
};
function strFromU8(dat, latin1) {
  if (latin1) {
    var r = "";
    for (var i2 = 0; i2 < dat.length; i2 += 16384)
      r += String.fromCharCode.apply(null, dat.subarray(i2, i2 + 16384));
    return r;
  } else if (td) {
    return td.decode(dat);
  } else {
    var _a2 = dutf8(dat), s = _a2.s, r = _a2.r;
    if (r.length)
      err(8);
    return s;
  }
}
var slzh = function(d, b) {
  return b + 30 + b2(d, b + 26) + b2(d, b + 28);
};
var zh = function(d, b, z23) {
  var fnl = b2(d, b + 28), efl = b2(d, b + 30), fn2 = strFromU8(d.subarray(b + 46, b + 46 + fnl), !(b2(d, b + 8) & 2048)), es = b + 46 + fnl;
  var _a2 = z64hs(d, es, efl, z23, b4(d, b + 20), b4(d, b + 24), b4(d, b + 42)), sc = _a2[0], su = _a2[1], off = _a2[2];
  return [b2(d, b + 10), sc, su, fn2, es + efl + b2(d, b + 32), off];
};
var z64hs = function(d, b, l3, z23, sc, su, off) {
  var nsc = sc == 4294967295, nsu = su == 4294967295, noff = off == 4294967295, e = b + l3;
  var nf = nsc + nsu + noff;
  if (z23 && nf) {
    for (; b + 4 < e; b += 4 + b2(d, b + 2)) {
      if (b2(d, b) == 1) {
        return [
          nsc ? b8(d, b + 4 + 8 * nsu) : sc,
          nsu ? b8(d, b + 4) : su,
          noff ? b8(d, b + 4 + 8 * (nsu + nsc)) : off,
          1
        ];
      }
    }
    if (z23 < 2)
      err(13);
  }
  return [sc, su, off, 0];
};
function unzipSync(data, opts) {
  var files = {};
  var e = data.length - 22;
  for (; b4(data, e) != 101010256; --e) {
    if (!e || data.length - e > 65558)
      err(13);
  }
  ;
  var c = b2(data, e + 8);
  if (!c)
    return {};
  var o = b4(data, e + 16);
  var z23 = b4(data, e - 20) == 117853008;
  if (z23) {
    var ze2 = b4(data, e - 12);
    z23 = b4(data, ze2) == 101075792;
    if (z23) {
      c = b4(data, ze2 + 32);
      o = b4(data, ze2 + 48);
    }
  }
  var fltr = opts && opts.filter;
  for (var i2 = 0; i2 < c; ++i2) {
    var _a2 = zh(data, o, z23), c_2 = _a2[0], sc = _a2[1], su = _a2[2], fn2 = _a2[3], no = _a2[4], off = _a2[5], b = slzh(data, off);
    o = no;
    if (!fltr || fltr({
      name: fn2,
      size: sc,
      originalSize: su,
      compression: c_2
    })) {
      if (!c_2)
        files[fn2] = slc(data, b, b + sc);
      else if (c_2 == 8)
        files[fn2] = inflateSync(data.subarray(b, b + sc), { out: new u8(su) });
      else
        err(14, "unknown compression type " + c_2);
    }
  }
  return files;
}

// ../../packages/shared/src/work-archive.ts
import { z as z9 } from "zod";

// ../../packages/shared/src/canvas/ops/apply.ts
import { z as z8 } from "zod";

// ../../packages/shared/src/canvas/ops/groups.ts
function nodeBounds(nodes) {
  return nodes.reduce(
    (acc, node) => ({
      left: Math.min(acc.left, node.position.x),
      top: Math.min(acc.top, node.position.y),
      right: Math.max(acc.right, node.position.x + node.width),
      bottom: Math.max(acc.bottom, node.position.y + node.height)
    }),
    { left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity }
  );
}
var GROUP_WRAP_PADDING = 24;
var GROUP_WRAP_TOP_PADDING = 52;
function selectedGroupIds(selectedIds, nodes) {
  return new Set(nodes.filter((node) => selectedIds.has(node.id) && node.type === "group" /* Group */).map((node) => node.id));
}
function collectGroupMemberNodes(selectedIds, nodes) {
  const groups = selectedGroupIds(selectedIds, nodes);
  return nodes.filter((node) => node.type !== "group" /* Group */ && (selectedIds.has(node.id) || node.metadata?.groupId != null && groups.has(node.metadata.groupId)));
}
function getGroupWrapRect(members) {
  const bounds = nodeBounds(members);
  return {
    x: bounds.left - GROUP_WRAP_PADDING,
    y: bounds.top - GROUP_WRAP_TOP_PADDING,
    width: bounds.right - bounds.left + GROUP_WRAP_PADDING * 2,
    height: bounds.bottom - bounds.top + GROUP_WRAP_TOP_PADDING + GROUP_WRAP_PADDING
  };
}
function emptyGroupIds(nodes, candidates) {
  const used = new Set(nodes.flatMap((node) => node.type !== "group" /* Group */ && node.metadata?.groupId ? [node.metadata.groupId] : []));
  return new Set(nodes.filter((node) => node.type === "group" /* Group */ && candidates.has(node.id) && !used.has(node.id)).map((node) => node.id));
}
function withoutRemoved(nodes, connections2, removedIds) {
  return {
    nodes: nodes.filter((node) => !removedIds.has(node.id)),
    connections: connections2.filter((connection) => !removedIds.has(connection.fromNodeId) && !removedIds.has(connection.toNodeId))
  };
}
function applyGroupSelection(selectedIds, nodes, connections2, group) {
  const members = collectGroupMemberNodes(selectedIds, nodes);
  if (members.length < 2) return null;
  const memberIds = new Set(members.map((node) => node.id));
  const previousGroupIds = new Set(members.flatMap((node) => node.metadata?.groupId ? [node.metadata.groupId] : []));
  const flattenedGroupIds = selectedGroupIds(selectedIds, nodes);
  const updated = nodes.filter((node) => !flattenedGroupIds.has(node.id)).map((node) => memberIds.has(node.id) ? { ...node, metadata: { ...node.metadata, groupId: group.id } } : node);
  const insertAt = updated.findIndex((node) => memberIds.has(node.id));
  const withGroup = insertAt < 0 ? [...updated, group] : [...updated.slice(0, insertAt), group, ...updated.slice(insertAt)];
  const next = withoutRemoved(withGroup, connections2, /* @__PURE__ */ new Set([...flattenedGroupIds, ...emptyGroupIds(withGroup, previousGroupIds)]));
  return { ...next, selectedIds: [group.id] };
}
function applyUngroupSelection(selectedIds, nodes, connections2) {
  const flattenedGroupIds = selectedGroupIds(selectedIds, nodes);
  if (!flattenedGroupIds.size && !nodes.some((node) => selectedIds.has(node.id) && node.metadata?.groupId)) return null;
  const releasedIds = /* @__PURE__ */ new Set();
  const previousGroupIds = /* @__PURE__ */ new Set();
  const updated = nodes.filter((node) => !flattenedGroupIds.has(node.id)).map((node) => {
    const groupId = node.metadata?.groupId;
    if (!groupId) return node;
    if (!flattenedGroupIds.has(groupId) && !selectedIds.has(node.id)) return node;
    releasedIds.add(node.id);
    previousGroupIds.add(groupId);
    return { ...node, metadata: { ...node.metadata, groupId: void 0 } };
  });
  const next = withoutRemoved(updated, connections2, /* @__PURE__ */ new Set([...flattenedGroupIds, ...emptyGroupIds(updated, previousGroupIds)]));
  return { ...next, selectedIds: next.nodes.filter((node) => selectedIds.has(node.id) || releasedIds.has(node.id)).map((node) => node.id) };
}
function setGroupMembers(groupId, memberIds, nodes, connections2) {
  const group = nodes.find((node) => node.id === groupId);
  if (group?.type !== "group" /* Group */) throw new Error("GROUP_NOT_FOUND");
  const members = nodes.filter((node) => memberIds.has(node.id));
  if (members.length !== memberIds.size || members.some((node) => node.type === "group" /* Group */)) throw new Error("GROUP_MEMBER_INVALID");
  const previousGroupIds = new Set(members.flatMap((node) => node.metadata?.groupId && node.metadata.groupId !== groupId ? [node.metadata.groupId] : []));
  const rect = members.length ? getGroupWrapRect(members) : null;
  const updated = nodes.map((node) => {
    if (node.id === groupId && rect) return { ...node, position: { x: rect.x, y: rect.y }, width: rect.width, height: rect.height };
    if (memberIds.has(node.id)) return { ...node, metadata: { ...node.metadata, groupId } };
    if (node.metadata?.groupId === groupId) return { ...node, metadata: { ...node.metadata, groupId: void 0 } };
    return node;
  });
  return withoutRemoved(updated, connections2, emptyGroupIds(updated, previousGroupIds));
}

// ../../packages/shared/src/canvas/ops/apply.ts
var nodePropertiesSchema = canvasNodeSchema.omit({ metadata: true });
var nodePatchSchema = canvasNodeSchema.pick({ type: true, title: true, position: true, width: true, height: true, metadata: true }).partial();
var canvasDocumentOpSchema = z8.discriminatedUnion("type", [
  z8.object({ type: z8.literal("add_node"), node: canvasNodeSchema }).strict(),
  z8.object({ type: z8.literal("update_node"), id: z8.string(), patch: nodePatchSchema.optional(), metadata: nodeMetadataSchema.optional() }).strict(),
  z8.object({ type: z8.literal("move_nodes"), items: z8.array(z8.object({ id: z8.string(), x: z8.number().finite().optional(), y: z8.number().finite().optional(), dx: z8.number().finite().optional(), dy: z8.number().finite().optional() }).strict()) }).strict(),
  z8.object({ type: z8.literal("group_nodes"), ids: z8.array(z8.string()), id: z8.string(), title: z8.string() }).strict(),
  z8.object({ type: z8.literal("ungroup_nodes"), ids: z8.array(z8.string()) }).strict(),
  z8.object({ type: z8.literal("set_group_members"), groupId: z8.string(), nodeIds: z8.array(z8.string()) }).strict(),
  z8.object({ type: z8.literal("delete_node"), ids: z8.array(z8.string()) }).strict(),
  z8.object({ type: z8.literal("delete_connections"), ids: z8.array(z8.string()), all: z8.boolean().optional() }).strict(),
  z8.object({ type: z8.literal("set_reference_role"), id: z8.string(), role: referenceRoleSchema, reason: connectionSchema.shape.roleReason }).strict(),
  z8.object({ type: z8.literal("connect_nodes"), connection: connectionSchema }).strict(),
  z8.object({ type: z8.literal("replace_graph"), graph: canvasGraphSchema }).strict()
]);
function applyOps(document, ops) {
  let { nodes, connections: connections2 } = document;
  for (const op of ops) {
    switch (op.type) {
      case "add_node": {
        if (nodes.some((node) => node.id === op.node.id)) throw new Error("NODE_ID_EXISTS");
        nodes = [...nodes, canvasNodeSchema.parse(structuredClone(op.node))];
        break;
      }
      case "update_node": {
        if (!nodes.some((node) => node.id === op.id)) throw new Error("NODE_NOT_FOUND");
        const patch = op.patch && nodePatchSchema.parse(structuredClone(op.patch));
        const metadata = op.metadata && nodeMetadataSchema.parse(structuredClone(op.metadata));
        if (patch?.position) nodes = moveNodes(nodes, [{ id: op.id, ...patch.position }]);
        nodes = nodes.map((node) => {
          if (node.id !== op.id) return node;
          const changes = { ...patch?.metadata, ...metadata };
          const updated = { ...node, ...patch, metadata: patch?.metadata || metadata ? { ...node.metadata, ...changes, ...changes.prompt !== void 0 && changes.composerContent === void 0 ? { composerContent: changes.prompt } : {} } : node.metadata };
          nodePropertiesSchema.parse(updated);
          return updated;
        });
        break;
      }
      case "move_nodes":
        nodes = moveNodes(nodes, op.items);
        break;
      case "group_nodes": {
        if (op.ids.some((id4) => !nodes.some((node) => node.id === id4))) throw new Error("NODE_NOT_FOUND");
        if (nodes.some((node) => node.id === op.id)) throw new Error("NODE_ID_EXISTS");
        const members = collectGroupMemberNodes(new Set(op.ids), nodes);
        if (members.length < 2) throw new Error("GROUP_REQUIRES_MEMBERS");
        const rect = getGroupWrapRect(members);
        const group = { id: op.id, type: "group" /* Group */, title: op.title, position: { x: rect.x, y: rect.y }, width: rect.width, height: rect.height, metadata: {} };
        ({ nodes, connections: connections2 } = applyGroupSelection(new Set(op.ids), nodes, connections2, group));
        break;
      }
      case "ungroup_nodes": {
        if (op.ids.some((id4) => !nodes.some((node) => node.id === id4))) throw new Error("NODE_NOT_FOUND");
        const result2 = applyUngroupSelection(new Set(op.ids), nodes, connections2);
        if (!result2) throw new Error("GROUP_NOT_FOUND");
        ({ nodes, connections: connections2 } = result2);
        break;
      }
      case "set_group_members":
        ({ nodes, connections: connections2 } = setGroupMembers(op.groupId, new Set(op.nodeIds), nodes, connections2));
        break;
      case "delete_node": {
        const ids = new Set(op.ids);
        if (op.ids.some((id4) => !nodes.some((node) => node.id === id4))) throw new Error("NODE_NOT_FOUND");
        nodes = nodes.filter((node) => !ids.has(node.id)).map((node) => node.metadata?.groupId && ids.has(node.metadata.groupId) ? { ...node, metadata: { ...node.metadata, groupId: void 0 } } : node);
        connections2 = connections2.filter((edge) => !ids.has(edge.fromNodeId) && !ids.has(edge.toNodeId));
        break;
      }
      case "delete_connections":
        connections2 = op.all ? [] : connections2.filter((edge) => !op.ids.includes(edge.id));
        break;
      case "set_reference_role": {
        if (!connections2.some((edge) => edge.id === op.id)) throw new Error("CONNECTION_NOT_FOUND");
        connections2 = connections2.map((edge) => edge.id === op.id ? { ...edge, role: op.role, roleReason: op.reason } : edge);
        break;
      }
      case "connect_nodes": {
        const edge = op.connection;
        if (!nodes.some((node) => node.id === edge.fromNodeId) || !nodes.some((node) => node.id === edge.toNodeId)) throw new Error("NODE_NOT_FOUND");
        if (nodes.find((node) => node.id === edge.toNodeId)?.type === "group" /* Group */) throw new Error("GROUP_CONNECTION_TARGET");
        if (!connections2.some((item) => item.fromNodeId === edge.fromNodeId && item.toNodeId === edge.toNodeId)) {
          if (connections2.some((item) => item.id === edge.id)) throw new Error("CONNECTION_ID_EXISTS");
          connections2 = [...connections2, connectionSchema.parse(structuredClone(edge))];
        }
        break;
      }
      case "replace_graph": {
        const previousNodes = new Set(nodes);
        const previousById = new Map(nodes.map((node) => [node.id, node]));
        const previousConnections = new Set(connections2);
        nodes = op.graph.nodes.map((node) => {
          if (previousNodes.has(node)) return node;
          const previous = previousById.get(node.id);
          const sameContent = previous !== void 0 && previous.metadata === node.metadata;
          const parsed = canvasNodeSchema.parse(sameContent ? node : structuredClone(node));
          if (previous?.position === node.position) parsed.position = previous.position;
          if (sameContent) parsed.metadata = previous.metadata;
          else if (parsed.metadata && previous?.metadata) {
            for (const key2 of Object.keys(parsed.metadata)) {
              if (node.metadata[key2] === previous.metadata[key2]) parsed.metadata[key2] = previous.metadata[key2];
            }
          }
          return parsed;
        });
        connections2 = op.graph.connections.map((edge) => previousConnections.has(edge) ? edge : connectionSchema.parse(structuredClone(edge)));
        if (nodes.length === document.nodes.length && nodes.every((node, index) => node === document.nodes[index])) nodes = document.nodes;
        if (connections2.length === document.connections.length && connections2.every((edge, index) => edge === document.connections[index])) connections2 = document.connections;
        break;
      }
    }
  }
  const byId = new Map(nodes.map((node) => [node.id, node]));
  if (byId.size !== nodes.length) throw new Error("NODE_ID_EXISTS");
  for (const node of nodes) {
    const groupId = node.metadata?.groupId;
    if (groupId !== void 0 && (node.type === "group" /* Group */ || byId.get(groupId)?.type !== "group" /* Group */)) throw new Error("GROUP_MEMBER_INVALID");
  }
  if (new Set(connections2.map((edge) => edge.id)).size !== connections2.length) throw new Error("CONNECTION_ID_EXISTS");
  const links = /* @__PURE__ */ new Set();
  for (const edge of connections2) {
    if (!byId.has(edge.fromNodeId) || !byId.has(edge.toNodeId)) throw new Error("NODE_NOT_FOUND");
    if (byId.get(edge.toNodeId)?.type === "group" /* Group */) throw new Error("GROUP_CONNECTION_TARGET");
    const key2 = JSON.stringify([edge.fromNodeId, edge.toNodeId]);
    if (links.has(key2)) throw new Error("CONNECTION_ID_EXISTS");
    links.add(key2);
  }
  return nodes === document.nodes && connections2 === document.connections ? document : { ...document, nodes, connections: connections2 };
}
function moveNodes(nodes, items) {
  const byId = new Map(nodes.map((node) => [node.id, node]));
  const positions = new Map(items.map((item) => {
    const node = byId.get(item.id);
    if (!node) throw new Error("NODE_NOT_FOUND");
    return [item.id, { x: item.x ?? node.position.x + (item.dx ?? 0), y: item.y ?? node.position.y + (item.dy ?? 0) }];
  }));
  return nodes.map((node) => {
    const position = positions.get(node.id);
    if (position) return { ...node, position };
    const group = node.metadata?.groupId ? byId.get(node.metadata.groupId) : void 0;
    const target = group && positions.get(group.id);
    return group?.type === "group" /* Group */ && target ? { ...node, position: { x: node.position.x + target.x - group.position.x, y: node.position.y + target.y - group.position.y } } : node;
  });
}

// ../../packages/shared/src/work-archive.ts
var id3 = z9.string().min(1);
var archiveResourceSchema = z9.union([
  z9.object({ collection: z9.enum(["images", "media"]), key: id3 }).strict(),
  z9.object({ collection: z9.literal("plugin-files"), owner: id3, key: id3 }).strict()
]);
var canvas = z9.object({ kind: z9.literal("canvas"), document: canvasDocumentSchema, threads: z9.array(archiveThreadSchema) }).strict();
var work = z9.object({ kind: z9.literal("work"), work: pluginStandaloneWorkSchema }).strict();
var targetSchema = z9.discriminatedUnion("kind", [canvas, work]);
var archivePreferencesSchema = z9.object({
  viewport: z9.object({ x: z9.number(), y: z9.number(), k: z9.number().positive() }).strict(),
  backgroundMode: z9.enum(["dots", "lines", "blank"]),
  showImageInfo: z9.boolean()
}).strict();
var entrySchema2 = z9.discriminatedUnion("kind", [canvas.extend({ preferences: archivePreferencesSchema, activeThreadId: id3.nullable() }), work]).refine((entry) => entry.kind === "work" || entry.activeThreadId === null || entry.threads.some((thread) => thread.id === entry.activeThreadId));
var fileSchema = z9.object({ resource: archiveResourceSchema, path: id3, mime: z9.string(), bytes: z9.number().int().nonnegative() }).strict();
var manifest = z9.object({ app: z9.literal("infinite-canvas"), version: z9.literal(4), entries: z9.array(entrySchema2).nonempty(), files: z9.array(fileSchema) }).strict();
var installation = z9.object({ target: targetSchema, files: z9.array(fileSchema) }).strict();
function archiveResourceId(resource) {
  return JSON.stringify(resource.collection === "plugin-files" ? [resource.collection, resource.owner, resource.key] : [resource.collection, resource.key]);
}
function archiveResources(target) {
  const refs = /* @__PURE__ */ new Map();
  const visit = (resource) => {
    refs.set(archiveResourceId(resource), resource);
    return resource.key;
  };
  if (target.kind === "work") mapWorkResources(target.work, visit);
  else {
    mapCanvasResources(target.document, visit);
    for (const thread of target.threads) {
      for (const key2 of chatImageKeys(thread)) visit({ collection: "images", key: key2 });
    }
  }
  return refs;
}
function assertFiles(targets, files) {
  const wanted = /* @__PURE__ */ new Set();
  const ids = /* @__PURE__ */ new Set();
  for (const target of targets) {
    const key2 = JSON.stringify([target.kind, target.kind === "canvas" ? target.document.id : target.work.workId]);
    if (ids.has(key2)) throw new StorageError("STORAGE_INVALID");
    ids.add(key2);
    if (target.kind === "canvas") {
      const doc = target.document;
      if (!doc.id) throw new StorageError("STORAGE_INVALID");
      applyOps({ nodes: [], connections: [] }, [{ type: "replace_graph", graph: doc }]);
      if (target.threads.some((thread) => thread.projectId !== doc.id) || new Set(target.threads.map((thread) => thread.id)).size !== target.threads.length) throw new StorageError("STORAGE_INVALID");
    }
    for (const key3 of archiveResources(target).keys()) wanted.add(key3);
  }
  if (files.length !== wanted.size) throw new StorageError("STORAGE_INVALID");
  for (const { resource, blob } of files) {
    if (!archiveResourceSchema.safeParse(resource).success || !(blob instanceof Blob) || !wanted.delete(archiveResourceId(resource))) throw new StorageError("STORAGE_INVALID");
  }
}
function validateArchiveData(validate) {
  try {
    return validate();
  } catch {
    throw new StorageError("STORAGE_INVALID");
  }
}
function assertArchiveInstall(install, preferences) {
  validateArchiveData(() => {
    if (!targetSchema.safeParse(install.target).success) throw new StorageError("STORAGE_INVALID");
    if (preferences !== void 0 && (install.target.kind !== "canvas" || !archivePreferencesSchema.safeParse(preferences).success)) throw new StorageError("STORAGE_INVALID");
    assertFiles([install.target], install.files);
  });
}
function decode(bytes, name, schema) {
  const seen = /* @__PURE__ */ new Set();
  const zip = unzipSync(bytes, { filter: (file) => {
    if (seen.has(file.name)) throw new StorageError("STORAGE_INVALID");
    seen.add(file.name);
    return true;
  } });
  if (!zip[name]) throw new StorageError("STORAGE_INVALID");
  const data = JSON.parse(strFromU8(zip[name]));
  if (!schema.safeParse(data).success || seen.size !== data.files.length + 1) throw new StorageError("STORAGE_INVALID");
  const files = data.files.map(({ resource, path: path13, bytes: bytes2, mime }, index) => {
    if (path13 !== `files/${index}` || zip[path13]?.length !== bytes2) throw new StorageError("STORAGE_INVALID");
    return { resource, blob: new Blob([zip[path13]], { type: mime }) };
  });
  return { data, files };
}
function decodeArchiveInstall(bytes) {
  return validateArchiveData(() => {
    const { data, files } = decode(bytes, "install.json", installation);
    const install = { target: data.target, files };
    assertArchiveInstall(install);
    return install;
  });
}

// ../../packages/shared/src/resource-references.ts
function referenceCollections(resource) {
  if (!archiveResourceSchema.safeParse(resource).success) throw new StorageError("STORAGE_INVALID");
  if (resource.collection === "plugin-files") return ["projects", "works", "plugin:" + resource.owner];
  if (resource.collection === "media") return ["projects", "library", "videoRecords", "audioRecords"];
  return ["projects", "chats", "library", "imageRecords", "videoRecords"];
}
function collectStorageReferences(resource, collection, key2, value) {
  if (!referenceCollections(resource).includes(collection) || value === null) return [];
  const wanted = archiveResourceId(resource);
  const matches = (ref) => archiveResourceId(ref) === wanted;
  try {
    switch (collection) {
      case "projects": {
        const document = canvasDocumentSchema.parse(value);
        if (!key2 || key2 !== document.id) throw new StorageError("STORAGE_INVALID");
        return archiveResources({ kind: "canvas", document, threads: [] }).has(wanted) ? [{ kind: "project", id: key2, title: document.title }] : [];
      }
      case "works": {
        const work2 = pluginStandaloneWorkSchema.parse(value);
        if (key2 !== work2.workId) throw new StorageError("STORAGE_INVALID");
        return archiveResources({ kind: "work", work: work2 }).has(wanted) ? [{ kind: "work", id: key2, owner: work2.owner, title: work2.title }] : [];
      }
      case "chats": {
        const thread = archiveThreadSchema.parse(value);
        if (key2 !== thread.id) throw new StorageError("STORAGE_INVALID");
        return chatImageKeys(thread).has(resource.key) ? [{ kind: "chat", id: key2, projectId: thread.projectId, title: thread.title }] : [];
      }
      case "library": {
        if (key2 !== "state") return [];
        const { assets } = assetLibrarySchema.parse(value).state;
        if (new Set(assets.map((asset2) => asset2.id)).size !== assets.length) throw new StorageError("STORAGE_INVALID");
        return assets.filter((asset2) => assetResources(asset2).some(matches)).map((asset2) => ({ kind: "asset", id: asset2.id, title: asset2.title }));
      }
      case "imageRecords":
      case "videoRecords":
      case "audioRecords": {
        const kind = collection === "imageRecords" ? "image" : collection === "videoRecords" ? "video" : "audio";
        const record2 = portableGenerationRecord(kind, value);
        if (key2 !== record2.id) throw new StorageError("STORAGE_INVALID");
        return generationResources(kind, record2).some(matches) ? [{ kind: `${kind}-record`, id: key2 }] : [];
      }
      default: {
        if (resource.collection !== "plugin-files" || !key2.startsWith(pluginSyncStoragePrefix)) return [];
        const domain = key2.slice(pluginSyncStoragePrefix.length);
        if (!domain.startsWith(resource.owner + ":") || !extensionIdSchema.safeParse(domain).success) throw new StorageError("STORAGE_INVALID");
        const snapshot = pluginSyncSnapshotSchema.parse(value);
        return snapshot.records.filter((record2) => record2.files.some((file) => file.key === resource.key)).map((record2) => ({ kind: "plugin-data", id: record2.id, owner: resource.owner, domain }));
      }
    }
  } catch {
    throw new StorageError("STORAGE_INVALID");
  }
}
function collectStringValues(value, into = /* @__PURE__ */ new Set()) {
  if (typeof value === "string") into.add(value);
  else if (value !== null && typeof value === "object") for (const item of Object.values(value)) collectStringValues(item, into);
  return into;
}

// ../../packages/shared/src/workspace-config.ts
import { z as z11 } from "zod";

// ../../packages/shared/src/object-storage.ts
import { z as z10 } from "zod";
var objectStorageConfigSchema = z10.object({
  endpoint: z10.string(),
  region: z10.string(),
  bucket: z10.string(),
  accessKeyId: z10.string(),
  secretAccessKey: z10.string(),
  publicBaseUrl: z10.string(),
  forcePathStyle: z10.boolean()
});

// ../../packages/shared/src/workspace-config.ts
var syncTransportIdSchema = z11.string().regex(/^[a-z0-9][a-z0-9-]*:[^:\s]+$/);
var syncTransportFieldKeySchema = z11.string().regex(/^[A-Za-z][A-Za-z0-9_-]*$/).refine((key2) => key2 !== "prototype" && !Object.hasOwn(Object.prototype, key2));
var packageName = z11.string().min(1).refine((key2) => key2 !== "__proto__");
var timestamp2 = z11.string().datetime({ offset: true });
var syncConnectionConfigSchema = z11.object({
  url: z11.string(),
  directory: z11.string(),
  values: z11.record(syncTransportFieldKeySchema, z11.string()),
  lastSyncedAt: z11.union([z11.literal(""), timestamp2])
}).strict();
var connections = z11.record(syncTransportIdSchema, z11.record(packageName, syncConnectionConfigSchema));
var workspaceConfigSchema = z11.object({ syncConnections: connections, objectStorage: objectStorageConfigSchema }).strict();
var defaultWorkspaceConfig = {
  syncConnections: {},
  objectStorage: { endpoint: "", region: "", bucket: "", accessKeyId: "", secretAccessKey: "", publicBaseUrl: "", forcePathStyle: true }
};
var storedWorkspaceConfigSchema = z11.object({ objectStorage: objectStorageConfigSchema, syncConnections: connections.default({}) });
var workspaceConfigMutationSchema = z11.discriminatedUnion("kind", [
  z11.object({ kind: z11.literal("objectStorage"), config: objectStorageConfigSchema }).strict(),
  z11.object({ kind: z11.literal("connection"), id: syncTransportIdSchema, packageName, config: syncConnectionConfigSchema }).strict(),
  z11.object({ kind: z11.literal("confirm"), id: syncTransportIdSchema, packageName, expected: syncConnectionConfigSchema, syncedAt: timestamp2 }).strict()
]);
function workspaceConnection(config2, id4, owner) {
  const entries = config2.syncConnections[id4];
  return entries && Object.hasOwn(entries, owner) ? entries[owner] : null;
}
function applyWorkspaceConfigMutation(current, change) {
  if (change.kind === "objectStorage") return { ...current, objectStorage: change.config };
  const previous = workspaceConnection(current, change.id, change.packageName);
  const config2 = change.kind === "confirm" ? change.expected : change.config;
  const same = previous && previous.url === config2.url && previous.directory === config2.directory && Object.keys(previous.values).length === Object.keys(config2.values).length && Object.entries(config2.values).every(([key2, value]) => Object.hasOwn(previous.values, key2) && previous.values[key2] === value);
  if (change.kind === "confirm" && (!same || previous.lastSyncedAt !== config2.lastSyncedAt)) return null;
  const lastSyncedAt = change.kind === "confirm" ? change.syncedAt : same ? previous.lastSyncedAt : "";
  return { ...current, syncConnections: {
    ...current.syncConnections,
    [change.id]: { ...current.syncConnections[change.id], [change.packageName]: { ...config2, lastSyncedAt } }
  } };
}

// ../../packages/server/src/storage/fs-storage.ts
var directories = {
  projects: "projects",
  works: "works",
  library: "library",
  scripts: "scripts",
  state: "state",
  preferences: "preferences",
  imageRecords: "records/image",
  videoRecords: "records/video",
  audioRecords: "records/audio",
  agentRecords: "records/agent",
  chats: "chats",
  images: "assets/images",
  previews: "assets/previews",
  media: "assets/media",
  privateChannels: "private/channels",
  privateConfig: "private/config",
  task: "private/task",
  assetDerivations: "private/asset-derivations"
};
var publicStorageCollections = ["projects", "works", "library", "scripts", "state", "preferences", "imageRecords", "videoRecords", "audioRecords", "agentRecords", "chats", "images", "previews", "media"];
var binaryDirectories = ["assets/images", "assets/previews", "assets/media"];
var recordDirectories = [...Object.values(directories).filter((directory) => !directory.startsWith("assets/") && !directory.startsWith("private/")), directories.task];
var pluginData = "plugins/data";
var pluginFiles = "plugins/files";
var extensions = {
  "image/png": "png",
  "image/jpeg": "jpg",
  "image/webp": "webp",
  "image/gif": "gif",
  "image/avif": "avif",
  "image/svg+xml": "svg",
  "video/mp4": "mp4",
  "video/webm": "webm",
  "video/quicktime": "mov",
  "audio/mpeg": "mp3",
  "audio/wav": "wav",
  "audio/ogg": "ogg",
  "audio/mp4": "m4a",
  "audio/webm": "weba"
};
function safeName(key2) {
  return /^[a-z0-9_-]{1,100}$/.test(key2) ? key2 : createHash2("sha256").update(key2).digest("hex");
}
function binaryFile(base, mime) {
  return `${base}.${extensions[mime] ?? "bin"}`;
}
function isBinary(collection) {
  return collection === "images" || collection === "previews" || collection === "media" || collection.startsWith("plugin-files:");
}
async function readNames(directory) {
  return readdir2(directory).catch((error) => {
    if (error.code === "ENOENT") return [];
    throw error;
  });
}
async function readRows(directory) {
  const names = (await readNames(directory)).filter((name) => name.endsWith(".json"));
  return Promise.all(names.map(async (name) => ({ base: path5.join(directory, name.slice(0, -5)), row: JSON.parse(await readFile3(path5.join(directory, name), "utf8")) })));
}
var FsStorage = class _FsStorage {
  constructor(directory, lock) {
    this.directory = directory;
    this.lock = lock;
  }
  directory;
  lock;
  queue = Promise.resolve();
  listeners = /* @__PURE__ */ new Set();
  closing = false;
  static async open(directory) {
    await mkdir3(directory, { recursive: true, mode: 448 });
    const lock = await open(path5.join(directory, ".canvas.lock"), "a+", 384);
    try {
      if (!tryLock(lock.fd)) throw new StorageError("WORKSPACE_LOCKED");
      const manifest2 = path5.join(directory, "workspace.json");
      try {
        const data = JSON.parse(await readFile3(manifest2, "utf8"));
        if (data.schemaVersion !== 1) throw new StorageError("STORAGE_INVALID");
      } catch (error) {
        if (error.code !== "ENOENT") throw error;
        await writeFile3(manifest2, JSON.stringify({ schemaVersion: 1, id: randomUUID3() }, null, 2), { mode: 384 });
      }
      return new _FsStorage(directory, lock);
    } catch (error) {
      await lock.close();
      throw error;
    }
  }
  collectionPath(collection) {
    const relative = collection.startsWith("plugin:") ? `${pluginData}/${safeName(collection.slice("plugin:".length))}` : collection.startsWith("plugin-files:") ? `${pluginFiles}/${safeName(collection.slice("plugin-files:".length))}` : directories[collection];
    if (!relative) throw new StorageError("STORAGE_INVALID");
    return path5.join(this.directory, relative);
  }
  recordPath(collection, key2) {
    if (collection === "projects" && !/^[\w-]+$/.test(key2)) throw new StorageError("STORAGE_INVALID");
    return path5.join(this.collectionPath(collection), `${collection === "projects" ? key2 : safeName(key2)}.json`);
  }
  binaryPath(collection, key2, mime) {
    return binaryFile(this.recordPath(collection, key2).slice(0, -5), mime);
  }
  read(collection, key2) {
    return readDiskJson(this.recordPath(collection, key2));
  }
  async list(collection) {
    return (await readRows(this.collectionPath(collection))).map(({ row }) => row);
  }
  async inspectEntries(collection) {
    if (!publicStorageCollections.some((name) => name === collection)) throw new StorageError("STORAGE_INVALID");
    const records = (await this.list(collection)).filter((record2) => record2.value !== null);
    return Promise.all(records.map(async (record2) => {
      const binary = isBinary(collection);
      const file = binary ? this.binaryPath(collection, record2.key, record2.value.mime) : this.recordPath(collection, record2.key);
      return { key: record2.key, name: record2.key, bytes: (await stat2(file)).size, mimeType: binary ? record2.value.mime : null };
    }));
  }
  inspectImagePreview(key2) {
    return this.openAsset("previews", key2);
  }
  /** 插件设置的正文不参与盘点，只解析以同步域信封开头的记录。 */
  async listSyncDomains(collection) {
    const directory = this.collectionPath(collection), header = `{
  "key": "${pluginSyncStoragePrefix}`;
    const texts = await Promise.all((await readNames(directory)).filter((name) => name.endsWith(".json")).map((name) => readFile3(path5.join(directory, name), "utf8")));
    return texts.filter((text2) => text2.startsWith(header)).map((text2) => {
      try {
        return JSON.parse(text2);
      } catch {
        throw new StorageError("STORAGE_INVALID");
      }
    });
  }
  async inspectReferences(resource, signal) {
    if (!archiveResourceSchema.safeParse(resource).success) throw new StorageError("STORAGE_INVALID");
    const references = [];
    for (const collection of referenceCollections(resource)) {
      signal?.throwIfAborted();
      const rows = collection === "library" ? [await this.read("library", "state")] : collection.startsWith("plugin:") ? await this.listSyncDomains(collection) : await this.list(collection);
      for (const row of rows) if (row) references.push(...collectStorageReferences(resource, collection, row.key, row.value));
    }
    signal?.throwIfAborted();
    return references;
  }
  async inspectUsage() {
    const [files, disk] = await Promise.all([readFileSizes(this.directory), statfs(this.directory)]);
    const categories = [];
    const takeFiles = (prefix) => {
      let bytes = 0;
      let records = 0;
      for (const [name, size] of files) {
        if (!name.startsWith(`${prefix}/`)) continue;
        bytes += size;
        records += 1;
        files.delete(name);
      }
      return { bytes, records };
    };
    for (const id4 of publicStorageCollections) {
      const records = (await this.list(id4)).filter((record2) => record2.value !== null);
      categories.push({ id: id4, ...storageCategoryInfo[id4], bytes: takeFiles(directories[id4]).bytes, records: records.length });
    }
    const pluginDataUsage = [takeFiles(pluginData), takeFiles(pluginFiles)];
    categories.push({ id: "pluginData", ...storageCategoryInfo.pluginData, bytes: pluginDataUsage[0].bytes + pluginDataUsage[1].bytes, records: pluginDataUsage[0].records + pluginDataUsage[1].records });
    for (const [id4, directory] of [["private", "private"], ["pluginPackages", "plugins"]]) {
      categories.push({ id: id4, ...storageCategoryInfo[id4], ...takeFiles(directory) });
    }
    categories.push({ id: "other", ...storageCategoryInfo.other, bytes: [...files.values()].reduce((sum, size) => sum + size, 0), records: files.size });
    return {
      scope: "workspace",
      categories,
      contentBytes: categories.reduce((sum, category) => sum + category.bytes, 0),
      usedBytes: (disk.blocks - disk.bfree) * disk.bsize,
      totalBytes: disk.blocks * disk.bsize,
      availableBytes: disk.bavail * disk.bsize
    };
  }
  /** 删除没有被任何记录引用的原件及缩略图，返回删除的文件数与字节数。 */
  cleanup() {
    return this.commit(async () => {
      const subdirectories = async (parent) => (await readNames(path5.join(this.directory, parent))).map((name) => path5.join(parent, name));
      const [dataDirectories, fileDirectories] = await Promise.all([subdirectories(pluginData), subdirectories(pluginFiles)]);
      const used = /* @__PURE__ */ new Set();
      for (const directory of [...recordDirectories, ...dataDirectories]) {
        for (const { row } of await readRows(path5.join(this.directory, directory))) collectStringValues(row.value, used);
      }
      let files = 0, bytes = 0;
      for (const directory of [...binaryDirectories, ...fileDirectories]) {
        for (const { base, row } of await readRows(path5.join(this.directory, directory))) {
          if (used.has(row.key)) continue;
          const file = binaryFile(base, row.value.mime);
          bytes += (await stat2(file)).size;
          files += 1;
          await rm3(`${base}.json`);
          await rm3(file);
        }
      }
      return { files, bytes };
    });
  }
  commit(operation) {
    if (this.closing) return Promise.reject(new StorageError("STORAGE_UNAVAILABLE"));
    const pending = this.queue.then(operation);
    this.queue = pending.catch(() => void 0);
    return pending;
  }
  async replace(collection, record2, clientId) {
    await writeDiskJson(this.recordPath(collection, record2.key), record2);
    this.notify(collection, record2.key, clientId);
    return record2;
  }
  notify(collection, key2, clientId) {
    const event = { collection, key: key2, clientId };
    for (const listener of this.listeners) {
      try {
        listener(event);
      } catch (error) {
        logger.error("\u5B58\u50A8\u53D8\u66F4\u901A\u77E5\u5931\u8D25", { collection, key: key2, error });
      }
    }
  }
  installArchive(install, clientId) {
    return this.commit(async () => {
      const { target } = install;
      const [collection, key2] = target.kind === "canvas" ? ["projects", target.document.id] : ["works", target.work.workId];
      if ((await this.read(collection, key2))?.value) return;
      for (const { resource, blob } of install.files) {
        const owner = resource.collection === "plugin-files" ? `plugin-files:${resource.owner}` : resource.collection;
        await this.writeAsset(owner, resource.key, Readable.from(Buffer.from(await blob.arrayBuffer())), blob.type, clientId);
      }
      if (target.kind === "canvas") {
        for (const thread of target.threads) await this.replace("chats", { key: thread.id, value: thread }, clientId);
        await this.replace(collection, { key: key2, value: serializeCanvasDocument(target.document) }, clientId);
      } else await this.replace(collection, { key: key2, value: serializeStandaloneWork(key2, target.work), updatedAt: nextRecordUpdatedAt() }, clientId);
    });
  }
  createWork(key2, value, clientId) {
    const work2 = serializeStandaloneWork(key2, value);
    return this.commit(async () => {
      const previous = (await this.read("works", key2))?.value;
      if (previous) return sameWorkOwner(previous, work2) && previous.title === work2.title;
      await this.replace("works", { key: key2, value: work2, updatedAt: nextRecordUpdatedAt() }, clientId);
      return true;
    });
  }
  compareWorkSync(key2, expected, next, clientId) {
    if (key2 !== next.id) throw new StorageError("STORAGE_INVALID");
    return this.commit(async () => {
      const record2 = await this.read("works", key2);
      const current = record2?.value == null ? null : storedWorkSyncRecord(key2, record2.value, record2.updatedAt);
      const digest = current && createHash2("sha256").update(workSyncBaseline(current)).digest("hex");
      if (digest !== expected || !canCompareWorkSync(current, current, next)) return false;
      await this.replace("works", { key: key2, value: next.work, updatedAt: next.updatedAt }, clientId);
      return true;
    });
  }
  writeChat(key2, next, clientId, expected) {
    if (next && next.id !== key2) throw new StorageError("STORAGE_INVALID");
    return this.commit(async () => {
      const raw = await this.read("chats", key2);
      const current = raw && storedChatSyncRecord(raw);
      let record2 = next;
      if (expected !== void 0) {
        const digest = current && createHash2("sha256").update(chatSyncBaseline(current)).digest("hex");
        if (!next || expected !== digest || !canCompareChatSync(current, current, next)) return false;
        if (next.thread && (await this.read("projects", next.projectId))?.value?.id !== next.projectId) return false;
      } else record2 = ordinaryChatWrite(current, next);
      if (record2 && (!current || !sameChatSyncRecord(current, record2))) {
        return this.replace("chats", { key: key2, value: record2.thread, ...!record2.thread && { projectId: record2.projectId, deletedAt: record2.updatedAt } }, clientId);
      }
      return raw ?? { key: key2, value: null };
    });
  }
  updateWorkspaceConfig(change, clientId) {
    return this.commit(async () => {
      const previous = await this.read("privateConfig", "workspace");
      const parsed = storedWorkspaceConfigSchema.safeParse(previous?.value ?? defaultWorkspaceConfig);
      if (!parsed.success) throw new StorageError("STORAGE_INVALID");
      const next = applyWorkspaceConfigMutation(parsed.data, change);
      if (!next) return false;
      await this.replace("privateConfig", { key: "workspace", value: next }, clientId);
      return true;
    });
  }
  comparePluginSyncData(owner, domainId, expected, next, clientId) {
    return this.commit(async () => {
      if (!domainId.startsWith(owner + ":")) throw new StorageError("STORAGE_INVALID");
      const collection = "plugin:" + owner, key2 = pluginSyncStorageKey(domainId);
      const current = (await this.read(collection, key2))?.value;
      const digest = current == null ? null : createHash2("sha256").update(JSON.stringify(current)).digest("hex");
      if (digest !== expected) return false;
      if (current && current.dataVersion !== next.dataVersion) throw new StorageError("STORAGE_INVALID");
      await this.replace(collection, { key: key2, value: next }, clientId);
      return true;
    });
  }
  deleteProject(key2, deletion, clientId) {
    return this.commit(async () => {
      if (!projectDeletionSchema.safeParse(deletion).success || deletion.expectedDocument && deletion.expectedDocument.id !== key2) throw new StorageError("STORAGE_INVALID");
      const current = await this.read("projects", key2);
      if (deletion.deletedAt !== void 0) {
        if (current && (current.deletedAt === deletion.deletedAt || Date.parse(current.value?.updatedAt ?? current.deletedAt) > Date.parse(deletion.deletedAt))) return current;
      } else if (current && (current.value === null || deletion.expectedDocument !== void 0 && !isDeepStrictEqual(deletion.expectedDocument, current.value))) {
        return current;
      }
      return this.replace("projects", { key: key2, value: null, deletedAt: deletion.deletedAt ?? (/* @__PURE__ */ new Date()).toISOString() }, clientId);
    });
  }
  save(collection, key2, value, clientId) {
    if (isBinary(collection)) return Promise.reject(new StorageError("STORAGE_INVALID"));
    if (collection === "projects" && value === null) return this.deleteProject(key2, {}, clientId);
    if (collection === "chats") return this.writeChat(key2, value === null ? null : storedChatSyncRecord({ key: key2, value: structuredClone(value) }), clientId).then((record2) => {
      if (!record2) throw new StorageError("STORAGE_INVALID");
      return record2;
    });
    return this.commit(async () => {
      let updatedAt;
      if (collection === "projects" && value !== null) {
        const result2 = canvasDocumentSchema.safeParse(value);
        if (!result2.success || result2.data.id !== key2) throw new StorageError("STORAGE_INVALID");
        value = serializeCanvasDocument(value);
      } else if (collection === "works" && value !== null) {
        const work2 = serializeStandaloneWork(key2, value);
        const previous = await this.read(collection, key2);
        if (previous?.value && !sameWorkOwner(previous.value, work2)) throw new StorageError("STORAGE_INVALID");
        value = work2;
        updatedAt = nextRecordUpdatedAt(previous?.updatedAt);
      } else if (collection !== "library" && !collection.startsWith("plugin:") && !(collection === "privateConfig" && key2 === "workspace")) value = serializeStorageData(value);
      return this.replace(collection, { key: key2, value, ...updatedAt && { updatedAt }, ...value === null && { deletedAt: (/* @__PURE__ */ new Date()).toISOString() } }, clientId);
    });
  }
  editAssetLibrary(edits, clientId) {
    const change = assetLibraryEditsSchema.safeParse(structuredClone(edits));
    if (!change.success) return Promise.reject(new StorageError("STORAGE_INVALID"));
    return this.commit(async () => {
      const current = await this.read("library", "state");
      await this.replace("library", { key: "state", value: applyAssetEdits(current?.value ?? null, change.data) }, clientId);
    });
  }
  async writeAsset(collection, key2, source, mime, clientId) {
    if (!isBinary(collection)) throw new StorageError("STORAGE_INVALID");
    const target = this.binaryPath(collection, key2, mime), temporary = `${target}.${randomUUID3()}.tmp`;
    await mkdir3(path5.dirname(target), { recursive: true, mode: 448 });
    try {
      await pipeline(source, createWriteStream(temporary, { mode: 384 }));
      await rename3(temporary, target);
    } finally {
      await rm3(temporary, { force: true });
    }
    await writeDiskJson(this.recordPath(collection, key2), { key: key2, value: { mime } });
    this.notify(collection, key2, clientId);
  }
  saveAsset(collection, key2, source, mime, clientId) {
    return this.commit(() => this.writeAsset(collection, key2, source, mime, clientId));
  }
  removeAsset(collection, key2, clientId) {
    return this.commit(async () => {
      if (!isBinary(collection)) throw new StorageError("STORAGE_INVALID");
      const record2 = await this.read(collection, key2);
      await rm3(this.recordPath(collection, key2), { force: true });
      if (record2?.value) await rm3(this.binaryPath(collection, key2, record2.value.mime), { force: true });
      this.notify(collection, key2, clientId);
    });
  }
  async openAsset(collection, key2) {
    if (!isBinary(collection)) throw new StorageError("STORAGE_INVALID");
    const record2 = await this.read(collection, key2);
    if (!record2?.value) return null;
    return { handle: await open(this.binaryPath(collection, key2, record2.value.mime), constants.O_RDONLY | constants.O_NOFOLLOW), mime: record2.value.mime };
  }
  subscribe(listener) {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }
  async close() {
    this.closing = true;
    try {
      await this.queue;
    } finally {
      this.listeners.clear();
      await this.lock.close();
    }
  }
};
async function readFileSizes(directory, prefix = "") {
  const files = /* @__PURE__ */ new Map();
  for (const entry of await readdir2(path5.join(directory, prefix), { withFileTypes: true })) {
    const name = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) {
      for (const [file, size] of await readFileSizes(directory, name)) files.set(file, size);
    } else if (entry.isFile()) {
      files.set(name, (await stat2(path5.join(directory, name))).size);
    }
  }
  return files;
}

// src/plugins.ts
async function runPluginCommand(args, directory, registry) {
  const storage = await FsStorage.open(directory);
  const manager = new PluginManager(storage);
  try {
    if (registry) await manager.configure({ registry });
    const [command, value] = args;
    if (command === "add" || command === "update") {
      if (!value) throw new Error("PLUGIN_SPEC_REQUIRED");
      const spec = npa2(value);
      if (!spec.name) throw new Error("PLUGIN_SPEC_REQUIRED");
      const record2 = await manager.install({ name: spec.name, version: spec.rawSpec === "*" ? "latest" : spec.rawSpec, host: VERSION });
      console.log(`\u5DF2\u5B89\u88C5 ${record2.package.infiniteCanvas.name} (${record2.package.name}@${record2.package.version})`);
    } else if (command === "remove" && value) {
      await manager.remove(value);
      console.log("\u63D2\u4EF6\u5DF2\u5378\u8F7D\uFF0C\u5DF2\u6709\u5185\u5BB9\u4FDD\u7559\u3002");
    } else if ((command === "enable" || command === "disable") && value) {
      await manager.enable(value, command === "enable");
      console.log(command === "enable" ? "\u63D2\u4EF6\u5DF2\u542F\u7528\u3002" : "\u63D2\u4EF6\u5DF2\u505C\u7528\u3002");
    } else if (command === "registry") {
      if (value) await manager.configure({ registry: value });
      console.log((await manager.config()).registry);
    } else if (command === "list") {
      for (const record2 of await manager.list()) console.log(`${record2.enabled ? "\u542F\u7528" : "\u505C\u7528"}	${record2.package.infiniteCanvas.id}	${record2.package.name}@${record2.package.version}`);
    } else {
      console.log("\u7528\u6CD5\uFF1Ainfinite-canvas plugin add <\u5305\u540D[@\u7248\u672C]> [--registry <\u8F6F\u4EF6\u6E90>] [--data-dir <\u5DE5\u4F5C\u533A>]\n      infinite-canvas plugin update <\u5305\u540D[@\u7248\u672C]>\n      infinite-canvas plugin remove|enable|disable <\u63D2\u4EF6ID>\n      infinite-canvas plugin list\n      infinite-canvas plugin registry [\u8F6F\u4EF6\u6E90]\n\u7BA1\u7406\u8FD0\u884C\u4E2D\u7684\u5DE5\u4F5C\u53F0\u8BF7\u4F7F\u7528\u9875\u9762\u4E2D\u7684\u63D2\u4EF6\u5165\u53E3\uFF1B\u547D\u4EE4\u884C\u4FEE\u6539\u524D\u5148\u505C\u6B62\u8BE5\u5DE5\u4F5C\u533A\u7684\u670D\u52A1\u3002");
    }
  } catch (error) {
    console.error(getPluginErrorMessage(error));
    process.exitCode = 1;
  } finally {
    await manager.close();
    await storage.close();
  }
}

// src/cli.ts
import path12 from "node:path";
import { homedir } from "node:os";
import { readFile as readFile6, writeFile as writeFile5 } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import open2 from "open";

// ../../packages/server/src/models/tasks.ts
import { createHash as createHash3, randomUUID as randomUUID5 } from "node:crypto";
import { setTimeout as delay } from "node:timers/promises";

// ../../packages/model-runtime/src/execute.ts
import axios2 from "axios";

// ../../packages/model-runtime/src/call-scripts/template.ts
var optionDocs = {
  image: [
    "@param {string|undefined} params.options.size \u56FE\u7247\u50CF\u7D20\u5C3A\u5BF8\uFF0C\u5982 1024x1024\uFF1B\u81EA\u52A8\u65F6\u672A\u8BBE\u7F6E",
    "@param {string|undefined} params.options.ratio \u539F\u59CB\u56FE\u7247\u6BD4\u4F8B\uFF0C\u5982 16:9 \u6216 1024:768\uFF1B\u534F\u8BAE\u652F\u6301\u7684\u6BD4\u4F8B\u7531\u811A\u672C\u8F6C\u6362",
    "@param {string|undefined} params.options.resolution \u56FE\u7247\u9884\u8BBE\u5206\u8FA8\u7387\u6863\u4F4D\uFF0C\u5982 1K\u30012K\u30014K\uFF1B\u81EA\u5B9A\u4E49\u5C3A\u5BF8\u672A\u8BBE\u7F6E\uFF0C\u7531\u811A\u672C\u6309\u9700\u63A8\u5BFC",
    "@param {string|undefined} params.options.quality \u56FE\u7247\u8D28\u91CF",
    "@param {number} params.options.count \u751F\u6210\u56FE\u7247\u6570\u91CF",
    "@param {string|undefined} params.options.background transparent \u8868\u793A\u900F\u660E\u80CC\u666F"
  ],
  video: [
    "@param {string} params.options.mode frames \u9996\u5C3E\u5E27\uFF1Breference \u591A\u7D20\u6750\u53C2\u8003",
    "@param {string} params.options.seconds \u89C6\u9891\u65F6\u957F\uFF0C\u5355\u4F4D\u79D2",
    "@param {string|null} params.options.size \u89C6\u9891\u50CF\u7D20\u5C3A\u5BF8\uFF1B\u81EA\u52A8\u65F6\u4E3A null",
    "@param {string} params.options.resolution \u89C6\u9891\u5206\u8FA8\u7387\uFF0C\u5982 720p\u30011080p",
    "@param {string} params.options.ratio \u89C6\u9891\u6BD4\u4F8B\uFF0C\u5982 16:9",
    "@param {boolean} params.options.generateAudio \u662F\u5426\u751F\u6210\u97F3\u9891",
    "@param {boolean} params.options.watermark \u662F\u5426\u6DFB\u52A0\u6C34\u5370"
  ],
  text: [
    "@param {object|undefined} params.tools \u804A\u5929\u4F7F\u7528\u7684\u753B\u5E03\u5DE5\u5177\uFF1B\u5B58\u5728\u65F6 messages \u4F7F\u7528 AI SDK ModelMessage \u683C\u5F0F",
    "@param {function(string, object=):Promise<object>} params.utils.runTextAgent \u4F7F\u7528 responses / chat-completions / anthropic / gemini \u534F\u8BAE\u8FD4\u56DE {text,messages}\uFF0C\u4FDD\u7559\u5DE5\u5177\u8C03\u7528\u4E0A\u4E0B\u6587\uFF1B\u7B2C\u4E8C\u4E2A\u53C2\u6570\u63D0\u4F9B\u534F\u8BAE\u4E13\u5C5E providerOptions \u548C maxOutputTokens"
  ],
  audio: [
    "@param {string} params.options.voice \u97F3\u8272",
    "@param {string} params.options.format \u97F3\u9891\u683C\u5F0F",
    "@param {string} params.options.speed \u8BED\u901F",
    "@param {string} params.options.instructions \u6717\u8BFB\u98CE\u683C\u8981\u6C42"
  ]
};
var results = {
  image: "@returns {Promise<Array<string|{url:string}|{b64_json:string}>>} \u56FE\u7247 URL / data URL \u6570\u7EC4\uFF0C\u6216\u5305\u542B url / b64_json \u7684\u5BF9\u8C61\u6570\u7EC4",
  video: "@returns {Promise<object|string|Blob>} \u521B\u5EFA\u8FD4\u56DE {id}\uFF1B\u67E5\u8BE2\u8FD4\u56DE {status:'pending'|'failed'} \u6216 {status:'completed',result:{url}}\uFF1B\u540C\u6B65\u5B8C\u6210\u4E5F\u53EF\u8FD4\u56DE URL / Blob",
  text: "@returns {Promise<string|{text:string,messages:Array<object>}>} \u666E\u901A\u6587\u672C\u8FD4\u56DE\u5B57\u7B26\u4E32\uFF1B\u5DE5\u5177\u6A21\u5F0F\u8FD4\u56DE runTextAgent \u7ED3\u679C",
  audio: "@returns {Promise<Blob|string|object>} \u97F3\u9891 Blob\u3001URL\u3001data URL\u3001Base64 \u6216 {url} / {b64_json}"
};
var destructuring = {
  image: `const { model, prompt, images, options, utils } = params;
const {
    size,
    ratio,
    resolution,
    quality,
    count,
    background,
} = options;`,
  video: `const {
    model,
    prompt,
    images,
    videos,
    audios,
    taskId,
    options,
    utils,
} = params;
const {
    mode,
    seconds,
    size,
    resolution,
    ratio,
    generateAudio,
    watermark,
} = options;`,
  text: `const {
    model,
    messages,
    systemPrompt,
    reasoningEffort,
    utils,
} = params;`,
  audio: `const { model, prompt, options, utils } = params;
const {
    voice,
    format,
    speed,
    instructions,
} = options;`
};
function createCallScriptSource(capability, body = `${destructuring[capability]}

// \u5728\u8FD9\u91CC\u8C03\u7528\u670D\u52A1\u5E76 return \u7ED3\u679C\uFF1B\u5DE5\u5177\u65B9\u6CD5\u901A\u8FC7 utils.xxx \u4F7F\u7528\u3002
throw new Error("SCRIPT_NOT_IMPLEMENTED");`) {
  const lines = [
    "\u7531\u5E94\u7528\u8C03\u7528 main(params)\uFF0C\u65E0\u9700\u624B\u52A8\u8C03\u7528\uFF1B\u6309\u9700\u4ECE params \u89E3\u6784\uFF0C\u65B0\u589E\u53C2\u6570\u4E0D\u5F71\u54CD\u73B0\u6709\u5199\u6CD5\u3002",
    "\u8BF7\u6C42\u914D\u7F6E\u548C\u8BF7\u6C42\u4F53\u6309\u5B57\u6BB5\u6362\u884C\uFF0C\u5D4C\u5957\u5BF9\u8C61\u5206\u5C42\u7F29\u8FDB\uFF1B\u957F\u6761\u4EF6\u3001\u5FAA\u73AF\u53CA\u94FE\u5F0F\u5904\u7406\u5206\u884C\u4E66\u5199\u3002",
    "@param {object} params \u672C\u6B21\u8C03\u7528\u7684\u5168\u90E8\u53C2\u6570",
    "@param {'image'|'video'|'text'|'audio'} params.capability \u5F53\u524D\u7528\u9014",
    "@param {string} params.model \u6A21\u578B\u540D\u79F0\uFF0C\u4E0D\u542B\u6E20\u9053\u524D\u7F00",
    "@param {string} params.baseUrl \u6E20\u9053\u670D\u52A1\u5730\u5740",
    "@param {string} params.apiKey \u6E20\u9053\u5BC6\u94A5\uFF0C\u52FF\u5199\u6B7B\u5728\u6E90\u7801\u4E2D",
    "@param {string} params.prompt \u672C\u6B21\u63D0\u793A\u8BCD\uFF1B\u751F\u56FE\u65F6\u5DF2\u5305\u542B\u7CFB\u7EDF\u63D0\u793A\u8BCD",
    "@param {string} params.systemPrompt \u539F\u59CB\u7CFB\u7EDF\u63D0\u793A\u8BCD",
    "@param {string} params.reasoningEffort \u6587\u672C\u601D\u8003\u7A0B\u5EA6\uFF0Cauto \u8868\u793A\u81EA\u52A8",
    "@param {string[]} params.images \u53C2\u8003\u56FE\u7247\u539F\u59CB\u94FE\u63A5\uFF08http / blob / data URL\uFF09\uFF0C\u6309\u8F93\u5165\u987A\u5E8F\u6392\u5217",
    "@param {string[]} params.videos \u53C2\u8003\u89C6\u9891\u539F\u59CB\u94FE\u63A5\uFF08http / blob / data URL\uFF09\uFF0C\u6309\u8F93\u5165\u987A\u5E8F\u6392\u5217",
    "@param {string[]} params.audios \u53C2\u8003\u97F3\u9891\u539F\u59CB\u94FE\u63A5\uFF08http / blob / data URL\uFF09\uFF0C\u6309\u8F93\u5165\u987A\u5E8F\u6392\u5217",
    "\u7D20\u6750\u4E0D\u9884\u5148\u4E0B\u8F7D\u6216\u8F6C\u6362\uFF1B\u9700\u8981\u6587\u4EF6\u6216 Base64 \u65F6\u7531\u811A\u672C\u8C03\u7528 utils.toBlob / utils.toDataUrl\u3002",
    "@param {Array<{role:string,content:string|Array<object>}>} params.messages \u6587\u672C\u5BF9\u8BDD\u6D88\u606F\uFF0C\u542B\u7CFB\u7EDF\u6D88\u606F",
    "@param {string|undefined} params.taskId \u89C6\u9891\u521B\u5EFA\u65F6\u672A\u8BBE\u7F6E\uFF1B\u67E5\u8BE2\u65F6\u4E3A\u521B\u5EFA\u8FD4\u56DE\u7684 id",
    "@param {AbortSignal|undefined} params.signal \u53D6\u6D88\u4FE1\u53F7\uFF1Butils \u4E2D\u7684\u8BF7\u6C42\u81EA\u52A8\u643A\u5E26",
    "@param {object} params.options \u5F53\u524D\u7528\u9014\u7684\u751F\u6210\u8BBE\u7F6E\uFF1B\u89C6\u9891\u4EFB\u52A1\u67E5\u8BE2\u65F6\u4E3A\u7A7A",
    ...optionDocs[capability],
    "@param {object} params.utils \u8F85\u52A9\u65B9\u6CD5\uFF0C\u6240\u6709\u8BF7\u6C42\u81EA\u52A8\u4F7F\u7528\u6E20\u9053\u4EE3\u7406\u4E0E\u53D6\u6D88\u4FE1\u53F7",
    "@param {object} params.utils.http \u81EA\u52A8\u4F7F\u7528\u6E20\u9053\u5BC6\u94A5\u7684\u8BF7\u6C42\u65B9\u6CD5",
    "@param {function(string, object=, object=):Promise<unknown>} params.utils.http.post post(path, body, {headers,params,responseType})\uFF0C\u81EA\u52A8 Bearer \u9274\u6743\uFF0C\u76F8\u5BF9\u8DEF\u5F84\u63A5 /v1",
    "@param {function(string, object=):Promise<unknown>} params.utils.http.get get(path, {headers,params,responseType})\uFF0C\u81EA\u52A8 Bearer \u9274\u6743\uFF0C\u76F8\u5BF9\u8DEF\u5F84\u63A5 /v1",
    "@param {function(string):string} params.utils.http.url url(path)\uFF0C\u751F\u6210\u5E26 /v1 \u7684\u8BF7\u6C42\u5730\u5740",
    "@param {function(object):Promise<unknown>} params.utils.request request({method,url,headers,data,params,responseType,timeout})\uFF0C\u81EA\u884C\u8BBE\u7F6E\u9274\u6743\uFF1B\u76F8\u5BF9\u5730\u5740\u4E0D\u52A0 /v1",
    "@param {function(object, function):Promise<void>} params.utils.stream stream({url,headers,data}, onEvent)\uFF0C\u9010\u4E2A\u8BFB\u53D6 SSE / JSON \u4E8B\u4EF6\uFF0C\u81EA\u884C\u8BBE\u7F6E\u9274\u6743",
    "@param {(function(string):void)|undefined} params.utils.onDelta \u6587\u672C\u7528\u9014\u4F7F\u7528\uFF1B\u4F20\u622A\u81F3\u76EE\u524D\u7684\u5B8C\u6574\u6587\u672C",
    "@param {function(function, function, object=):Promise<unknown>} params.utils.poll poll(request, extract, {intervalMs,timeoutMs})\uFF0Cextract \u8FD4\u56DE null / undefined / false \u65F6\u7EE7\u7EED\uFF1B\u9ED8\u8BA4\u95F4\u9694 2500ms\u3001\u8D85\u65F6 300000ms",
    "@param {function(number):Promise<void>} params.utils.sleep sleep(ms)\uFF0C\u53EF\u53D6\u6D88\u7684\u7B49\u5F85",
    "@param {function(string|Blob):Promise<Blob>} params.utils.toBlob \u5C06 URL / data URL / File \u8F6C\u6210 Blob",
    "@param {function(string|Blob):Promise<string>} params.utils.toDataUrl \u5C06 URL / Blob / File \u8F6C\u6210 data URL",
    "@param {function(string|Blob):Promise<string>} params.utils.toPublicUrl \u5DF2\u6709\u516C\u7F51 URL \u539F\u6837\u8FD4\u56DE\uFF1B\u5176\u4ED6\u7D20\u6750\u4E0A\u4F20\u81F3\u8BBE\u7F6E\u4E2D\u7684 S3 \u517C\u5BB9\u5BF9\u8C61\u5B58\u50A8\uFF0C\u8FD4\u56DE\u516C\u5F00\u94FE\u63A5\uFF1B\u672A\u914D\u7F6E\u65F6\u63D0\u793A\u8865\u5168\u8BBE\u7F6E",
    "@param {function(string):Promise<string[]>} params.utils.markdownImages \u63D0\u53D6 Markdown \u4E2D\u7684\u56FE\u7247\u94FE\u63A5\uFF08\u542B\u5F15\u7528\u5F0F\u56FE\u7247\uFF09",
    "@param {function(string):Promise<string[]>} params.utils.markdownLinks \u63D0\u53D6 Markdown \u4E2D\u7684\u666E\u901A\u94FE\u63A5\uFF08\u542B\u5F15\u7528\u5F0F\u94FE\u63A5\u4E0E\u81EA\u52A8\u94FE\u63A5\uFF09",
    results[capability]
  ];
  return ["/**", ...lines.map((line) => ` * ${line}`), " */", "async function main(params) {", ...body.split("\n").map((line) => line ? `    ${line}` : ""), "}"].join("\n");
}

// ../../packages/model-runtime/src/call-scripts/yingchang-image.ts
var yingchangImage = {
  id: "yingchang-qwen-image",
  name: "\u6620\u573A Qwen Image",
  capability: "image",
  description: "\u6587\u751F\u56FE\u4E0E\u591A\u53C2\u8003\u56FE\u7F16\u8F91",
  source: createCallScriptSource("image", String.raw`const { prompt, images, options, apiKey, utils } = params;
const size = options.size && options.size !== "auto" ? options.size : "1024x1024";
const [w, h] = size.split("x").map(Number);
const scale = Math.min(1, Math.sqrt((images.length ? 2000000 : 1048576) / (w*h)));
const target = [w,h].map(n => Math.max(64, Math.floor(n*scale/32)*32)).join("x");
const refs = await Promise.all(images.map(image => utils.toDataUrl(image)));
const data = await utils.request({ method: "post", url: utils.http.url(refs.length ? "/images/edits" : "/images/generations"),
    headers: { Authorization: "Bearer " + apiKey }, timeout: 600000,
    data: { prompt, size: target, n: Number(options.count || 1), num_inference_steps: 40, response_format: "b64_json", ...(refs.length ? { images: refs } : {}) } });
return data.data.map(item => "data:image/png;base64," + item.b64_json);`)
};

// ../../packages/model-runtime/src/call-scripts/openai.ts
var openaiScripts = [
  {
    id: "openai-image",
    name: "Images \u534F\u8BAE\u751F\u56FE",
    description: "\u751F\u56FE\uFF1APOST /v1/images/generations\n\u7F16\u8F91\uFF1APOST /v1/images/edits",
    logo: "/icons/openai.svg",
    invertInDark: true,
    capability: "image",
    source: createCallScriptSource("image", String.raw`const { model, prompt, images, apiKey, options, utils } = params;
// 图片生成与编辑；参考图存在时使用编辑请求。
const { size, count } = options;
const quality = ["low", "medium", "high", "xhigh", "max"].includes(options.quality) ? options.quality : undefined;
const background = options.background === "transparent" ? "transparent" : undefined;
// 沿用此调用方式原有的尺寸约束，其他脚本自行决定支持的尺寸。
if (size) {
    const [width, height] = size.split("x").map(Number);
    if (
        !Number.isInteger(width) ||
        !Number.isInteger(height) ||
        width <= 0 ||
        height <= 0 ||
        width % 16 ||
        height % 16 ||
        Math.max(width, height) > 3840 ||
        Math.max(width, height) / Math.min(width, height) > 3 ||
        width * height < 655360 ||
        width * height > 8294400
    ) {
        throw new Error("unsupported image size");
    }
}
const fields = {
    model,
    prompt,
    n: count,
    output_format: "png",
};
if (size) {
    fields.size = size;
}
if (quality) {
    fields.quality = quality;
}
if (background) {
    fields.background = background;
}
if (!model.includes("gpt-image")) {
    fields.response_format = "b64_json";
}
let data;
if (images.length) {
    const form = new FormData();
    for (const [key, value] of Object.entries(fields)) {
        form.set(key, String(value));
    }
    const field = images.length > 1 ? "image[]" : "image";
    for (const image of images) {
        form.append(field, await utils.toBlob(image), "ref.png");
    }
    data = await utils.request({
        method: "post",
        url: utils.http.url("/images/edits"),
        headers: { Authorization: "Bearer " + apiKey },
        data: form,
        timeout: 600000,
    });
} else {
    data = await utils.request({
        method: "post",
        url: utils.http.url("/images/generations"),
        headers: { Authorization: "Bearer " + apiKey },
        data: fields,
        timeout: 600000,
    });
}
if (data.error || (data.code !== undefined && data.code !== 0)) {
    const detail = typeof data.error === "string" ? data.error : data.error?.message || data.message;
    throw new Error(detail ? "image request failed: " + detail : "image request failed");
}
return data.data || data.images || data.results;`)
  },
  {
    id: "openai-text",
    name: "Responses \u534F\u8BAE\u6587\u672C",
    description: "POST /v1/responses",
    logo: "/icons/openai.svg",
    invertInDark: true,
    capability: "text",
    source: createCallScriptSource("text", String.raw`if (params.tools) {
    const reasoningModel = params.reasoningEffort !== "auto";
    return params.utils.runTextAgent("responses", {
        providerOptions: {
            openai: {
                store: false,
                // 只有用户明确选择思考层级时才按推理模型发送 reasoning，避免不支持的网关直接拒绝请求。
                ...(reasoningModel ? { forceReasoning: true, systemMessageMode: "system", reasoningEffort: params.reasoningEffort, reasoningSummary: "detailed" } : {}),
            },
        },
    });
}

const { model, messages, apiKey, reasoningEffort, utils } = params;
// Responses 流式文本；onDelta 接收截至目前的完整文本。
const input = messages.map(({ role, content }) => ({
    role,
    content: Array.isArray(content)
        ? content.map((part) =>
              part.type === "text"
                  ? {
                        type: "input_text",
                        text: part.text,
                    }
                  : {
                        type: "input_image",
                        image_url: part.image_url.url,
                    },
          )
        : content,
}));
let text = "";
await utils.stream(
    {
        url: utils.http.url("/responses"),
        headers: { Authorization: "Bearer " + apiKey },
        data: {
            model,
            input,
            stream: true,
            ...(reasoningEffort === "auto" ? {} : { reasoning: { effort: reasoningEffort } }),
        },
    },
    (event) => {
        if (
            event.error ||
            event.type === "error" ||
            event.type === "response.failed" ||
            event.type === "response.incomplete"
        ) {
            throw new Error("text request failed");
        }
        if (event.type === "response.output_text.delta") {
            text += event.delta;
        }
        if (!text && event.type === "response.output_text.done") {
            text = event.text;
        }
        const response = event.response || event;
        if (response.error) {
            throw new Error("text request failed");
        }
        if (!text && response.output) {
            text = response.output
                .flatMap((item) => (item.type === "message" ? item.content : []))
                .filter((part) => part.type === "output_text")
                .map((part) => part.text)
                .join("");
        }
        if (text) {
            utils.onDelta(text);
        }
    },
);
return text;`)
  },
  {
    id: "openai-video",
    name: "Videos \u534F\u8BAE\u89C6\u9891",
    description: "POST /v1/videos\n\u6587\u751F / \u5355\u5F20\u53C2\u8003\u56FE\uFF1B\u67E5\u8BE2\u4E0E\u4E0B\u8F7D\uFF1A/{id}\u3001/{id}/content\u3002",
    logo: "/icons/openai.svg",
    invertInDark: true,
    capability: "video",
    source: createCallScriptSource("video", String.raw`const { model, prompt, images, videos, audios, taskId, options, utils } = params;
// taskId 为空时创建任务；有值时查询一次，应用负责持续查询与恢复。
function unwrap(payload) {
    if (taskId && (payload.status === "failed" || payload.status === "cancelled")) {
        return payload;
    }
    if (
        payload.error ||
        (payload.code !== undefined && payload.code !== 0 && payload.code !== "0")
    ) {
        throw new Error("video request failed");
    }
    return payload.code !== undefined ? payload.data : payload;
}
if (taskId) {
    const state = unwrap(await utils.http.get("/videos/" + encodeURIComponent(taskId)));
    if (state.status === "failed" || state.status === "cancelled") {
        return { status: "failed" };
    }
    const url =
        state.video_url ||
        state.result_url ||
        state.url ||
        state.content?.video_url ||
        state.content?.url;
    if (url) {
        return {
            status: "completed",
            result: { url },
        };
    }
    if (state.status === "completed") {
        return {
            status: "completed",
            result: await utils.http.get("/videos/" + encodeURIComponent(taskId) + "/content", {
                responseType: "blob",
            }),
        };
    }
    return { status: "pending" };
}
// 标准 Videos 仅上传一个 input_reference 文件；多素材请选对应协议。
if (images.length > 1 || videos.length || audios.length) {
    throw new Error("SCRIPT_VIDEO_REFERENCES_UNSUPPORTED");
}
const form = new FormData();
form.set("model", model);
form.set("prompt", prompt);
form.set("seconds", options.seconds);
if (options.size) {
    form.set("size", options.size);
}
if (images.length) {
    form.append("input_reference", await utils.toBlob(images[0]), "reference.png");
}
const created = unwrap(await utils.http.post("/videos", form));
return { id: created.id };`)
  },
  {
    id: "openai-multimodal-video",
    name: "Videos \u6269\u5C55\u534F\u8BAE\u89C6\u9891",
    description: "POST /v1/videos\n\u9700\u652F\u6301 first_frame\u3001image[]\u3001video[]\u3001audio[] \u6269\u5C55\u5B57\u6BB5\u3002",
    logo: "/icons/openai.svg",
    invertInDark: true,
    capability: "video",
    source: createCallScriptSource("video", String.raw`const { model, prompt, images, videos, audios, taskId, options, utils } = params;
// taskId 为空时创建任务；有值时查询一次，应用负责持续查询与恢复。
function unwrap(payload) {
    if (taskId && (payload.status === "failed" || payload.status === "cancelled")) {
        return payload;
    }
    if (
        payload.error ||
        (payload.code !== undefined && payload.code !== 0 && payload.code !== "0")
    ) {
        throw new Error("video request failed");
    }
    return payload.code !== undefined ? payload.data : payload;
}
if (taskId) {
    const state = unwrap(await utils.http.get("/videos/" + encodeURIComponent(taskId)));
    if (state.status === "failed" || state.status === "cancelled") {
        return { status: "failed" };
    }
    const url =
        state.video_url ||
        state.result_url ||
        state.url ||
        state.content?.video_url ||
        state.content?.url;
    if (url) {
        return {
            status: "completed",
            result: { url },
        };
    }
    if (state.status === "completed") {
        return {
            status: "completed",
            result: await utils.http.get("/videos/" + encodeURIComponent(taskId) + "/content", {
                responseType: "blob",
            }),
        };
    }
    return { status: "pending" };
}
const { seconds, size, resolution, ratio, generateAudio, watermark, mode } = options;
const form = new FormData();
for (const [key, value] of Object.entries({
    model,
    prompt,
    seconds,
    size: size || "1280x720",
    resolution_name: resolution,
    generate_audio: generateAudio,
    watermark,
    mode,
})) {
    form.set(key, String(value));
}
if (ratio && ratio !== "auto") {
    form.set("ratio", ratio);
}
for (let i = 0; i < images.length; i++) {
    const blob = await utils.toBlob(images[i]);
    const field = mode === "frames" ? (i === 0 ? "first_frame" : "last_frame") : "image[]";
    form.append(field, blob, "ref.png");
    form.append("images", blob, "ref.png");
}
for (const url of videos) {
    form.append("video[]", await utils.toBlob(url), "ref.mp4");
}
for (const url of audios) {
    form.append("audio[]", await utils.toBlob(url), "ref.mp3");
}
const created = unwrap(await utils.http.post("/videos", form));
return { id: created.id };`)
  },
  {
    id: "openai-audio",
    name: "Speech \u534F\u8BAE\u97F3\u9891",
    description: "POST /v1/audio/speech",
    logo: "/icons/openai.svg",
    invertInDark: true,
    capability: "audio",
    source: createCallScriptSource("audio", String.raw`const { model, prompt, options, utils } = params;
const { instructions } = options;
const voices = ["alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer", "verse", "marin", "cedar"];
const formats = ["mp3", "wav", "opus", "aac", "flac", "pcm"];
const voice = voices.includes(options.voice) ? options.voice : "alloy";
const format = formats.includes(options.format) ? options.format : "mp3";
const value = Number(options.speed);
const speed = Number.isFinite(value) ? Math.max(0.25, Math.min(4, Number(value.toFixed(2)))) : 1;
return await utils.http.post(
    "/audio/speech",
    {
        model,
        input: prompt,
        voice,
        response_format: format,
        speed: Number(speed),
        ...(instructions ? { instructions } : {}),
    },
    { responseType: "blob" },
);`)
  },
  {
    id: "openai-chat-image",
    name: "Chat Completions \u534F\u8BAE\u751F\u56FE",
    description: "POST /v1/chat/completions\n\u9700\u652F\u6301\u804A\u5929\u751F\u56FE\u3002",
    logo: "/icons/openai.svg",
    invertInDark: true,
    capability: "image",
    source: createCallScriptSource("image", String.raw`const { model, prompt, images, apiKey, options, utils } = params;
const content = [
    {
        type: "text",
        text: prompt,
    },
    ...(await Promise.all(
        images.map(async (url) => ({
            type: "image_url",
            image_url: { url: url.startsWith("blob:") ? await utils.toDataUrl(url) : url },
        })),
    )),
];
// image_config 是兼容服务的扩展字段，比例和分辨率由服务支持情况决定。
const imageConfig = {
    ...(options.ratio ? { aspect_ratio: options.ratio } : {}),
    ...(options.resolution ? { image_size: options.resolution } : {}),
};
const results = await Promise.all(
    Array.from({ length: options.count }, async () => {
        const response = await utils.request({
            method: "post",
            url: utils.http.url("/chat/completions"),
            headers: { Authorization: "Bearer " + apiKey },
            timeout: 600000,
            data: {
                model,
                messages: [
                    {
                        role: "user",
                        content,
                    },
                ],
                modalities: ["text", "image"],
                stream: false,
                ...(Object.keys(imageConfig).length ? { image_config: imageConfig } : {}),
            },
        });
        if (response.error) {
            throw new Error("image request failed");
        }
        const urls = [];
        for (const choice of response.choices) {
            if (
                choice.finish_reason === "length" ||
                choice.finish_reason === "content_filter" ||
                choice.message.refusal
            ) {
                throw new Error("image request failed");
            }
            const message = choice.message;
            const parts =
                typeof message.content === "string"
                    ? [
                          {
                              type: "text",
                              text: message.content,
                          },
                      ]
                    : message.content || [];
            for (const part of [...(message.images || []), ...parts]) {
                if (part.type === "image_url") {
                    urls.push(part.image_url.url);
                }
                if (part.type === "text") {
                    urls.push(...(await utils.markdownImages(part.text)));
                }
            }
        }
        if (!urls.length) {
            throw new Error("image request failed");
        }
        return [...new Set(urls)];
    }),
);
return results.flat();`)
  },
  {
    id: "openai-responses-image",
    name: "Responses \u534F\u8BAE\u751F\u56FE",
    description: "POST /v1/responses\n\u9700\u652F\u6301 image_generation \u5DE5\u5177\u3002",
    logo: "/icons/openai.svg",
    invertInDark: true,
    capability: "image",
    source: createCallScriptSource("image", String.raw`const { model, prompt, images, apiKey, options, utils } = params;
const { size, count } = options;
const quality = ["low", "medium", "high", "xhigh", "max"].includes(options.quality) ? options.quality : undefined;
const background = options.background === "transparent" ? "transparent" : undefined;
const content = [
    {
        type: "input_text",
        text: prompt,
    },
    ...(await Promise.all(
        images.map(async (url) => ({
            type: "input_image",
            image_url: url.startsWith("blob:") ? await utils.toDataUrl(url) : url,
        })),
    )),
];
// model 使用渠道中配置的主模型；图片由 image_generation 工具生成。
const tool = {
    type: "image_generation",
    output_format: "png",
    ...(size ? { size } : {}),
    ...(quality ? { quality } : {}),
    ...(background ? { background } : {}),
};
const results = await Promise.all(
    Array.from({ length: count }, async () => {
        const response = await utils.request({
            method: "post",
            url: utils.http.url("/responses"),
            headers: { Authorization: "Bearer " + apiKey },
            timeout: 600000,
            data: {
                model,
                input: [
                    {
                        role: "user",
                        content,
                    },
                ],
                tools: [tool],
                tool_choice: { type: "image_generation" },
                stream: false,
            },
        });
        if (response.error || response.status !== "completed") {
            throw new Error("image request failed");
        }
        const outputs = response.output.filter((item) => item.type === "image_generation_call");
        if (
            !outputs.length ||
            outputs.some((item) => item.status !== "completed" || !item.result)
        ) {
            throw new Error("image request failed");
        }
        return outputs.map((item) => "data:image/png;base64," + item.result);
    }),
);
return results.flat();`)
  },
  {
    id: "openai-chat-text",
    name: "Chat Completions \u534F\u8BAE\u6587\u672C",
    description: "POST /v1/chat/completions",
    logo: "/icons/openai.svg",
    invertInDark: true,
    capability: "text",
    source: createCallScriptSource("text", String.raw`if (params.tools) {
    return params.utils.runTextAgent("chat-completions", {
        providerOptions: {
            openai: {
                store: false,
                ...(params.reasoningEffort !== "auto" ? { reasoningEffort: params.reasoningEffort } : {}),
            },
        },
    });
}

const { model, messages, apiKey, reasoningEffort, utils } = params;
const input = await Promise.all(
    messages.map(async (message) => ({
        ...message,
        content: Array.isArray(message.content)
            ? await Promise.all(
                  message.content.map(async (part) =>
                      part.type === "image_url" && part.image_url.url.startsWith("blob:")
                          ? {
                                ...part,
                                image_url: {
                                    ...part.image_url,
                                    url: await utils.toDataUrl(part.image_url.url),
                                },
                            }
                          : part,
                  ),
              )
            : message.content,
    })),
);
let text = "";
let completed = false;
await utils.stream(
    {
        url: utils.http.url("/chat/completions"),
        headers: { Authorization: "Bearer " + apiKey },
        data: {
            model,
            messages: input,
            stream: true,
            ...(reasoningEffort === "auto" ? {} : { reasoning_effort: reasoningEffort }),
        },
    },
    (event) => {
        if (event.error) {
            throw new Error("text request failed");
        }
        const choice = event.choices?.[0];
        if (!choice) {
            return;
        }
        if (choice.finish_reason === "length") {
            throw new Error("SCRIPT_TEXT_INCOMPLETE");
        }
        if (
            choice.finish_reason === "content_filter" ||
            choice.message?.refusal ||
            choice.delta?.refusal
        ) {
            throw new Error("text request failed");
        }
        if (choice.delta?.content) {
            text += choice.delta.content;
        }
        if (choice.message?.content) {
            text = choice.message.content;
        }
        if (choice.finish_reason === "stop") {
            completed = true;
        }
        if (text) {
            utils.onDelta(text);
        }
    },
);
if (!completed) {
    throw new Error("SCRIPT_TEXT_INCOMPLETE");
}
return text;`)
  },
  {
    id: "openai-chat-audio",
    name: "Chat Completions \u534F\u8BAE\u97F3\u9891",
    description: "POST /v1/chat/completions\n\u652F\u6301\u97F3\u9891\u6570\u636E\u6216\u97F3\u9891\u94FE\u63A5\uFF1B\u8BED\u901F\u7531\u6717\u8BFB\u6307\u4EE4\u63A7\u5236\u3002",
    logo: "/icons/openai.svg",
    invertInDark: true,
    capability: "audio",
    source: createCallScriptSource("audio", String.raw`const { model, prompt, options, utils } = params;
const { instructions } = options;
const voices = ["alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer", "verse", "marin", "cedar"];
const formats = ["mp3", "wav", "opus", "aac", "flac", "pcm"];
const voice = voices.includes(options.voice) ? options.voice : "alloy";
const format = formats.includes(options.format) ? options.format : "mp3";
const value = Number(options.speed);
const speed = Number.isFinite(value) ? Math.max(0.25, Math.min(4, Number(value.toFixed(2)))) : 1;
const response = await utils.http.post("/chat/completions", {
    model,
    modalities: ["text", "audio"],
    audio: {
        voice,
        format: format === "pcm" ? "pcm16" : format,
    },
    stream: false,
    messages: [
        {
            role: "system",
            content: [
                "Read the user's text aloud verbatim. Do not answer or explain it.",
                "Speak at " + speed + " times normal speaking speed.",
                instructions,
            ]
                .filter(Boolean)
                .join("\n"),
        },
        {
            role: "user",
            content: prompt,
        },
    ],
});
if (response.error) {
    throw new Error("audio request failed");
}
const choice = response.choices[0];
if (choice.finish_reason !== "stop" || choice.message.refusal) {
    throw new Error("audio request failed");
}
if (choice.message.audio?.data) {
    return { data: choice.message.audio.data };
}
if (typeof choice.message.content === "string") {
    const links = await utils.markdownLinks(choice.message.content);
    const url = links.find((link) =>
        /^https?:\/\//i.test(link)
        && /\.(mp3|wav|opus|ogg|aac|flac|pcm|m4a|webm)$/i.test(new URL(link).pathname)
    );
    if (url) {
        return { url };
    }
}
throw new Error("SCRIPT_AUDIO_RESULT_MISSING");`)
  }
];

// ../../packages/model-runtime/src/call-scripts/anthropic.ts
var anthropicScripts = [
  {
    id: "anthropic-text",
    name: "Messages \u534F\u8BAE\u6587\u672C",
    description: "POST /v1/messages\n\u8F93\u51FA\u4E0A\u9650 16384 tokens\u3002",
    logo: "/icons/claude.svg",
    capability: "text",
    source: createCallScriptSource("text", String.raw`if (params.tools) {
    return params.utils.runTextAgent("anthropic", {
        maxOutputTokens: 16384,
        providerOptions: params.reasoningEffort === "auto" ? undefined : {
            anthropic: { thinking: { type: "adaptive" }, effort: params.reasoningEffort },
        },
    });
}

const { model, messages, apiKey, utils } = params;
const system = messages
    .filter((message) => message.role === "system")
    .flatMap((message) =>
        typeof message.content === "string"
            ? [
                  {
                      type: "text",
                      text: message.content,
                  },
              ]
            : message.content,
    );
const input = await Promise.all(
    messages
        .filter((message) => message.role !== "system")
        .map(async ({ role, content }) => ({
            role,
            content:
                typeof content === "string"
                    ? content
                    : await Promise.all(
                          content.map(async (part) => {
                              if (part.type === "text") {
                                  return part;
                              }
                              const url = part.image_url.url;
                              if (url.startsWith("https:") || url.startsWith("http:")) {
                                  return {
                                      type: "image",
                                      source: {
                                          type: "url",
                                          url,
                                      },
                                  };
                              }
                              const dataUrl = await utils.toDataUrl(url);
                              const [metadata, data] = dataUrl.split(",");
                              return {
                                  type: "image",
                                  source: {
                                      type: "base64",
                                      media_type: metadata.slice(5, metadata.indexOf(";")),
                                      data,
                                  },
                              };
                          }),
                      ),
        })),
);
let text = "";
let completed = false;
await utils.stream(
    {
        url: utils.http.url("/messages"),
        headers: {
            "x-api-key": apiKey,
            "anthropic-version": "2023-06-01",
            "anthropic-dangerous-direct-browser-access": "true",
        },
        data: {
            model,
            messages: input,
            ...(system.length ? { system } : {}),
            max_tokens: 16384,
            stream: true,
        },
    },
    (event) => {
        if (event.type === "error" || event.error) {
            throw new Error("text request failed");
        }
        const stopReason =
            event.type === "message_delta" ? event.delta.stop_reason : event.stop_reason;
        if (stopReason === "max_tokens" || stopReason === "model_context_window_exceeded") {
            throw new Error("SCRIPT_TEXT_INCOMPLETE");
        }
        if (stopReason && stopReason !== "end_turn" && stopReason !== "stop_sequence") {
            throw new Error("text request failed");
        }
        if (event.type === "content_block_start" && event.content_block.type === "text") {
            text += event.content_block.text;
        }
        if (event.type === "content_block_delta" && event.delta.type === "text_delta") {
            text += event.delta.text;
        }
        if (event.type === "message") {
            text = event.content
                .filter((part) => part.type === "text")
                .map((part) => part.text)
                .join("");
        }
        if (event.type === "message_stop" || (event.type === "message" && stopReason)) {
            completed = true;
        }
        if (text) {
            utils.onDelta(text);
        }
    },
);
if (!completed) {
    throw new Error("SCRIPT_TEXT_INCOMPLETE");
}
return text;`)
  }
];

// ../../packages/model-runtime/src/call-scripts/gemini.ts
var geminiScripts = [
  {
    id: "gemini-image",
    name: "Gemini \u534F\u8BAE\u751F\u56FE",
    description: "POST /v1beta/models/{model}:generateContent",
    logo: "/icons/gemini.svg",
    capability: "image",
    source: createCallScriptSource("image", String.raw`const { model, prompt, images, baseUrl, apiKey, options, utils } = params;
const root = baseUrl.replace(/\/+$/, "").replace(/\/v1(?:beta)?$/, "") + "/v1beta";
const parts = [
    { text: prompt },
    ...(await Promise.all(
        images.map(async (image) => {
            const [header, data] = (await utils.toDataUrl(image)).split(",");
            return {
                inlineData: {
                    mimeType: header.slice(5, -7),
                    data,
                },
            };
        }),
    )),
];
const { count, ratio, resolution, size } = options;
const supportedRatios = ["1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1", "4:3", "4:5", "5:4", "8:1", "9:16", "16:9", "21:9"];
let aspectRatio;
if (ratio) {
    const [width, height] = ratio.split(":").map(Number);
    const target = width / height;
    aspectRatio = supportedRatios.reduce((best, item) => {
        const [currentWidth, currentHeight] = item.split(":").map(Number);
        const [bestWidth, bestHeight] = best.split(":").map(Number);
        return Math.abs(currentWidth / currentHeight - target) < Math.abs(bestWidth / bestHeight - target) ? item : best;
    });
}
let imageSize = resolution;
if (!imageSize && size) {
    const edge = Math.max(...size.split("x").map(Number));
    imageSize = edge <= 768 ? "512" : edge <= 1536 ? "1K" : edge <= 3072 ? "2K" : "4K";
}
const results = await Promise.all(
    Array.from({ length: count }, async () => {
        const data = await utils.request({
            method: "post",
            url:
                root +
                "/models/" +
                encodeURIComponent(model.replace(/^models\//, "")) +
                ":generateContent",
            headers: { "x-goog-api-key": apiKey },
            timeout: 600000,
            data: {
                contents: [
                    {
                        role: "user",
                        parts,
                    },
                ],
                generationConfig: {
                    responseModalities: ["TEXT", "IMAGE"],
                    imageConfig: {
                        ...(aspectRatio ? { aspectRatio } : {}),
                        ...(imageSize ? { imageSize: imageSize.toUpperCase() } : {}),
                    },
                },
            },
        });
        if (data.error || data.promptFeedback?.blockReason) {
            throw new Error("image request failed");
        }
        return data.candidates
            .flatMap((candidate) => candidate.content.parts)
            .flatMap((part) => {
                const inline = part.inlineData || part.inline_data;
                if (inline) {
                    return [
                        "data:" +
                            (inline.mimeType || inline.mime_type) +
                            ";base64," +
                            inline.data,
                    ];
                }
                return part.fileData?.fileUri ? [part.fileData.fileUri] : [];
            });
    }),
);
return results.flat();`)
  },
  {
    id: "gemini-text",
    name: "Gemini \u534F\u8BAE\u6587\u672C",
    description: "POST /v1beta/models/{model}:streamGenerateContent?alt=sse",
    logo: "/icons/gemini.svg",
    capability: "text",
    source: createCallScriptSource("text", String.raw`if (params.tools) {
    if (params.reasoningEffort === "xhigh") {
        throw new Error("TEXT_REASONING_UNSUPPORTED");
    }
    return params.utils.runTextAgent("gemini", {
        providerOptions: params.reasoningEffort === "auto" ? undefined : {
            google: { thinkingConfig: { thinkingLevel: params.reasoningEffort } },
        },
    });
}

const { model, messages, baseUrl, apiKey, utils } = params;
const root = baseUrl.replace(/\/+$/, "").replace(/\/v1(?:beta)?$/, "") + "/v1beta";
const systems = messages
    .filter((message) => message.role === "system")
    .map((message) => message.content)
    .join("\n\n");
const contents = messages
    .filter((message) => message.role !== "system")
    .map(({ role, content }) => ({
        role: role === "assistant" ? "model" : "user",
        parts:
            typeof content === "string"
                ? [{ text: content }]
                : content.map((part) => {
                      if (part.type === "text") {
                          return { text: part.text };
                      }
                      const url = part.image_url.url;
                      if (!url.startsWith("data:")) {
                          return {
                              fileData: {
                                  fileUri: url,
                                  mimeType: "image/png",
                              },
                          };
                      }
                      const [header, data] = url.split(",");
                      return {
                          inlineData: {
                              mimeType: header.slice(5, -7),
                              data,
                          },
                      };
                  }),
    }));
let text = "";
await utils.stream(
    {
        url:
            root +
            "/models/" +
            encodeURIComponent(model.replace(/^models\//, "")) +
            ":streamGenerateContent?alt=sse",
        headers: { "x-goog-api-key": apiKey },
        data: {
            contents,
            ...(systems ? { systemInstruction: { parts: [{ text: systems }] } } : {}),
        },
    },
    (event) => {
        if (event.error || event.promptFeedback?.blockReason) {
            throw new Error("text request failed");
        }
        for (const candidate of event.candidates || []) {
            for (const part of candidate.content?.parts || []) {
                if (part.text && !part.thought) {
                    text += part.text;
                }
            }
        }
        if (text) {
            utils.onDelta(text);
        }
    },
);
return text;`)
  },
  {
    id: "gemini-video",
    name: "Gemini \u534F\u8BAE\u89C6\u9891",
    description: "\u521B\u5EFA\uFF1APOST /v1beta/models/{model}:predictLongRunning\n\u67E5\u8BE2\uFF1AGET /v1beta/{taskId}",
    logo: "/icons/gemini.svg",
    capability: "video",
    source: createCallScriptSource("video", String.raw`const { model, prompt, images, videos, audios, baseUrl, apiKey, taskId, options, utils } =
    params;
const root = baseUrl.replace(/\/+$/, "").replace(/\/v1(?:beta)?$/, "") + "/v1beta";
const headers = { "x-goog-api-key": apiKey };
function unwrap(payload) {
    if (payload.code !== undefined && payload.code !== 0 && payload.code !== "0") {
        throw new Error("video request failed");
    }
    return payload.code !== undefined ? payload.data : payload;
}
if (taskId) {
    const state = unwrap(
        await utils.request({
            method: "get",
            url: root + "/" + taskId,
            headers,
        }),
    );
    if (state.error) {
        return { status: "failed" };
    }
    if (!state.done) {
        return { status: "pending" };
    }
    const uri = state.response.generateVideoResponse.generatedSamples[0].video.uri;
    return {
        status: "completed",
        result: await utils.request({
            method: "get",
            url: uri,
            headers,
            responseType: "blob",
        }),
    };
}
async function inline(source) {
    const dataUrl = await utils.toDataUrl(source);
    const [header, data] = dataUrl.split(",");
    return {
        bytesBase64Encoded: data,
        mimeType: header.slice(5, -7),
    };
}
const { mode, ratio, seconds, resolution } = options;
const instance = { prompt };
if (mode === "frames") {
    if (images[0]) {
        instance.image = await inline(images[0]);
    }
    if (images[1]) {
        instance.lastFrame = await inline(images[1]);
    }
} else {
    instance.referenceImages = await Promise.all(
        images.map(async (image) => ({
            image: await inline(image),
            referenceType: "asset",
        })),
    );
}
if (videos[0]) {
    instance.video = await inline(videos[0]);
}
if (audios[0]) {
    instance.audio = await inline(audios[0]);
}
const created = unwrap(
    await utils.request({
        method: "post",
        url:
            root +
            "/models/" +
            encodeURIComponent(model.replace(/^models\//, "")) +
            ":predictLongRunning",
        headers,
        data: {
            instances: [instance],
            parameters: {
                aspectRatio: ratio,
                durationSeconds: Number(seconds),
                resolution,
            },
        },
    }),
);
if (created.error) {
    throw new Error("video request failed");
}
return { id: created.name };`)
  }
];

// ../../packages/model-runtime/src/call-scripts/agnes.ts
var agnesScripts = [
  {
    id: "agnes-image",
    name: "Agnes \u534F\u8BAE\u751F\u56FE",
    description: "\u751F\u56FE / \u53C2\u8003\u56FE\uFF1APOST /v1/images/generations",
    logo: "/icons/agnes.png",
    capability: "image",
    source: createCallScriptSource("image", String.raw`const { model, prompt, images, options, utils } = params;
if (!options.size) {
    throw new Error("SCRIPT_IMAGE_SIZE_REQUIRED");
}
const body = {
    model,
    prompt,
    size: ["1K", "2K", "3K", "4K"].includes(options.resolution)
        ? options.resolution
        : options.size,
    ...(options.ratio ? { ratio: options.ratio } : {}),
    ...(images.length
        ? {
              extra_body: {
                  image: await Promise.all(
                      images.map((image) =>
                          image.startsWith("blob:") ? utils.toDataUrl(image) : image,
                      ),
                  ),
                  response_format: "b64_json",
              },
          }
        : { return_base64: true }),
};
const results = await Promise.all(
    Array.from({ length: options.count }, async () => {
        const result = await utils.http.post("/images/generations", body);
        if (result.error) {
            throw new Error("image request failed");
        }
        return result.data;
    }),
);
return results.flat();`)
  },
  {
    id: "agnes-text",
    name: "Agnes \u534F\u8BAE\u6587\u672C",
    description: "POST /v1/chat/completions",
    logo: "/icons/agnes.png",
    capability: "text",
    source: createCallScriptSource("text", String.raw`if (params.tools) {
    return params.utils.runTextAgent("chat-completions", {
        providerOptions: {
            openai: {
                store: false,
                ...(params.reasoningEffort !== "auto" ? { reasoningEffort: params.reasoningEffort } : {}),
            },
        },
    });
}
const { model, messages, baseUrl, apiKey, utils } = params;
const root = baseUrl.replace(/\/+$/, "").replace(/\/v1$/, "");
let text = "";
await utils.stream(
    {
        url: root + "/v1/chat/completions",
        headers: { Authorization: "Bearer " + apiKey },
        data: {
            model,
            messages,
            stream: true,
        },
    },
    (event) => {
        if (event.error) {
            throw new Error("text request failed");
        }
        const choice = event.choices?.[0];
        if (choice?.delta?.content) {
            text += choice.delta.content;
        }
        if (choice?.message?.content) {
            text = choice.message.content;
        }
        if (text) {
            utils.onDelta(text);
        }
    },
);
return text;`)
  },
  {
    id: "agnes-video",
    name: "Agnes \u534F\u8BAE\u89C6\u9891",
    description: "\u521B\u5EFA\uFF1APOST /v1/videos\n\u67E5\u8BE2\uFF1AGET /agnesapi?video_id={id}&model_name={model}\n\u53C2\u8003\u7D20\u6750\u9700\u516C\u5F00\u94FE\u63A5\u3002",
    logo: "/icons/agnes.png",
    capability: "video",
    source: createCallScriptSource("video", String.raw`const { model, prompt, images: sourceImages, videos: sourceVideos, audios: sourceAudios, baseUrl, apiKey, taskId, options, utils } =
    params;
if (taskId) {
    const root = baseUrl.replace(/\/+$/, "").replace(/\/v1$/, "");
    const state = await utils.request({
        method: "get",
        url: root + "/agnesapi",
        headers: { Authorization: "Bearer " + apiKey },
        params: {
            video_id: taskId,
            model_name: model,
        },
    });
    if (state.status === "completed") {
        return {
            status: "completed",
            result: { url: state.url },
        };
    }
    if (state.status === "failed") {
        return { status: "failed" };
    }
    if (state.status === "queued" || state.status === "in_progress") {
        return { status: "pending" };
    }
    throw new Error("video status unavailable");
}
const images = [];
const videos = [];
const audios = [];
for (const [sources, destination] of [[sourceImages, images], [sourceVideos, videos], [sourceAudios, audios]]) {
    for (const source of sources) {
        destination.push(await utils.toPublicUrl(source));
    }
}
const mode =
    !images.length && !videos.length && !audios.length
        ? "text"
        : videos.length || audios.length || options.mode === "reference"
          ? "reference"
          : "keyframe";
const body = {
    model,
    prompt,
    mode,
    seconds: String(options.seconds),
    size: options.resolution.toUpperCase(),
    aspect_ratio: options.ratio,
};
if (mode === "keyframe") {
    body.first_frame = images[0];
    if (images[1]) {
        body.last_frame = images[1];
    }
}
if (mode === "reference") {
    body.images = images;
    body.videos = videos.map((url) => ({ url }));
    body.audios = audios;
}
const created = await utils.http.post("/videos", body);
return { id: created.video_id };`)
  }
];

// ../../packages/model-runtime/src/call-scripts/video-template.ts
function createVideoProtocolScript(id4, name, path13, description, brand, body, authorization = "Bearer") {
  return {
    id: id4,
    name,
    description: description.replaceAll("{root}", path13),
    capability: "video",
    ...brand,
    source: createCallScriptSource("video", `const {
    model,
    prompt,
    images,
    videos,
    audios,
    taskId,
    options,
    baseUrl,
    apiKey,
    utils,
} = params;
// \u6E20\u9053\u53EF\u586B\u5199\u670D\u52A1\u6839\u5730\u5740\u6216\u4E0B\u65B9\u5B8C\u6574\u8DEF\u5F84\uFF1B\u4FDD\u7559\u90E8\u7F72\u65F6\u7684\u5B50\u76EE\u5F55\u3002
const path = ${JSON.stringify(path13)};
const base = baseUrl.replace(/\\/$/, "");
const root = base.endsWith(path) ? base : base.replace(/\\/v1$/, "") + path;
const headers = {
    Authorization: ${JSON.stringify(authorization + " ")} + apiKey,
};
${body.query}
${body.create}`)
  };
}

// ../../packages/model-runtime/src/call-scripts/seedance.ts
var seedanceScripts = [createVideoProtocolScript(
  "seedance-video",
  "Seedance \u534F\u8BAE\u89C6\u9891",
  "/api/v3",
  "POST {root}/contents/generations/tasks\n\u8C46\u5305 / \u706B\u5C71\u65B9\u821F\uFF1B\u652F\u6301\u9996\u5C3E\u5E27\u3001\u591A\u7D20\u6750\u53C2\u8003\u3002",
  { logo: "/icons/doubao.svg" },
  {
    query: String.raw`if (taskId) {
    const endpoint = root + "/contents/generations/tasks";
    const state = await utils.request({
        method: "get",
        url: endpoint + "/" + encodeURIComponent(taskId),
        headers,
    });
    if (state.status === "succeeded" && state.content?.video_url) {
        return {
            status: "completed",
            result: { url: state.content.video_url },
        };
    }
    if (["queued", "running"].includes(state.status)) {
        return { status: "pending" };
    }
    return { status: "failed" };
}`,
    create: String.raw`const endpoint = root + "/contents/generations/tasks";
const referenceMode = options.mode === "reference" || videos.length > 0 || audios.length > 0;
const content = [{
    type: "text",
    text: prompt,
}];
for (const [index, image] of images.entries()) {
    content.push({
        type: "image_url",
        image_url: {
            url: image.startsWith("asset:") ? image
                : /^https?:/.test(image) ? await utils.toPublicUrl(image) : await utils.toDataUrl(image),
        },
        role: referenceMode ? "reference_image" : index === 0 ? "first_frame" : "last_frame",
    });
}
for (const video of videos) {
    content.push({
        type: "video_url",
        video_url: {
            url: video.startsWith("asset:") ? video : await utils.toPublicUrl(video),
        },
        role: "reference_video",
    });
}
for (const audio of audios) {
    content.push({
        type: "audio_url",
        audio_url: {
            url: audio.startsWith("asset:") ? audio
                : /^https?:/.test(audio) ? await utils.toPublicUrl(audio) : await utils.toDataUrl(audio),
        },
        role: "reference_audio",
    });
}
const created = await utils.request({
    method: "post",
    url: endpoint,
    headers,
    data: {
        model,
        content,
        duration: Number(options.seconds),
        resolution: options.resolution,
        ratio: images.length && !referenceMode ? "adaptive" : options.ratio,
        generate_audio: options.generateAudio,
        watermark: options.watermark,
    },
});
return { id: created.id };`
  }
)];

// ../../packages/model-runtime/src/call-scripts/wan.ts
var wanScripts = [createVideoProtocolScript(
  "wan-video",
  "Wan \u534F\u8BAE\u89C6\u9891",
  "/api/v1",
  "POST {root}/services/aigc/{video-generation|image2video}/video-synthesis\n\u4E07\u76F8\uFF1B\u6309\u6A21\u578B\u9009\u62E9\u6587\u751F\u3001\u56FE\u751F\u3001\u9996\u5C3E\u5E27\u3001\u97F3\u9891\u9A71\u52A8\u6216\u591A\u7D20\u6750\u53C2\u8003\u3002",
  { logo: "/icons/wan.png" },
  {
    query: String.raw`if (taskId) {
    const state = await utils.request({
        method: "get",
        url: root + "/tasks/" + encodeURIComponent(taskId),
        headers,
    });
    if (state.output?.task_status === "SUCCEEDED") {
        return {
            status: "completed",
            result: { url: state.output.video_url },
        };
    }
    if (["PENDING", "RUNNING"].includes(state.output?.task_status)) {
        return { status: "pending" };
    }
    return { status: "failed" };
}`,
    create: String.raw`const frames = model.includes("-kf2v");
const speech = model.includes("-s2v");
const media = model.startsWith("wan3.") || /^wan2\.7-(i2v|r2v)(-|$)/.test(model);
const service = frames || speech ? "image2video" : "video-generation";
const input = { prompt };
const parameters = {
    resolution: options.resolution.toUpperCase(),
};
if (frames) {
    if (!images.length) {
        throw new Error("SCRIPT_IMAGE_REQUIRED");
    }
    if (images.length > 2 || videos.length || audios.length) {
        throw new Error("SCRIPT_VIDEO_REFERENCES_UNSUPPORTED");
    }
    input.first_frame_url = await utils.toPublicUrl(images[0]);
    if (images[1]) {
        input.last_frame_url = await utils.toPublicUrl(images[1]);
    }
    parameters.duration = Number(options.seconds);
} else if (speech) {
    if (images.length !== 1 || audios.length !== 1 || videos.length) {
        throw new Error("SCRIPT_IMAGE_AUDIO_REQUIRED");
    }
    input.image_url = await utils.toPublicUrl(images[0]);
    input.audio_url = await utils.toPublicUrl(audios[0]);
} else if (media) {
    input.media = [];
    const referenceMode = model.includes("-r2v") || options.mode === "reference" ||
        (!model.includes("2.7-i2v") && (videos.length > 0 || audios.length > 0));
    for (const [index, image] of images.entries()) {
        input.media.push({
            type: referenceMode ? "reference_image" : index === 0 ? "first_frame" : "last_frame",
            url: await utils.toPublicUrl(image),
        });
    }
    for (const video of videos) {
        input.media.push({
            type: model.includes("2.7-i2v") ? "first_clip" : "reference_video",
            url: await utils.toPublicUrl(video),
        });
    }
    for (const audio of audios) {
        input.media.push({
            type: model.includes("2.7-i2v") ? "driving_audio" : "reference_audio",
            url: await utils.toPublicUrl(audio),
        });
    }
    if (!input.media.length) {
        delete input.media;
    }
    parameters.ratio = options.ratio;
    parameters.duration = Number(options.seconds);
    parameters.watermark = options.watermark;
    parameters.audio = options.generateAudio;
} else {
    if (videos.length || images.length > 1 || audios.length > 1) {
        throw new Error("SCRIPT_VIDEO_REFERENCES_UNSUPPORTED");
    }
    if (images.length) {
        input.img_url = await utils.toPublicUrl(images[0]);
    } else if (model.startsWith("wan2.7-t2v")) {
        parameters.ratio = options.ratio;
    } else {
        if (!options.size) {
            throw new Error("SCRIPT_IMAGE_SIZE_REQUIRED");
        }
        parameters.size = options.size.replace("x", "*");
        delete parameters.resolution;
    }
    if (audios.length) {
        input.audio_url = await utils.toPublicUrl(audios[0]);
    }
    parameters.duration = Number(options.seconds);
}
const created = await utils.request({
    method: "post",
    url: root + "/services/aigc/" + service + "/video-synthesis",
    headers: {
        ...headers,
        "X-DashScope-Async": "enable",
    },
    data: {
        model,
        input,
        parameters,
    },
});
return { id: created.output?.task_id };`
  }
)];

// ../../packages/model-runtime/src/call-scripts/kling.ts
var klingScripts = [createVideoProtocolScript(
  "kling-video",
  "Kling \u534F\u8BAE\u89C6\u9891",
  "/v1/videos",
  "POST {root}/{text2video|image2video}\n\u53EF\u7075\uFF1B\u65E0\u56FE\u6587\u751F\uFF0C\u6709\u56FE\u56FE\u751F\uFF1B\u9700\u586B\u5199\u5DF2\u7B7E\u53D1\u7684 JWT\u3002",
  { logo: "/icons/kling.svg" },
  {
    query: String.raw`if (taskId) {
    const state = await utils.request({
        method: "get",
        url: root + "/" + taskId,
        headers,
    });
    if (state.code !== 0) {
        return { status: "failed" };
    }
    if (state.data.task_status === "succeed") {
        return {
            status: "completed",
            result: { url: state.data.task_result.videos[0].url },
        };
    }
    if (["submitted", "processing"].includes(state.data.task_status)) {
        return { status: "pending" };
    }
    return { status: "failed" };
}`,
    create: String.raw`const operation = images.length ? "image2video" : "text2video";
if (videos.length || audios.length) {
    throw new Error("SCRIPT_VIDEO_REFERENCES_UNSUPPORTED");
}
const data = {
    model_name: model,
    prompt,
    duration: options.seconds,
    aspect_ratio: options.ratio,
};
if (images.length) {
    if (images.length > 2 || options.mode === "reference") {
        throw new Error("SCRIPT_VIDEO_REFERENCES_UNSUPPORTED");
    }
    data.image = await utils.toPublicUrl(images[0]);
    if (images[1]) {
        data.image_tail = await utils.toPublicUrl(images[1]);
    }
}
const created = await utils.request({
    method: "post",
    url: root + "/" + operation,
    headers,
    data,
});
if (created.code !== 0) {
    throw new Error("video creation failed");
}
// 将创建类型一并保存，查询时不依赖图片或当前生成设置。
return { id: operation + "/" + encodeURIComponent(created.data.task_id) };`
  }
)];

// ../../packages/model-runtime/src/call-scripts/vidu.ts
var viduScripts = [createVideoProtocolScript(
  "vidu-video",
  "Vidu \u534F\u8BAE\u89C6\u9891",
  "/ent/v2",
  "POST {root}/{text2video|img2video|start-end2video|reference2video}\n\u6309\u53C2\u8003\u7D20\u6750\u9009\u62E9\u8DEF\u5F84\u3002",
  { logo: "/icons/vidu.svg" },
  {
    query: String.raw`if (taskId) {
    const state = await utils.request({
        method: "get",
        url: root + "/tasks/" + encodeURIComponent(taskId) + "/creations",
        headers,
    });
    if (state.state === "success") {
        return {
            status: "completed",
            result: { url: state.creations[0].url },
        };
    }
    if (["created", "queueing", "processing"].includes(state.state)) {
        return { status: "pending" };
    }
    return { status: "failed" };
}`,
    create: String.raw`if (videos.length || audios.length) {
    throw new Error("SCRIPT_VIDEO_REFERENCES_UNSUPPORTED");
}
const operation = !images.length
    ? "text2video"
    : options.mode === "reference"
        ? "reference2video"
        : images.length === 1 ? "img2video" : "start-end2video";
const data = {
    model,
    prompt,
    duration: Number(options.seconds),
    resolution: options.resolution,
};
if (images.length) {
    data.images = [];
    for (const image of images) {
        data.images.push(await utils.toPublicUrl(image));
    }
} else {
    data.aspect_ratio = options.ratio;
}
const created = await utils.request({
    method: "post",
    url: root + "/" + operation,
    headers,
    data,
});
return { id: created.task_id };`
  },
  "Token"
)];

// ../../packages/model-runtime/src/call-scripts/h3.ts
var h3Ref2va = createVideoProtocolScript(
  "yingchang-h3-ref2va",
  "lynnreal-omni 2.0",
  "/v1",
  "POST {root}/videos \xB7 \u652F\u6301\u6587\u751F\u89C6\u9891\u53CA\u56FE\u7247\u53C2\u8003\uFF0C\u53C2\u8003\u56FE\u6309 <Picture N> \u987A\u5E8F\u63D0\u4EA4\u3002",
  {},
  {
    create: String.raw`if (images.length + videos.length + audios.length > 9 || videos.length > 3 || audios.length > 3) {
    throw new Error("参考素材总数最多 9 个，视频和音频分别最多 3 个。");
}
const seconds = Number(options.seconds);
const duration = seconds === -1 ? 5.166667 : seconds;
if (!Number.isFinite(duration) || duration < 4 || duration > 15) throw new Error("H3 支持 4 至 15 秒，请调整镜头时长。");
if (audios.length && (!images.length && !videos.length || options.mode === "white")) {
    throw new Error("音频参考需搭配图片或视频，使用多参考或视频编辑模式。");
}
const keyframes = options.mode === "comfy-frames" && !videos.length && !audios.length;
const task = options.mode === "white" ? "white" : options.mode === "edit" ? "edit"
    : keyframes && images.length ? "fl2va" : images.length || videos.length ? "ref2va" : "t2va";
const conditions = await Promise.all([
    ...images.map(async (image, index) => ({
        type: "image", role: keyframes ? "keyframe" : "reference", uri: await utils.toDataUrl(image),
        ...(keyframes ? {frame_index: index === 0 ? 0 : -1} : {}),
    })),
    ...videos.map(async video => ({type:"video", role:task === "white" ? "structure" : task === "edit" ? "source" : "reference", uri:await utils.toDataUrl(video)})),
    ...audios.map(async audio => ({type:"audio", role:"reference", uri:await utils.toDataUrl(audio)})),
]);
const requestedEdge = Number(String(options.resolution).replace(/p$/i, ""));
const shortEdge = [540, 720, 768, 1080].includes(requestedEdge) ? requestedEdge : 720;
const seedText = String(options.seed ?? "").trim();
let seed;
if (seedText !== "") {
    seed = Number(seedText);
    if (!/^\d+$/.test(seedText) || !Number.isSafeInteger(seed) || seed > Number.MAX_SAFE_INTEGER) {
        throw new Error("采样种子需为 0 至 9007199254740991 的整数。");
    }
}
const created = await utils.request({
    method: "post", url: root + "/videos", headers,
    data: { task, model, prompt, conditions, seed, text_encoder: options.textEncoder === "nvfp4" ? "nvfp4" : "bf16",
        target: { short_edge: shortEdge, aspect_ratio: options.size === "1344x768" ? "7:4" : (options.ratio || "auto"), duration_seconds: duration } },
});
const id = created.id || created.job_id || created.video_id;
if (!id) throw new Error("H3 未返回任务编号。");
return { id };`,
    query: String.raw`if (taskId) {
    const url = root + "/videos/" + encodeURIComponent(taskId);
    const state = await utils.request({ method: "get", url, headers });
    const status = String(state.status || "").toLowerCase();
    if (["failed", "error", "cancelled", "canceled"].includes(status)) return { status: "failed", error: state.error || "H3 生成失败" };
    if (["completed", "succeeded", "success", "done", "finished"].includes(status)) {
        const blob = await utils.request({ method: "get", url: url + "/content", headers, responseType: "blob" });
        return { status: "completed", result: blob };
    }
    return { status: "pending" };
}`
  }
);

// ../../packages/model-runtime/src/call-scripts/hailuo.ts
var hailuoScripts = [createVideoProtocolScript(
  "hailuo-video",
  "MiniMax \u534F\u8BAE\u89C6\u9891",
  "/v1",
  "POST {root}/video_generation\n\u6D77\u87BA 01 / 02 / 2.3\uFF1B\u6587\u751F\u3001\u9996\u5C3E\u5E27\u3002",
  { logo: "/icons/hailuo.svg" },
  {
    query: String.raw`if (taskId) {
    const state = await utils.request({
        method: "get",
        url: root + "/query/video_generation?task_id=" + encodeURIComponent(taskId),
        headers,
    });
    if (state.base_resp?.status_code !== 0) {
        return { status: "failed" };
    }
    if (state.status === "Success") {
        const file = await utils.request({
            method: "get",
            url: root + "/files/retrieve",
            headers,
            params: { file_id: state.file_id },
        });
        if (file.base_resp.status_code !== 0) {
            return { status: "failed" };
        }
        return {
            status: "completed",
            result: { url: file.file.download_url },
        };
    }
    if (["Preparing", "Queueing", "Processing"].includes(state.status)) {
        return { status: "pending" };
    }
    return { status: "failed" };
}`,
    create: String.raw`if (videos.length || audios.length || images.length > 2) {
    throw new Error("SCRIPT_VIDEO_REFERENCES_UNSUPPORTED");
}
const data = {
    model,
    prompt,
    duration: Number(options.seconds),
    resolution: options.resolution.toUpperCase(),
};
if (images[0]) {
    data.first_frame_image = await utils.toPublicUrl(images[0]);
}
if (images[1]) {
    data.last_frame_image = await utils.toPublicUrl(images[1]);
}
const created = await utils.request({
    method: "post",
    url: root + "/video_generation",
    headers,
    data,
});
if (created.base_resp.status_code !== 0) {
    throw new Error("video creation failed");
}
return { id: created.task_id };`
  }
)];

// ../../packages/model-runtime/src/call-scripts/xai.ts
var imageScript = {
  id: "grok-image",
  name: "Grok \u534F\u8BAE\u751F\u56FE",
  description: "\u751F\u56FE\uFF1APOST /v1/images/generations\n\u7F16\u8F91\uFF1APOST /v1/images/edits\n\u652F\u6301\u5355\u56FE\u3001\u591A\u56FE\u53C2\u8003\uFF1B\u8D28\u91CF\u9009\u81EA\u52A8\u3001\u4F4E\u6216\u4E2D\u3002",
  logo: "/icons/grok.svg",
  invertInDark: true,
  capability: "image",
  source: createCallScriptSource("image", String.raw`const { model, prompt, images, options, utils } = params;
const data = {
    model,
    prompt,
    n: options.count,
    response_format: "url",
};
if (options.ratio) {
    data.aspect_ratio = options.ratio;
}
if (options.resolution) {
    data.resolution = options.resolution.toLowerCase();
}
if (options.quality) {
    data.quality = options.quality;
}
if (images.length) {
    const references = [];
    for (const source of images) {
        references.push({
            type: "image_url",
            url: source.startsWith("blob:") ? await utils.toDataUrl(source) : source,
        });
    }
    if (references.length === 1) {
        data.image = references[0];
    } else {
        data.images = references;
    }
}
const result = await utils.http.post(
    images.length ? "/images/edits" : "/images/generations",
    data,
);
if (result.error) {
    throw new Error("image request failed");
}
return result.data.map(({ url }) => ({ url }));`)
};
var xaiScripts = [imageScript, createVideoProtocolScript(
  "grok-video-generations",
  "Grok \u534F\u8BAE\u89C6\u9891",
  "/v1/videos",
  "POST {root}/generations\n\u652F\u6301\u6587\u751F\u3001\u56FE\u751F\u4E0E\u591A\u56FE\u53C2\u8003\uFF1B\u9996\u5C3E\u5E27\u9700 1.5 \u6A21\u578B\uFF0C\u97F3\u9891\u6587\u4EF6\u53C2\u8003\u9700\u989D\u5916\u6743\u9650\u3002",
  { logo: "/icons/grok.svg", invertInDark: true },
  {
    query: String.raw`if (taskId) {
    const state = await utils.request({
        method: "get",
        url: root + "/" + encodeURIComponent(taskId),
        headers,
    });
    if (state.status === "done" && state.video?.url && state.video.respect_moderation === true) {
        return {
            status: "completed",
            result: { url: state.video.url },
        };
    }
    if (state.status === "pending") {
        return { status: "pending" };
    }
    return { status: "failed" };
}`,
    create: String.raw`const data = {
    model,
    prompt,
};
if (videos.length) {
    throw new Error("SCRIPT_VIDEO_REFERENCES_UNSUPPORTED");
}
data.duration = Number(options.seconds);
data.aspect_ratio = options.ratio;
data.resolution = options.resolution;
data.generate_audio = options.generateAudio;
const references = [];
for (const source of images) {
    references.push({
        url: source.startsWith("blob:") ? await utils.toDataUrl(source) : source,
    });
}
if (options.mode === "reference") {
    if (references.length) {
        data.reference_images = references;
    }
} else {
    if (images.length > 2) {
        throw new Error("SCRIPT_VIDEO_REFERENCES_UNSUPPORTED");
    }
    if (references[0]) {
        data.image = references[0];
    }
    if (references[1]) {
        data.last_frame = references[1];
    }
}
if (audios.length) {
    data.reference_audios = [];
    // 自有音频参考需服务单独开通权限；不改变首尾帧的用途。
    for (const source of audios) {
        data.reference_audios.push({
            url: source.startsWith("blob:") ? await utils.toDataUrl(source) : source,
        });
    }
}
const created = await utils.request({
    method: "post",
    url: root + "/generations",
    headers,
    data,
});
if (created.error || !created.request_id) {
    throw new Error("video request failed");
}
return { id: created.request_id };`
  }
)];

// ../../packages/model-runtime/src/call-scripts/grok2api.ts
var grok2apiScripts = [
  {
    id: "grok2api-video",
    name: "Grok2API \u534F\u8BAE\u89C6\u9891",
    description: "POST /v1/videos/generations\n\u67E5\u8BE2\uFF1AGET /v1/videos/{request_id}\n\u652F\u6301\u6587\u751F\u3001\u5355\u5F20\u9996\u5E27\u3001\u591A\u56FE\u53C2\u8003\uFF1B\u4E0D\u652F\u6301\u5C3E\u5E27\u3001\u89C6\u9891\u6216\u97F3\u9891\u7D20\u6750\u3002\u58F0\u97F3\u4E0E\u6C34\u5370\u7531\u670D\u52A1\u51B3\u5B9A\u3002",
    logo: "/icons/grok.svg",
    invertInDark: true,
    capability: "video",
    source: createCallScriptSource("video", String.raw`const {
    model,
    prompt,
    images,
    videos,
    audios,
    taskId,
    options,
    utils,
} = params;
// chenyme/grok2api：创建返回 request_id，查询返回 pending / done / failed。
if (taskId) {
    const state = await utils.http.get("/videos/" + encodeURIComponent(taskId));
    if (state.error) {
        return { status: "failed" };
    }
    if (state.status === "done" && state.video?.url && state.video.respect_moderation === true) {
        return {
            status: "completed",
            result: { url: state.video.url },
        };
    }
    if (state.status === "pending") {
        return { status: "pending" };
    }
    return { status: "failed" };
}
// 尾帧和音视频文件参考不受支持，不丢弃素材或改为其他用途。
if (
    videos.length ||
    audios.length ||
    (options.mode === "frames" && images.length > 1)
) {
    throw new Error("SCRIPT_VIDEO_REFERENCES_UNSUPPORTED");
}
// duration 接受整数字符串；声音、水印、尾帧等未支持字段不能提交。
const data = {
    model,
    prompt,
    duration: options.seconds,
    aspect_ratio: options.ratio,
    resolution: options.resolution,
};
const references = [];
for (const source of images) {
    references.push({
        url: source.startsWith("blob:") ? await utils.toDataUrl(source) : source,
    });
}
if (references.length) {
    if (options.mode === "reference") {
        data.reference_images = references;
    } else {
        data.image = references[0];
    }
}
const created = await utils.http.post("/videos/generations", data);
if (created.error || !created.request_id) {
    throw new Error("video request failed");
}
return { id: created.request_id };`)
  }
];

// ../../packages/model-runtime/src/call-scripts/builtin.ts
var builtinCallScripts = [
  ...openaiScripts,
  ...anthropicScripts,
  ...geminiScripts,
  ...agnesScripts,
  ...seedanceScripts,
  ...wanScripts,
  ...klingScripts,
  ...viduScripts,
  ...hailuoScripts,
  h3Ref2va,
  yingchangImage,
  ...xaiScripts,
  ...grok2apiScripts
];

// ../../packages/model-runtime/src/script.ts
import axios from "axios";

// ../../node_modules/.pnpm/eventsource-parser@3.1.1/node_modules/eventsource-parser/dist/index.js
var ParseError = class extends Error {
  constructor(message2, options) {
    super(message2), this.name = "ParseError", this.type = options.type, this.field = options.field, this.value = options.value, this.line = options.line;
  }
};
var LF = 10;
var CR = 13;
var SPACE = 32;
function noop(_arg) {
}
function createParser(config2) {
  if (typeof config2 == "function")
    throw new TypeError(
      "`config` must be an object, got a function instead. Did you mean `createParser({onEvent: fn})`?"
    );
  const { onEvent = noop, onError = noop, onRetry = noop, onComment, maxBufferSize } = config2, pendingFragments = [];
  let pendingFragmentsLength = 0, isFirstChunk = true, id4, data = "", dataLines = 0, eventType, terminated = false;
  function feed(chunk) {
    if (terminated)
      throw new Error(
        "Cannot feed parser: it was terminated after exceeding the configured max buffer size. Call `reset()` to resume parsing."
      );
    if (isFirstChunk && (isFirstChunk = false, chunk.charCodeAt(0) === 239 && chunk.charCodeAt(1) === 187 && chunk.charCodeAt(2) === 191 && (chunk = chunk.slice(3))), pendingFragments.length === 0) {
      const trailing2 = processLines(chunk);
      trailing2 !== "" && (pendingFragments.push(trailing2), pendingFragmentsLength = trailing2.length), checkBufferSize();
      return;
    }
    if (chunk.indexOf(`
`) === -1 && chunk.indexOf("\r") === -1) {
      pendingFragments.push(chunk), pendingFragmentsLength += chunk.length, checkBufferSize();
      return;
    }
    pendingFragments.push(chunk);
    const input = pendingFragments.join("");
    pendingFragments.length = 0, pendingFragmentsLength = 0;
    const trailing = processLines(input);
    trailing !== "" && (pendingFragments.push(trailing), pendingFragmentsLength = trailing.length), checkBufferSize();
  }
  function checkBufferSize() {
    maxBufferSize !== void 0 && (pendingFragmentsLength + data.length <= maxBufferSize || (terminated = true, pendingFragments.length = 0, pendingFragmentsLength = 0, id4 = void 0, data = "", dataLines = 0, eventType = void 0, onError(
      new ParseError(`Buffered data exceeded max buffer size of ${maxBufferSize} characters`, {
        type: "max-buffer-size-exceeded"
      })
    )));
  }
  function processLines(chunk) {
    let searchIndex = 0;
    if (chunk.indexOf("\r") === -1) {
      let lfIndex = chunk.indexOf(`
`, searchIndex);
      for (; lfIndex !== -1; ) {
        if (searchIndex === lfIndex) {
          dataLines > 0 && onEvent({ id: id4, event: eventType, data }), id4 = void 0, data = "", dataLines = 0, eventType = void 0, searchIndex = lfIndex + 1, lfIndex = chunk.indexOf(`
`, searchIndex);
          continue;
        }
        const firstCharCode = chunk.charCodeAt(searchIndex);
        if (isDataPrefix(chunk, searchIndex, firstCharCode)) {
          const valueStart = chunk.charCodeAt(searchIndex + 5) === SPACE ? searchIndex + 6 : searchIndex + 5, value = chunk.slice(valueStart, lfIndex);
          if (dataLines === 0 && chunk.charCodeAt(lfIndex + 1) === LF) {
            onEvent({ id: id4, event: eventType, data: value }), id4 = void 0, data = "", eventType = void 0, searchIndex = lfIndex + 2, lfIndex = chunk.indexOf(`
`, searchIndex);
            continue;
          }
          data = dataLines === 0 ? value : `${data}
${value}`, dataLines++;
        } else isEventPrefix(chunk, searchIndex, firstCharCode) ? eventType = chunk.slice(
          chunk.charCodeAt(searchIndex + 6) === SPACE ? searchIndex + 7 : searchIndex + 6,
          lfIndex
        ) || void 0 : parseLine(chunk, searchIndex, lfIndex);
        searchIndex = lfIndex + 1, lfIndex = chunk.indexOf(`
`, searchIndex);
      }
      return chunk.slice(searchIndex);
    }
    for (; searchIndex < chunk.length; ) {
      const crIndex = chunk.indexOf("\r", searchIndex), lfIndex = chunk.indexOf(`
`, searchIndex);
      let lineEnd = -1;
      if (crIndex !== -1 && lfIndex !== -1 ? lineEnd = crIndex < lfIndex ? crIndex : lfIndex : crIndex !== -1 ? crIndex === chunk.length - 1 ? lineEnd = -1 : lineEnd = crIndex : lfIndex !== -1 && (lineEnd = lfIndex), lineEnd === -1)
        break;
      parseLine(chunk, searchIndex, lineEnd), searchIndex = lineEnd + 1, chunk.charCodeAt(searchIndex - 1) === CR && chunk.charCodeAt(searchIndex) === LF && searchIndex++;
    }
    return chunk.slice(searchIndex);
  }
  function parseLine(chunk, start, end) {
    if (start === end) {
      dispatchEvent();
      return;
    }
    const firstCharCode = chunk.charCodeAt(start);
    if (isDataPrefix(chunk, start, firstCharCode)) {
      const valueStart = chunk.charCodeAt(start + 5) === SPACE ? start + 6 : start + 5, value2 = chunk.slice(valueStart, end);
      data = dataLines === 0 ? value2 : `${data}
${value2}`, dataLines++;
      return;
    }
    if (isEventPrefix(chunk, start, firstCharCode)) {
      eventType = chunk.slice(chunk.charCodeAt(start + 6) === SPACE ? start + 7 : start + 6, end) || void 0;
      return;
    }
    if (firstCharCode === 105 && chunk.charCodeAt(start + 1) === 100 && chunk.charCodeAt(start + 2) === 58) {
      const value2 = chunk.slice(chunk.charCodeAt(start + 3) === SPACE ? start + 4 : start + 3, end);
      value2.includes("\0") || (id4 = value2);
      return;
    }
    if (firstCharCode === 58) {
      if (onComment) {
        const line2 = chunk.slice(start, end);
        onComment(line2.slice(chunk.charCodeAt(start + 1) === SPACE ? 2 : 1));
      }
      return;
    }
    const line = chunk.slice(start, end), fieldSeparatorIndex = line.indexOf(":");
    if (fieldSeparatorIndex === -1) {
      processField(line, "", line);
      return;
    }
    const field = line.slice(0, fieldSeparatorIndex), offset = line.charCodeAt(fieldSeparatorIndex + 1) === SPACE ? 2 : 1, value = line.slice(fieldSeparatorIndex + offset);
    processField(field, value, line);
  }
  function processField(field, value, line) {
    switch (field) {
      case "event":
        eventType = value || void 0;
        break;
      case "data":
        data = dataLines === 0 ? value : `${data}
${value}`, dataLines++;
        break;
      case "id":
        value.includes("\0") || (id4 = value);
        break;
      case "retry":
        /^\d+$/.test(value) ? onRetry(parseInt(value, 10)) : onError(
          new ParseError(`Invalid \`retry\` value: "${value}"`, {
            type: "invalid-retry",
            value,
            line
          })
        );
        break;
      default:
        onError(
          new ParseError(
            `Unknown field "${field.length > 20 ? `${field.slice(0, 20)}\u2026` : field}"`,
            { type: "unknown-field", field, value, line }
          )
        );
        break;
    }
  }
  function dispatchEvent() {
    dataLines > 0 && onEvent({
      id: id4,
      event: eventType,
      data
    }), id4 = void 0, data = "", dataLines = 0, eventType = void 0;
  }
  function reset(options = {}) {
    if (options.consume && pendingFragments.length > 0) {
      const incompleteLine = pendingFragments.join("");
      parseLine(incompleteLine, 0, incompleteLine.length);
    }
    isFirstChunk = true, id4 = void 0, data = "", dataLines = 0, eventType = void 0, pendingFragments.length = 0, pendingFragmentsLength = 0, terminated = false;
  }
  return { feed, reset };
}
function isDataPrefix(chunk, i2, firstCharCode) {
  return firstCharCode === 100 && chunk.charCodeAt(i2 + 1) === 97 && chunk.charCodeAt(i2 + 2) === 116 && chunk.charCodeAt(i2 + 3) === 97 && chunk.charCodeAt(i2 + 4) === 58;
}
function isEventPrefix(chunk, i2, firstCharCode) {
  return firstCharCode === 101 && chunk.charCodeAt(i2 + 1) === 118 && chunk.charCodeAt(i2 + 2) === 101 && chunk.charCodeAt(i2 + 3) === 110 && chunk.charCodeAt(i2 + 4) === 116 && chunk.charCodeAt(i2 + 5) === 58;
}

// ../../packages/model-runtime/src/script.ts
function buildModelApiUrl(baseUrl, path13) {
  const base = baseUrl.replace(/\/+$/, "");
  return `${base.toLowerCase().endsWith("/v1") ? base : `${base}/v1`}${path13}`;
}
function pluginHeaders(extra, hasJsonBody = false) {
  const headers = {};
  if (hasJsonBody) headers["Content-Type"] = "application/json";
  return { ...headers, ...extra };
}
var secretName = /authorization|api-key|apikey|token|secret|^key$/i;
function kilobytes(bytes) {
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}
function traceValue(value) {
  if (typeof value === "string") {
    const dataUrl = value.match(/^data:([^;,]*)[;,]/);
    if (dataUrl) return `[${dataUrl[1] || "\u6570\u636E"}\uFF0C${kilobytes(value.length * 0.75)}]`;
    return value.length > 1e3 && /^[A-Za-z0-9+/=_-]+$/.test(value) ? `[base64 \u6570\u636E\uFF0C${kilobytes(value.length * 0.75)}]` : value;
  }
  if (typeof Blob !== "undefined" && value instanceof Blob) return `[\u6587\u4EF6 ${value.type || "\u672A\u77E5\u7C7B\u578B"}\uFF0C${kilobytes(value.size)}]`;
  if (value instanceof ArrayBuffer || ArrayBuffer.isView(value)) return `[\u4E8C\u8FDB\u5236\u6570\u636E\uFF0C${kilobytes(value.byteLength)}]`;
  if (typeof FormData !== "undefined" && value instanceof FormData) {
    const fields = {};
    for (const [name, item] of value.entries()) {
      const traced = traceValue(item);
      fields[name] = name in fields ? [fields[name], traced].flat() : traced;
    }
    return fields;
  }
  if (Array.isArray(value)) return value.map(traceValue);
  if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([name, item]) => [name, traceValue(item)]));
  return value;
}
function traceUrl(url) {
  const parsed = new URL(url);
  for (const name of [...parsed.searchParams.keys()]) if (secretName.test(name)) parsed.searchParams.set(name, "***");
  return parsed.toString();
}
function traceHeaders(headers) {
  return Object.fromEntries(Object.entries({ ...headers }).map(([name, value]) => [name, secretName.test(name) ? "***" : String(value)]));
}
async function traceRequest(request2, onUpstream) {
  if (!onUpstream) return axios.request(request2);
  const entry = { method: (request2.method || "get").toUpperCase(), url: traceUrl(axios.getUri(request2)), headers: traceHeaders(request2.headers), body: traceValue(request2.data) };
  let response;
  try {
    response = await axios.request(request2);
  } catch (error) {
    const failed = axios.isAxiosError(error) ? error.response : void 0;
    onUpstream({ ...entry, status: failed?.status, response: traceValue(failed?.data), error: error instanceof Error ? error.message : String(error) });
    throw error;
  }
  onUpstream({ ...entry, status: response.status, response: traceValue(response.data) });
  return response;
}
function pluginUrl(config2, path13, host) {
  if (/^https?:/i.test(path13)) return host.mapUrl(path13);
  return host.mapUrl(buildModelApiUrl(config2.baseUrl, path13.startsWith("/") ? path13 : `/${path13}`));
}
function createPluginHttp(config2, host, options) {
  const run3 = async (method, path13, body, opts) => {
    const isForm = typeof FormData !== "undefined" && body instanceof FormData;
    const response = await traceRequest({
      method,
      url: pluginUrl(config2, path13, host),
      data: method === "post" ? body : void 0,
      params: opts?.params,
      headers: pluginHeaders({ Authorization: `Bearer ${config2.apiKey}`, ...opts?.headers }, method === "post" && !isForm && body !== void 0),
      responseType: opts?.responseType === "blob" ? "arraybuffer" : opts?.responseType || "json",
      signal: options?.signal
    }, options?.onUpstream);
    if (response.data?.error) throw new axios.AxiosError("Model request failed", void 0, response.config, response.request, response);
    return opts?.responseType === "blob" && !(response.data instanceof Blob) ? new Blob([response.data], { type: response.headers["content-type"] }) : response.data;
  };
  return {
    url: (path13) => pluginUrl(config2, path13, host),
    post: (path13, body, opts) => run3("post", path13, body, opts),
    get: (path13, opts) => run3("get", path13, void 0, opts)
  };
}
function createPluginRequest(config2, host, options) {
  return async (requestConfig) => {
    const url = /^https?:/i.test(requestConfig.url) ? requestConfig.url : config2.baseUrl.replace(/\/+$/, "") + "/" + requestConfig.url.replace(/^\//, "");
    const response = await traceRequest({ ...requestConfig, responseType: requestConfig.responseType === "blob" ? "arraybuffer" : requestConfig.responseType, url: host.mapUrl(url), signal: options?.signal }, options?.onUpstream);
    if (response.data?.error) throw new axios.AxiosError("Model request failed", void 0, response.config, response.request, response);
    return requestConfig.responseType === "blob" && !(response.data instanceof Blob) ? new Blob([response.data], { type: response.headers["content-type"] }) : response.data;
  };
}
async function streamModelEvents(config2, host, options, onEvent, { signal, onUpstream }) {
  const url = /^https?:/i.test(options.url) ? options.url : config2.baseUrl.replace(/\/+$/, "") + "/" + options.url.replace(/^\//, "");
  const headers = { "Content-Type": "application/json", Accept: "text/event-stream", ...options.headers };
  const entry = { method: "POST", url: traceUrl(host.mapUrl(url)), headers: traceHeaders(headers), body: traceValue(options.data) };
  let response;
  try {
    response = await fetch(host.mapUrl(url), { method: "POST", headers, body: JSON.stringify(options.data), signal });
  } catch (error) {
    onUpstream?.({ ...entry, error: error instanceof Error ? error.message : String(error) });
    throw error;
  }
  if (!response.ok) {
    const data = response.headers.get("content-type")?.includes("json") ? await response.json() : void 0;
    onUpstream?.({ ...entry, status: response.status, response: traceValue(data) });
    throw new Error("Stream request failed", { cause: { status: response.status, data } });
  }
  onUpstream?.({ ...entry, status: response.status });
  const emitEvent = (event) => {
    const nested = event.response;
    if (event.error || nested?.error || event.type === "error") {
      throw new Error("Stream request failed", { cause: { data: nested?.error ? nested : event } });
    }
    onEvent(event);
  };
  if (!response.headers.get("content-type")?.includes("text/event-stream")) {
    emitEvent(await response.json());
    return;
  }
  const reader = response.body.getReader();
  const decoder2 = new TextDecoder();
  const parser = createParser({ onEvent: ({ data }) => {
    if (data && data !== "[DONE]") emitEvent(JSON.parse(data));
  } });
  try {
    for (; ; ) {
      const { done, value } = await reader.read();
      if (done) break;
      parser.feed(decoder2.decode(value, { stream: true }));
    }
    parser.feed(decoder2.decode());
    parser.reset({ consume: true });
  } finally {
    await reader.cancel();
    reader.releaseLock();
  }
}
function sleep(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const abort = () => {
      clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", abort);
      resolve();
    }, ms);
    signal?.addEventListener("abort", abort, { once: true });
  });
}
function createPoll(signal) {
  return async function poll(request2, extract, options) {
    const intervalMs = options?.intervalMs ?? 2500;
    const timeoutMs = options?.timeoutMs ?? 3e5;
    const deadline = performance.now() + timeoutMs;
    for (; ; ) {
      if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
      const result2 = extract(await request2());
      if (result2 !== null && result2 !== void 0 && result2 !== false) return result2;
      if (performance.now() >= deadline) throw new Error("\u63D2\u4EF6\u8F6E\u8BE2\u8D85\u65F6\uFF0C\u8BF7\u68C0\u67E5\u8C03\u7528\u811A\u672C\u6216\u7A0D\u540E\u91CD\u8BD5");
      await sleep(intervalMs, signal);
    }
  };
}
async function runScript(args, host) {
  const { config: config2, signal } = args;
  if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
  const main = new Function(`"use strict";
${args.script}
return typeof main === "function" ? main : undefined;`)();
  if (typeof main !== "function") throw new Error("SCRIPT_ENTRY_REQUIRED");
  return await main({
    capability: args.capability,
    model: config2.model,
    baseUrl: config2.baseUrl,
    apiKey: config2.apiKey,
    systemPrompt: config2.systemPrompt,
    reasoningEffort: config2.reasoningEffort,
    prompt: args.prompt ?? "",
    images: args.images ?? [],
    videos: args.videos ?? [],
    audios: args.audios ?? [],
    messages: args.messages ?? [],
    tools: args.tools,
    options: args.options ?? {},
    taskId: args.taskId,
    signal,
    utils: {
      http: createPluginHttp(config2, host, { signal, onUpstream: args.onUpstream }),
      request: createPluginRequest(config2, host, { signal, onUpstream: args.onUpstream }),
      stream: (options, onEvent) => streamModelEvents(config2, host, options, onEvent, { signal, onUpstream: args.onUpstream }),
      onDelta: args.onDelta,
      runTextAgent: host.runTextAgent,
      poll: createPoll(signal),
      sleep: (ms) => sleep(ms, signal),
      toBlob: host.toBlob,
      toDataUrl: host.toDataUrl,
      toPublicUrl: host.toPublicUrl,
      markdownImages: async (source) => {
        const { lexer, walkTokens } = await Promise.resolve().then(() => (init_marked_esm(), marked_esm_exports));
        const urls = [];
        walkTokens(lexer(source), (token) => {
          if (token.type === "image") urls.push(token.href);
        });
        return urls;
      },
      markdownLinks: async (source) => {
        const { lexer, walkTokens } = await Promise.resolve().then(() => (init_marked_esm(), marked_esm_exports));
        const urls = [];
        walkTokens(lexer(source), (token) => {
          if (token.type === "link") urls.push(token.href);
        });
        return urls;
      }
    }
  });
}
function normalizePluginImages(result2) {
  const items = Array.isArray(result2) ? result2 : [result2];
  const urls = items.map((item) => {
    if (typeof item === "string") return item;
    if (item && typeof item === "object") {
      const record2 = item;
      if (typeof record2.dataUrl === "string") return record2.dataUrl;
      if (typeof record2.url === "string") return record2.url;
      if (typeof record2.b64_json === "string") return `data:image/png;base64,${record2.b64_json}`;
    }
    return "";
  }).filter(Boolean);
  if (!urls.length) throw new ModelExecutionError("MODEL_RESULT_MISSING");
  return urls;
}

// ../../packages/model-runtime/src/media.ts
function audioMimeType(format2) {
  if (format2 === "wav") return "audio/wav";
  if (format2 === "opus") return "audio/opus";
  if (format2 === "aac") return "audio/aac";
  if (format2 === "flac") return "audio/flac";
  if (format2 === "pcm") return "audio/pcm";
  return "audio/mpeg";
}
function videoPluginResult(result2) {
  if (result2 instanceof Blob && (result2.type.includes("json") || !result2.size)) throw new ModelExecutionError("MODEL_RESULT_MISSING");
  if (result2 instanceof Blob) return { blob: result2 };
  if (typeof result2 === "string") return { url: result2, mimeType: "video/mp4" };
  if (result2 && typeof result2 === "object") {
    const record2 = result2;
    if (record2.blob instanceof Blob) return { blob: record2.blob };
    const url = [record2.url, record2.video_url, record2.result_url].find((value) => typeof value === "string" && value);
    if (url) return { url, mimeType: "video/mp4" };
  }
  throw new ModelExecutionError("MODEL_RESULT_MISSING");
}
async function audioPluginBlob(result2, format2, toBlob) {
  if (result2 instanceof Blob && (result2.type.includes("json") || !result2.size)) throw new ModelExecutionError("MODEL_RESULT_MISSING");
  if (result2 instanceof Blob) return result2.type.startsWith("audio/") ? result2 : new Blob([result2], { type: audioMimeType(format2) });
  let source = "";
  if (typeof result2 === "string") source = result2;
  else if (result2 && typeof result2 === "object") {
    const record2 = result2;
    source = typeof record2.b64_json === "string" ? record2.b64_json : typeof record2.data === "string" ? record2.data : typeof record2.url === "string" ? record2.url : "";
  }
  if (!source) throw new ModelExecutionError("SCRIPT_AUDIO_RESULT_MISSING");
  const url = source.startsWith("data:") || /^https?:/i.test(source) ? source : `data:${audioMimeType(format2)};base64,${source}`;
  const blob = await toBlob(url);
  if (!blob.size || blob.type.startsWith("text/") || blob.type.includes("json")) throw new ModelExecutionError("MODEL_RESULT_MISSING");
  return blob.type.startsWith("audio/") ? blob : new Blob([blob], { type: audioMimeType(format2) });
}

// ../../packages/model-runtime/src/execute.ts
function getModelErrorMessage(data) {
  if (typeof data === "string") return data && !data.startsWith("<") ? data : void 0;
  if (!data || typeof data !== "object") return void 0;
  const payload = data;
  const message2 = typeof payload.error === "string" ? payload.error : payload.error?.message ?? payload.message;
  return typeof message2 === "string" && message2 ? message2 : void 0;
}
function isAbort(error) {
  return axios2.isCancel(error) || error instanceof DOMException && error.name === "AbortError";
}
function toModelError(error, proxied) {
  if (error instanceof ModelExecutionError || isAbort(error)) return error;
  if (axios2.isAxiosError(error) && !error.response && error.code === "ERR_NETWORK" && error.config?.url && proxied?.(error.config.url)) return new ModelExecutionError("MODEL_PROXY");
  const response = axios2.isAxiosError(error) ? error.response : error instanceof Error ? error.cause : void 0;
  const status = response?.status;
  const networkCode = axios2.isAxiosError(error) ? error.code : void 0;
  console.warn("Model call failed", { status, code: networkCode, name: error instanceof Error ? error.name : "Error" });
  const message2 = error instanceof Error ? error.message : "";
  let code = "MODEL_FAILED";
  if (Object.hasOwn(modelErrorMessages, message2)) code = message2;
  else if (axios2.isAxiosError(error) && error.response?.data?.error?.code === "invalid_api_key") code = "MODEL_INVALID_KEY";
  else if (status === 401 || status === 403) code = "MODEL_AUTH";
  else if (status === 429) code = "MODEL_LIMITED";
  else if (status === 404) code = "MODEL_NOT_FOUND";
  else if (status === 502) code = "MODEL_BAD_GATEWAY";
  else if (status === 503) code = "MODEL_BUSY";
  else if (networkCode === "ECONNABORTED" || networkCode === "ETIMEDOUT") code = "MODEL_TIMEOUT";
  else if (axios2.isAxiosError(error) && !error.response) code = "MODEL_NETWORK";
  return new ModelExecutionError(code, getModelErrorMessage(response?.data) ?? (axios2.isAxiosError(error) ? error.message : void 0));
}
function getBuiltinCallScript(call, capability) {
  const script = builtinCallScripts.find((item) => item.id === call.scriptId && item.capability === capability);
  if (!script) throw new ModelExecutionError("MODEL_CONFIG_MISSING");
  return script.source;
}
async function executeModel(run3, host) {
  const { action, signal } = run3;
  const capability = action === "video-query" ? "video" : action;
  signal?.throwIfAborted();
  const script = getBuiltinCallScript(run3.call, capability);
  const inputs = await run3.inputs?.(signal);
  signal?.throwIfAborted();
  const onDelta = run3.onDelta && ((text2) => {
    signal?.throwIfAborted();
    run3.onDelta(text2);
  });
  let result2;
  try {
    result2 = await runScript({
      ...inputs,
      capability,
      script,
      config: run3.config,
      prompt: run3.prompt,
      options: run3.options,
      signal,
      onDelta,
      onUpstream: run3.onUpstream,
      taskId: action === "video-query" ? run3.taskId : void 0
    }, host);
  } catch (error) {
    if (action === "video-query" && axios2.isAxiosError(error) && error.response?.status === 200 && error.response.data?.error) {
      return { status: "failed", message: getModelErrorMessage(error.response.data) };
    }
    throw toModelError(error, host.proxied);
  }
  signal?.throwIfAborted();
  return await normalizeResult(action, result2, run3, host);
}
async function normalizeResult(action, result2, run3, host) {
  if (action === "image") return normalizePluginImages(result2);
  if (action === "text") {
    if (typeof result2 !== "string" || !result2) throw new ModelExecutionError("MODEL_RESULT_MISSING");
    run3.onDelta?.(result2);
    return result2;
  }
  if (action === "audio") {
    try {
      return await audioPluginBlob(result2, run3.options.format, host.toBlob);
    } catch (error) {
      run3.signal?.throwIfAborted();
      throw error instanceof ModelExecutionError || isAbort(error) ? error : new ModelExecutionError("MODEL_RESULT_MISSING");
    }
  }
  if (action === "video") {
    if (result2 && typeof result2 === "object" && "id" in result2) {
      if (typeof result2.id !== "string" || !result2.id) throw new ModelExecutionError("MODEL_RESULT_MISSING");
      return { id: result2.id };
    }
    return { result: videoPluginResult(result2) };
  }
  const state = result2;
  if (state?.status === "pending") return { status: "pending" };
  if (state?.status === "failed") return { status: "failed", message: getModelErrorMessage(state) };
  if (state?.status === "completed") return { status: "completed", result: videoPluginResult(state.result) };
  throw new ModelExecutionError("MODEL_RESULT_MISSING");
}

// ../../packages/server/src/models/execute.ts
import { randomUUID as randomUUID4 } from "node:crypto";
import { Readable as Readable2 } from "node:stream";

// ../../node_modules/.pnpm/aws4fetch@1.0.20/node_modules/aws4fetch/dist/aws4fetch.esm.mjs
var encoder2 = new TextEncoder();
var HOST_SERVICES = {
  appstream2: "appstream",
  cloudhsmv2: "cloudhsm",
  email: "ses",
  marketplace: "aws-marketplace",
  mobile: "AWSMobileHubService",
  pinpoint: "mobiletargeting",
  queue: "sqs",
  "git-codecommit": "codecommit",
  "mturk-requester-sandbox": "mturk-requester",
  "personalize-runtime": "personalize"
};
var UNSIGNABLE_HEADERS = /* @__PURE__ */ new Set([
  "authorization",
  "content-type",
  "content-length",
  "user-agent",
  "presigned-expires",
  "expect",
  "x-amzn-trace-id",
  "range",
  "connection"
]);
var AwsClient = class {
  constructor({ accessKeyId, secretAccessKey, sessionToken, service, region, cache, retries, initRetryMs }) {
    if (accessKeyId == null) throw new TypeError("accessKeyId is a required option");
    if (secretAccessKey == null) throw new TypeError("secretAccessKey is a required option");
    this.accessKeyId = accessKeyId;
    this.secretAccessKey = secretAccessKey;
    this.sessionToken = sessionToken;
    this.service = service;
    this.region = region;
    this.cache = cache || /* @__PURE__ */ new Map();
    this.retries = retries != null ? retries : 10;
    this.initRetryMs = initRetryMs || 50;
  }
  async sign(input, init) {
    if (input instanceof Request) {
      const { method, url, headers, body } = input;
      init = Object.assign({ method, url, headers }, init);
      if (init.body == null && headers.has("Content-Type")) {
        init.body = body != null && headers.has("X-Amz-Content-Sha256") ? body : await input.clone().arrayBuffer();
      }
      input = url;
    }
    const signer = new AwsV4Signer(Object.assign({ url: input.toString() }, init, this, init && init.aws));
    const signed = Object.assign({}, init, await signer.sign());
    delete signed.aws;
    try {
      return new Request(signed.url.toString(), signed);
    } catch (e) {
      if (e instanceof TypeError) {
        return new Request(signed.url.toString(), Object.assign({ duplex: "half" }, signed));
      }
      throw e;
    }
  }
  async fetch(input, init) {
    for (let i2 = 0; i2 <= this.retries; i2++) {
      const fetched = fetch(await this.sign(input, init));
      if (i2 === this.retries) {
        return fetched;
      }
      const res = await fetched;
      if (res.status < 500 && res.status !== 429) {
        return res;
      }
      await new Promise((resolve) => setTimeout(resolve, Math.random() * this.initRetryMs * Math.pow(2, i2)));
    }
    throw new Error("An unknown error occurred, ensure retries is not negative");
  }
};
var AwsV4Signer = class {
  constructor({ method, url, headers, body, accessKeyId, secretAccessKey, sessionToken, service, region, cache, datetime, signQuery, appendSessionToken, allHeaders, singleEncode }) {
    if (url == null) throw new TypeError("url is a required option");
    if (accessKeyId == null) throw new TypeError("accessKeyId is a required option");
    if (secretAccessKey == null) throw new TypeError("secretAccessKey is a required option");
    this.method = method || (body ? "POST" : "GET");
    this.url = new URL(url);
    this.headers = new Headers(headers || {});
    this.body = body;
    this.accessKeyId = accessKeyId;
    this.secretAccessKey = secretAccessKey;
    this.sessionToken = sessionToken;
    let guessedService, guessedRegion;
    if (!service || !region) {
      [guessedService, guessedRegion] = guessServiceRegion(this.url, this.headers);
    }
    this.service = service || guessedService || "";
    this.region = region || guessedRegion || "us-east-1";
    this.cache = cache || /* @__PURE__ */ new Map();
    this.datetime = datetime || (/* @__PURE__ */ new Date()).toISOString().replace(/[:-]|\.\d{3}/g, "");
    this.signQuery = signQuery;
    this.appendSessionToken = appendSessionToken || this.service === "iotdevicegateway";
    this.headers.delete("Host");
    if (this.service === "s3" && !this.signQuery && !this.headers.has("X-Amz-Content-Sha256")) {
      this.headers.set("X-Amz-Content-Sha256", "UNSIGNED-PAYLOAD");
    }
    const params = this.signQuery ? this.url.searchParams : this.headers;
    params.set("X-Amz-Date", this.datetime);
    if (this.sessionToken && !this.appendSessionToken) {
      params.set("X-Amz-Security-Token", this.sessionToken);
    }
    this.signableHeaders = ["host", ...this.headers.keys()].filter((header) => allHeaders || !UNSIGNABLE_HEADERS.has(header)).sort();
    this.signedHeaders = this.signableHeaders.join(";");
    this.canonicalHeaders = this.signableHeaders.map((header) => header + ":" + (header === "host" ? this.url.host : (this.headers.get(header) || "").replace(/\s+/g, " "))).join("\n");
    this.credentialString = [this.datetime.slice(0, 8), this.region, this.service, "aws4_request"].join("/");
    if (this.signQuery) {
      if (this.service === "s3" && !params.has("X-Amz-Expires")) {
        params.set("X-Amz-Expires", "86400");
      }
      params.set("X-Amz-Algorithm", "AWS4-HMAC-SHA256");
      params.set("X-Amz-Credential", this.accessKeyId + "/" + this.credentialString);
      params.set("X-Amz-SignedHeaders", this.signedHeaders);
    }
    if (this.service === "s3") {
      try {
        this.encodedPath = decodeURIComponent(this.url.pathname.replace(/\+/g, " "));
      } catch (e) {
        this.encodedPath = this.url.pathname;
      }
    } else {
      this.encodedPath = this.url.pathname.replace(/\/+/g, "/");
    }
    if (!singleEncode) {
      this.encodedPath = encodeURIComponent(this.encodedPath).replace(/%2F/g, "/");
    }
    this.encodedPath = encodeRfc3986(this.encodedPath);
    const seenKeys = /* @__PURE__ */ new Set();
    this.encodedSearch = [...this.url.searchParams].filter(([k2]) => {
      if (!k2) return false;
      if (this.service === "s3") {
        if (seenKeys.has(k2)) return false;
        seenKeys.add(k2);
      }
      return true;
    }).map((pair) => pair.map((p) => encodeRfc3986(encodeURIComponent(p)))).sort(([k1, v1], [k2, v2]) => k1 < k2 ? -1 : k1 > k2 ? 1 : v1 < v2 ? -1 : v1 > v2 ? 1 : 0).map((pair) => pair.join("=")).join("&");
  }
  async sign() {
    if (this.signQuery) {
      this.url.searchParams.set("X-Amz-Signature", await this.signature());
      if (this.sessionToken && this.appendSessionToken) {
        this.url.searchParams.set("X-Amz-Security-Token", this.sessionToken);
      }
    } else {
      this.headers.set("Authorization", await this.authHeader());
    }
    return {
      method: this.method,
      url: this.url,
      headers: this.headers,
      body: this.body
    };
  }
  async authHeader() {
    return [
      "AWS4-HMAC-SHA256 Credential=" + this.accessKeyId + "/" + this.credentialString,
      "SignedHeaders=" + this.signedHeaders,
      "Signature=" + await this.signature()
    ].join(", ");
  }
  async signature() {
    const date = this.datetime.slice(0, 8);
    const cacheKey = [this.secretAccessKey, date, this.region, this.service].join();
    let kCredentials = this.cache.get(cacheKey);
    if (!kCredentials) {
      const kDate = await hmac("AWS4" + this.secretAccessKey, date);
      const kRegion = await hmac(kDate, this.region);
      const kService = await hmac(kRegion, this.service);
      kCredentials = await hmac(kService, "aws4_request");
      this.cache.set(cacheKey, kCredentials);
    }
    return buf2hex(await hmac(kCredentials, await this.stringToSign()));
  }
  async stringToSign() {
    return [
      "AWS4-HMAC-SHA256",
      this.datetime,
      this.credentialString,
      buf2hex(await hash(await this.canonicalString()))
    ].join("\n");
  }
  async canonicalString() {
    return [
      this.method.toUpperCase(),
      this.encodedPath,
      this.encodedSearch,
      this.canonicalHeaders + "\n",
      this.signedHeaders,
      await this.hexBodyHash()
    ].join("\n");
  }
  async hexBodyHash() {
    let hashHeader = this.headers.get("X-Amz-Content-Sha256") || (this.service === "s3" && this.signQuery ? "UNSIGNED-PAYLOAD" : null);
    if (hashHeader == null) {
      if (this.body && typeof this.body !== "string" && !("byteLength" in this.body)) {
        throw new Error("body must be a string, ArrayBuffer or ArrayBufferView, unless you include the X-Amz-Content-Sha256 header");
      }
      hashHeader = buf2hex(await hash(this.body || ""));
    }
    return hashHeader;
  }
};
async function hmac(key2, string) {
  const cryptoKey = await crypto.subtle.importKey(
    "raw",
    typeof key2 === "string" ? encoder2.encode(key2) : key2,
    { name: "HMAC", hash: { name: "SHA-256" } },
    false,
    ["sign"]
  );
  return crypto.subtle.sign("HMAC", cryptoKey, encoder2.encode(string));
}
async function hash(content) {
  return crypto.subtle.digest("SHA-256", typeof content === "string" ? encoder2.encode(content) : content);
}
var HEX_CHARS = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "a", "b", "c", "d", "e", "f"];
function buf2hex(arrayBuffer) {
  const buffer2 = new Uint8Array(arrayBuffer);
  let out = "";
  for (let idx = 0; idx < buffer2.length; idx++) {
    const n = buffer2[idx];
    out += HEX_CHARS[n >>> 4 & 15];
    out += HEX_CHARS[n & 15];
  }
  return out;
}
function encodeRfc3986(urlEncodedStr) {
  return urlEncodedStr.replace(/[!'()*]/g, (c) => "%" + c.charCodeAt(0).toString(16).toUpperCase());
}
function guessServiceRegion(url, headers) {
  const { hostname, pathname } = url;
  if (hostname.endsWith(".on.aws")) {
    const match2 = hostname.match(/^[^.]{1,63}\.lambda-url\.([^.]{1,63})\.on\.aws$/);
    return match2 != null ? ["lambda", match2[1] || ""] : ["", ""];
  }
  if (hostname.endsWith(".r2.cloudflarestorage.com")) {
    return ["s3", "auto"];
  }
  if (hostname.endsWith(".backblazeb2.com")) {
    const match2 = hostname.match(/^(?:[^.]{1,63}\.)?s3\.([^.]{1,63})\.backblazeb2\.com$/);
    return match2 != null ? ["s3", match2[1] || ""] : ["", ""];
  }
  const match = hostname.replace("dualstack.", "").match(/([^.]{1,63})\.(?:([^.]{0,63})\.)?amazonaws\.com(?:\.cn)?$/);
  let service = match && match[1] || "";
  let region = match && match[2];
  if (region === "us-gov") {
    region = "us-gov-west-1";
  } else if (region === "s3" || region === "s3-accelerate") {
    region = "us-east-1";
    service = "s3";
  } else if (service === "iot") {
    if (hostname.startsWith("iot.")) {
      service = "execute-api";
    } else if (hostname.startsWith("data.jobs.iot.")) {
      service = "iot-jobs-data";
    } else {
      service = pathname === "/mqtt" ? "iotdevicegateway" : "iotdata";
    }
  } else if (service === "autoscaling") {
    const targetPrefix = (headers.get("X-Amz-Target") || "").split(".")[0];
    if (targetPrefix === "AnyScaleFrontendService") {
      service = "application-autoscaling";
    } else if (targetPrefix === "AnyScaleScalingPlannerFrontendService") {
      service = "autoscaling-plans";
    }
  } else if (region == null && service.startsWith("s3-")) {
    region = service.slice(3).replace(/^fips-|^external-1/, "");
    service = "s3";
  } else if (service.endsWith("-fips")) {
    service = service.slice(0, -5);
  } else if (region && /-\d$/.test(service) && !/-\d$/.test(region)) {
    [service, region] = [region, service];
  }
  return [HOST_SERVICES[service] || service, region || ""];
}

// ../../packages/model-runtime/src/object-storage.ts
var import_ipaddr = __toESM(require_ipaddr(), 1);

// ../../node_modules/.pnpm/mime@4.1.1/node_modules/mime/dist/types/standard.js
var types = {
  "application/andrew-inset": ["ez"],
  "application/appinstaller": ["appinstaller"],
  "application/applixware": ["aw"],
  "application/appx": ["appx"],
  "application/appxbundle": ["appxbundle"],
  "application/atom+xml": ["atom"],
  "application/atomcat+xml": ["atomcat"],
  "application/atomdeleted+xml": ["atomdeleted"],
  "application/atomsvc+xml": ["atomsvc"],
  "application/atsc-dwd+xml": ["dwd"],
  "application/atsc-held+xml": ["held"],
  "application/atsc-rsat+xml": ["rsat"],
  "application/automationml-aml+xml": ["aml"],
  "application/automationml-amlx+zip": ["amlx"],
  "application/bdoc": ["bdoc"],
  "application/calendar+xml": ["xcs"],
  "application/ccxml+xml": ["ccxml"],
  "application/cdfx+xml": ["cdfx"],
  "application/cdmi-capability": ["cdmia"],
  "application/cdmi-container": ["cdmic"],
  "application/cdmi-domain": ["cdmid"],
  "application/cdmi-object": ["cdmio"],
  "application/cdmi-queue": ["cdmiq"],
  "application/cpl+xml": ["cpl"],
  "application/cu-seeme": ["cu"],
  "application/cwl": ["cwl"],
  "application/dash+xml": ["mpd"],
  "application/dash-patch+xml": ["mpp"],
  "application/davmount+xml": ["davmount"],
  "application/dicom": ["dcm"],
  "application/docbook+xml": ["dbk"],
  "application/dssc+der": ["dssc"],
  "application/dssc+xml": ["xdssc"],
  "application/ecmascript": ["ecma"],
  "application/emma+xml": ["emma"],
  "application/emotionml+xml": ["emotionml"],
  "application/epub+zip": ["epub"],
  "application/exi": ["exi"],
  "application/express": ["exp"],
  "application/fdf": ["fdf"],
  "application/fdt+xml": ["fdt"],
  "application/font-tdpfr": ["pfr"],
  "application/geo+json": ["geojson"],
  "application/gml+xml": ["gml"],
  "application/gpx+xml": ["gpx"],
  "application/gxf": ["gxf"],
  "application/gzip": ["gz"],
  "application/hjson": ["hjson"],
  "application/hyperstudio": ["stk"],
  "application/inkml+xml": ["ink", "inkml"],
  "application/ipfix": ["ipfix"],
  "application/its+xml": ["its"],
  "application/java-archive": ["jar", "war", "ear"],
  "application/java-serialized-object": ["ser"],
  "application/java-vm": ["class"],
  "application/javascript": ["*js"],
  "application/json": ["json", "map"],
  "application/json5": ["json5"],
  "application/jsonml+json": ["jsonml"],
  "application/ld+json": ["jsonld"],
  "application/lgr+xml": ["lgr"],
  "application/lost+xml": ["lostxml"],
  "application/mac-binhex40": ["hqx"],
  "application/mac-compactpro": ["cpt"],
  "application/mads+xml": ["mads"],
  "application/manifest+json": ["webmanifest"],
  "application/marc": ["mrc"],
  "application/marcxml+xml": ["mrcx"],
  "application/mathematica": ["ma", "nb", "mb"],
  "application/mathml+xml": ["mathml"],
  "application/mbox": ["mbox"],
  "application/media-policy-dataset+xml": ["mpf"],
  "application/mediaservercontrol+xml": ["mscml"],
  "application/metalink+xml": ["metalink"],
  "application/metalink4+xml": ["meta4"],
  "application/mets+xml": ["mets"],
  "application/mmt-aei+xml": ["maei"],
  "application/mmt-usd+xml": ["musd"],
  "application/mods+xml": ["mods"],
  "application/mp21": ["m21", "mp21"],
  "application/mp4": ["*mp4", "*mpg4", "mp4s", "m4p"],
  "application/msix": ["msix"],
  "application/msixbundle": ["msixbundle"],
  "application/msword": ["doc", "dot"],
  "application/mxf": ["mxf"],
  "application/n-quads": ["nq"],
  "application/n-triples": ["nt"],
  "application/node": ["cjs"],
  "application/octet-stream": [
    "bin",
    "dms",
    "lrf",
    "mar",
    "so",
    "dist",
    "distz",
    "pkg",
    "bpk",
    "dump",
    "elc",
    "deploy",
    "exe",
    "dll",
    "deb",
    "dmg",
    "iso",
    "img",
    "msi",
    "msp",
    "msm",
    "buffer"
  ],
  "application/oda": ["oda"],
  "application/oebps-package+xml": ["opf"],
  "application/ogg": ["ogx"],
  "application/omdoc+xml": ["omdoc"],
  "application/onenote": [
    "onetoc",
    "onetoc2",
    "onetmp",
    "onepkg",
    "one",
    "onea"
  ],
  "application/oxps": ["oxps"],
  "application/p2p-overlay+xml": ["relo"],
  "application/patch-ops-error+xml": ["xer"],
  "application/pdf": ["pdf"],
  "application/pgp-encrypted": ["pgp"],
  "application/pgp-keys": ["asc"],
  "application/pgp-signature": ["sig", "*asc"],
  "application/pics-rules": ["prf"],
  "application/pkcs10": ["p10"],
  "application/pkcs7-mime": ["p7m", "p7c"],
  "application/pkcs7-signature": ["p7s"],
  "application/pkcs8": ["p8"],
  "application/pkix-attr-cert": ["ac"],
  "application/pkix-cert": ["cer"],
  "application/pkix-crl": ["crl"],
  "application/pkix-pkipath": ["pkipath"],
  "application/pkixcmp": ["pki"],
  "application/pls+xml": ["pls"],
  "application/postscript": ["ai", "eps", "ps"],
  "application/provenance+xml": ["provx"],
  "application/pskc+xml": ["pskcxml"],
  "application/raml+yaml": ["raml"],
  "application/rdf+xml": ["rdf", "owl"],
  "application/reginfo+xml": ["rif"],
  "application/relax-ng-compact-syntax": ["rnc"],
  "application/resource-lists+xml": ["rl"],
  "application/resource-lists-diff+xml": ["rld"],
  "application/rls-services+xml": ["rs"],
  "application/route-apd+xml": ["rapd"],
  "application/route-s-tsid+xml": ["sls"],
  "application/route-usd+xml": ["rusd"],
  "application/rpki-ghostbusters": ["gbr"],
  "application/rpki-manifest": ["mft"],
  "application/rpki-roa": ["roa"],
  "application/rsd+xml": ["rsd"],
  "application/rss+xml": ["rss"],
  "application/rtf": ["rtf"],
  "application/sbml+xml": ["sbml"],
  "application/scvp-cv-request": ["scq"],
  "application/scvp-cv-response": ["scs"],
  "application/scvp-vp-request": ["spq"],
  "application/scvp-vp-response": ["spp"],
  "application/sdp": ["sdp"],
  "application/senml+xml": ["senmlx"],
  "application/sensml+xml": ["sensmlx"],
  "application/set-payment-initiation": ["setpay"],
  "application/set-registration-initiation": ["setreg"],
  "application/shf+xml": ["shf"],
  "application/sieve": ["siv", "sieve"],
  "application/smil+xml": ["smi", "smil"],
  "application/sparql-query": ["rq"],
  "application/sparql-results+xml": ["srx"],
  "application/sql": ["sql"],
  "application/srgs": ["gram"],
  "application/srgs+xml": ["grxml"],
  "application/sru+xml": ["sru"],
  "application/ssdl+xml": ["ssdl"],
  "application/ssml+xml": ["ssml"],
  "application/swid+xml": ["swidtag"],
  "application/tei+xml": ["tei", "teicorpus"],
  "application/thraud+xml": ["tfi"],
  "application/timestamped-data": ["tsd"],
  "application/toml": ["toml"],
  "application/trig": ["trig"],
  "application/ttml+xml": ["ttml"],
  "application/ubjson": ["ubj"],
  "application/urc-ressheet+xml": ["rsheet"],
  "application/urc-targetdesc+xml": ["td"],
  "application/voicexml+xml": ["vxml"],
  "application/wasm": ["wasm"],
  "application/watcherinfo+xml": ["wif"],
  "application/widget": ["wgt"],
  "application/winhlp": ["hlp"],
  "application/wsdl+xml": ["wsdl"],
  "application/wspolicy+xml": ["wspolicy"],
  "application/xaml+xml": ["xaml"],
  "application/xcap-att+xml": ["xav"],
  "application/xcap-caps+xml": ["xca"],
  "application/xcap-diff+xml": ["xdf"],
  "application/xcap-el+xml": ["xel"],
  "application/xcap-ns+xml": ["xns"],
  "application/xenc+xml": ["xenc"],
  "application/xfdf": ["xfdf"],
  "application/xhtml+xml": ["xhtml", "xht"],
  "application/xliff+xml": ["xlf"],
  "application/xml": ["xml", "xsl", "xsd", "rng"],
  "application/xml-dtd": ["dtd"],
  "application/xop+xml": ["xop"],
  "application/xproc+xml": ["xpl"],
  "application/xslt+xml": ["*xsl", "xslt"],
  "application/xspf+xml": ["xspf"],
  "application/xv+xml": ["mxml", "xhvml", "xvml", "xvm"],
  "application/yang": ["yang"],
  "application/yin+xml": ["yin"],
  "application/zip": ["zip"],
  "application/zip+dotlottie": ["lottie"],
  "audio/3gpp": ["*3gpp"],
  "audio/aac": ["adts", "aac"],
  "audio/adpcm": ["adp"],
  "audio/amr": ["amr"],
  "audio/basic": ["au", "snd"],
  "audio/midi": ["mid", "midi", "kar", "rmi"],
  "audio/mobile-xmf": ["mxmf"],
  "audio/mp3": ["*mp3"],
  "audio/mp4": ["m4a", "mp4a", "m4b"],
  "audio/mpeg": ["mpga", "mp2", "mp2a", "mp3", "m2a", "m3a"],
  "audio/ogg": ["oga", "ogg", "spx", "opus"],
  "audio/s3m": ["s3m"],
  "audio/silk": ["sil"],
  "audio/wav": ["wav"],
  "audio/wave": ["*wav"],
  "audio/webm": ["weba"],
  "audio/xm": ["xm"],
  "font/collection": ["ttc"],
  "font/otf": ["otf"],
  "font/ttf": ["ttf"],
  "font/woff": ["woff"],
  "font/woff2": ["woff2"],
  "image/aces": ["exr"],
  "image/apng": ["apng"],
  "image/avci": ["avci"],
  "image/avcs": ["avcs"],
  "image/avif": ["avif"],
  "image/bmp": ["bmp", "dib"],
  "image/cgm": ["cgm"],
  "image/dicom-rle": ["drle"],
  "image/dpx": ["dpx"],
  "image/emf": ["emf"],
  "image/fits": ["fits"],
  "image/g3fax": ["g3"],
  "image/gif": ["gif"],
  "image/heic": ["heic"],
  "image/heic-sequence": ["heics"],
  "image/heif": ["heif"],
  "image/heif-sequence": ["heifs"],
  "image/hej2k": ["hej2"],
  "image/ief": ["ief"],
  "image/jaii": ["jaii"],
  "image/jais": ["jais"],
  "image/jls": ["jls"],
  "image/jp2": ["jp2", "jpg2"],
  "image/jpeg": ["jpg", "jpeg", "jpe"],
  "image/jph": ["jph"],
  "image/jphc": ["jhc"],
  "image/jpm": ["jpm", "jpgm"],
  "image/jpx": ["jpx", "jpf"],
  "image/jxl": ["jxl"],
  "image/jxr": ["jxr"],
  "image/jxra": ["jxra"],
  "image/jxrs": ["jxrs"],
  "image/jxs": ["jxs"],
  "image/jxsc": ["jxsc"],
  "image/jxsi": ["jxsi"],
  "image/jxss": ["jxss"],
  "image/ktx": ["ktx"],
  "image/ktx2": ["ktx2"],
  "image/pjpeg": ["jfif"],
  "image/png": ["png"],
  "image/sgi": ["sgi"],
  "image/svg+xml": ["svg", "svgz"],
  "image/t38": ["t38"],
  "image/tiff": ["tif", "tiff"],
  "image/tiff-fx": ["tfx"],
  "image/webp": ["webp"],
  "image/wmf": ["wmf"],
  "message/disposition-notification": ["disposition-notification"],
  "message/global": ["u8msg"],
  "message/global-delivery-status": ["u8dsn"],
  "message/global-disposition-notification": ["u8mdn"],
  "message/global-headers": ["u8hdr"],
  "message/rfc822": ["eml", "mime", "mht", "mhtml"],
  "model/3mf": ["3mf"],
  "model/gltf+json": ["gltf"],
  "model/gltf-binary": ["glb"],
  "model/iges": ["igs", "iges"],
  "model/jt": ["jt"],
  "model/mesh": ["msh", "mesh", "silo"],
  "model/mtl": ["mtl"],
  "model/obj": ["obj"],
  "model/prc": ["prc"],
  "model/step": ["step", "stp", "stpnc", "p21", "210"],
  "model/step+xml": ["stpx"],
  "model/step+zip": ["stpz"],
  "model/step-xml+zip": ["stpxz"],
  "model/stl": ["stl"],
  "model/u3d": ["u3d"],
  "model/vrml": ["wrl", "vrml"],
  "model/x3d+binary": ["*x3db", "x3dbz"],
  "model/x3d+fastinfoset": ["x3db"],
  "model/x3d+vrml": ["*x3dv", "x3dvz"],
  "model/x3d+xml": ["x3d", "x3dz"],
  "model/x3d-vrml": ["x3dv"],
  "text/cache-manifest": ["appcache", "manifest"],
  "text/calendar": ["ics", "ifb"],
  "text/coffeescript": ["coffee", "litcoffee"],
  "text/css": ["css"],
  "text/csv": ["csv"],
  "text/html": ["html", "htm", "shtml"],
  "text/jade": ["jade"],
  "text/javascript": ["js", "mjs"],
  "text/jsx": ["jsx"],
  "text/less": ["less"],
  "text/markdown": ["md", "markdown"],
  "text/mathml": ["mml"],
  "text/mdx": ["mdx"],
  "text/n3": ["n3"],
  "text/plain": ["txt", "text", "conf", "def", "list", "log", "in", "ini"],
  "text/richtext": ["rtx"],
  "text/rtf": ["*rtf"],
  "text/sgml": ["sgml", "sgm"],
  "text/shex": ["shex"],
  "text/slim": ["slim", "slm"],
  "text/spdx": ["spdx"],
  "text/stylus": ["stylus", "styl"],
  "text/tab-separated-values": ["tsv"],
  "text/troff": ["t", "tr", "roff", "man", "me", "ms"],
  "text/turtle": ["ttl"],
  "text/uri-list": ["uri", "uris", "urls"],
  "text/vcard": ["vcard"],
  "text/vtt": ["vtt"],
  "text/wgsl": ["wgsl"],
  "text/xml": ["*xml"],
  "text/yaml": ["yaml", "yml"],
  "video/3gpp": ["3gp", "3gpp"],
  "video/3gpp2": ["3g2"],
  "video/h261": ["h261"],
  "video/h263": ["h263"],
  "video/h264": ["h264"],
  "video/iso.segment": ["m4s"],
  "video/jpeg": ["jpgv"],
  "video/jpm": ["*jpm", "*jpgm"],
  "video/mj2": ["mj2", "mjp2"],
  "video/mp2t": ["ts", "m2t", "m2ts", "mts"],
  "video/mp4": ["mp4", "mp4v", "mpg4"],
  "video/mpeg": ["mpeg", "mpg", "mpe", "m1v", "m2v"],
  "video/ogg": ["ogv"],
  "video/quicktime": ["qt", "mov"],
  "video/webm": ["webm"]
};
Object.freeze(types);
var standard_default = types;

// ../../node_modules/.pnpm/mime@4.1.1/node_modules/mime/dist/src/Mime.js
var __classPrivateFieldGet = function(receiver, state, kind, f) {
  if (kind === "a" && !f) throw new TypeError("Private accessor was defined without a getter");
  if (typeof state === "function" ? receiver !== state || !f : !state.has(receiver)) throw new TypeError("Cannot read private member from an object whose class did not declare it");
  return kind === "m" ? f : kind === "a" ? f.call(receiver) : f ? f.value : state.get(receiver);
};
var _Mime_extensionToType;
var _Mime_typeToExtension;
var _Mime_typeToExtensions;
var Mime = class {
  constructor(...args) {
    _Mime_extensionToType.set(this, /* @__PURE__ */ new Map());
    _Mime_typeToExtension.set(this, /* @__PURE__ */ new Map());
    _Mime_typeToExtensions.set(this, /* @__PURE__ */ new Map());
    for (const arg of args) {
      this.define(arg);
    }
  }
  define(typeMap, force = false) {
    for (let [type, extensions2] of Object.entries(typeMap)) {
      type = type.toLowerCase();
      extensions2 = extensions2.map((ext) => ext.toLowerCase());
      if (!__classPrivateFieldGet(this, _Mime_typeToExtensions, "f").has(type)) {
        __classPrivateFieldGet(this, _Mime_typeToExtensions, "f").set(type, /* @__PURE__ */ new Set());
      }
      const allExtensions = __classPrivateFieldGet(this, _Mime_typeToExtensions, "f").get(type);
      let first = true;
      for (let extension of extensions2) {
        const starred = extension.startsWith("*");
        extension = starred ? extension.slice(1) : extension;
        allExtensions?.add(extension);
        if (first) {
          __classPrivateFieldGet(this, _Mime_typeToExtension, "f").set(type, extension);
        }
        first = false;
        if (starred)
          continue;
        const currentType = __classPrivateFieldGet(this, _Mime_extensionToType, "f").get(extension);
        if (currentType && currentType != type && !force) {
          throw new Error(`"${type} -> ${extension}" conflicts with "${currentType} -> ${extension}". Pass \`force=true\` to override this definition.`);
        }
        __classPrivateFieldGet(this, _Mime_extensionToType, "f").set(extension, type);
      }
    }
    return this;
  }
  getType(path13) {
    if (typeof path13 !== "string")
      return null;
    const last = path13.replace(/^.*[/\\]/s, "").toLowerCase();
    const ext = last.replace(/^.*\./s, "").toLowerCase();
    const hasPath = last.length < path13.length;
    const hasDot = ext.length < last.length - 1;
    if (!hasDot && hasPath)
      return null;
    return __classPrivateFieldGet(this, _Mime_extensionToType, "f").get(ext) ?? null;
  }
  getExtension(type) {
    if (typeof type !== "string")
      return null;
    type = type?.split?.(";")[0];
    return (type && __classPrivateFieldGet(this, _Mime_typeToExtension, "f").get(type.trim().toLowerCase())) ?? null;
  }
  getAllExtensions(type) {
    if (typeof type !== "string")
      return null;
    type = type.split(";")[0].trim().toLowerCase();
    return __classPrivateFieldGet(this, _Mime_typeToExtensions, "f").get(type) ?? null;
  }
  _freeze() {
    this.define = () => {
      throw new Error("define() not allowed for built-in Mime objects. See https://github.com/broofa/mime/blob/main/README.md#custom-mime-instances");
    };
    Object.freeze(this);
    for (const extensions2 of __classPrivateFieldGet(this, _Mime_typeToExtensions, "f").values()) {
      Object.freeze(extensions2);
    }
    return this;
  }
  _getTestState() {
    return {
      types: __classPrivateFieldGet(this, _Mime_extensionToType, "f"),
      extensions: __classPrivateFieldGet(this, _Mime_typeToExtension, "f")
    };
  }
};
_Mime_extensionToType = /* @__PURE__ */ new WeakMap(), _Mime_typeToExtension = /* @__PURE__ */ new WeakMap(), _Mime_typeToExtensions = /* @__PURE__ */ new WeakMap();
var Mime_default = Mime;

// ../../node_modules/.pnpm/mime@4.1.1/node_modules/mime/dist/src/index_lite.js
var index_lite_default = new Mime_default(standard_default)._freeze();

// ../../node_modules/.pnpm/nanoid@5.1.16/node_modules/nanoid/index.js
import { webcrypto as crypto2 } from "node:crypto";

// ../../node_modules/.pnpm/nanoid@5.1.16/node_modules/nanoid/url-alphabet/index.js
var urlAlphabet = "useandom-26T198340PX75pxJACKVERYMINDBUSHWOLF_GQZbfghjklqvwyzrict";

// ../../node_modules/.pnpm/nanoid@5.1.16/node_modules/nanoid/index.js
var POOL_SIZE_MULTIPLIER = 128;
var pool;
var poolOffset;
function fillPool(bytes) {
  if (bytes < 0) throw new RangeError("Wrong ID size");
  try {
    if (!pool || pool.length < bytes) {
      pool = Buffer.allocUnsafe(bytes * POOL_SIZE_MULTIPLIER);
      crypto2.getRandomValues(pool);
      poolOffset = 0;
    } else if (poolOffset + bytes > pool.length) {
      crypto2.getRandomValues(pool);
      poolOffset = 0;
    }
  } catch (e) {
    pool = void 0;
    throw e;
  }
  poolOffset += bytes;
}
function nanoid(size = 21) {
  fillPool(size |= 0);
  let id4 = "";
  for (let i2 = poolOffset - size; i2 < poolOffset; i2++) {
    id4 += urlAlphabet[pool[i2] & 63];
  }
  return id4;
}

// ../../packages/model-runtime/src/object-storage.ts
function isPublicMediaUrl(source) {
  if (!URL.canParse(source)) return false;
  const url = new URL(source);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) return false;
  const host = url.hostname.replace(/^\[|\]$/g, "");
  if (import_ipaddr.default.isValid(host)) return import_ipaddr.default.process(host).range() === "unicast";
  return host.includes(".") && !/(^|\.)(localhost|local|localdomain|internal|lan|test|invalid)\.?$/.test(host);
}
async function uploadPublicMedia(source, storage, toBlob, mapUrl, signal) {
  signal?.throwIfAborted();
  if (typeof source === "string" && isPublicMediaUrl(source)) return source;
  if (!storage.endpoint || !storage.region || !storage.bucket || !storage.accessKeyId || !storage.secretAccessKey || !storage.publicBaseUrl) {
    throw new Error("SCRIPT_STORAGE_REQUIRED");
  }
  if (!isPublicMediaUrl(storage.publicBaseUrl)) throw new Error("SCRIPT_STORAGE_PUBLIC_URL_REQUIRED");
  if (!URL.canParse(storage.endpoint) || !["http:", "https:"].includes(new URL(storage.endpoint).protocol)) {
    throw new Error("SCRIPT_STORAGE_UPLOAD_FAILED");
  }
  try {
    const blob = await toBlob(source);
    const extension = blob.type === "audio/mpeg" ? "mp3" : index_lite_default.getExtension(blob.type);
    const key2 = "references/" + nanoid() + (extension ? "." + extension : "");
    const target = new URL(storage.endpoint);
    if (storage.forcePathStyle) {
      target.pathname = target.pathname.replace(/\/$/, "") + "/" + encodeURIComponent(storage.bucket) + "/" + key2;
    } else {
      target.hostname = storage.bucket + "." + target.hostname;
      target.pathname = target.pathname.replace(/\/$/, "") + "/" + key2;
    }
    const client = new AwsClient({
      accessKeyId: storage.accessKeyId,
      secretAccessKey: storage.secretAccessKey,
      service: "s3",
      region: storage.region
    });
    const body = await blob.arrayBuffer();
    const signed = await client.sign(target.href, {
      method: "PUT",
      headers: { "Content-Type": blob.type },
      body,
      signal
    });
    const response = await fetch(mapUrl(signed.url), {
      method: "PUT",
      headers: signed.headers,
      body,
      signal
    });
    if (!response.ok) throw new Error("Object upload failed");
    const publicUrl = new URL(storage.publicBaseUrl);
    publicUrl.pathname = publicUrl.pathname.replace(/\/$/, "") + "/" + key2;
    return publicUrl.href;
  } catch (error) {
    signal?.throwIfAborted();
    throw new Error("SCRIPT_STORAGE_UPLOAD_FAILED", { cause: error });
  }
}

// ../../packages/shared/src/channels.ts
import { z as z13 } from "zod";

// ../../packages/shared/src/utils/sha256.ts
async function sha256(bytes) {
  const hash2 = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return Array.from(hash2, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

// ../../packages/shared/src/models.ts
var modelCapabilities = ["image", "video", "text", "audio"];

// ../../packages/shared/src/channels.ts
function modelConnectionFingerprint(token, channel, group) {
  return sha256(new TextEncoder().encode(JSON.stringify([token, channel.id, channel.baseUrl, group.id, group.apiKey])).buffer);
}
var channelsSchema = z13.array(z13.object({
  id: z13.string(),
  name: z13.string(),
  baseUrl: z13.string(),
  groups: z13.array(z13.object({
    id: z13.string(),
    name: z13.string(),
    apiKey: z13.string(),
    hasApiKey: z13.boolean().optional(),
    models: z13.array(z13.object({
      name: z13.string(),
      capability: z13.enum(modelCapabilities),
      scriptId: z13.string().optional(),
      agentSettings: z13.object({ contextWindow: z13.number().optional(), reasoningEffort: z13.enum(["auto", "low", "medium", "high", "xhigh"]).optional(), autoCompact: z13.boolean().optional() }).optional()
    }))
  }))
}));

// ../../packages/server/src/models/channels.ts
function publicChannels(channels) {
  return channels.map((channel) => ({ ...channel, groups: channel.groups.map((group) => ({ ...group, apiKey: "", hasApiKey: Boolean(group.apiKey) })) }));
}
async function saveChannels(storage, channels, clientId) {
  const previous = await storage.read("privateChannels", "channels");
  const value = channels.map((channel) => ({ ...channel, groups: channel.groups.map((group) => {
    const saved = previous?.value?.find((item) => item.id === channel.id)?.groups.find((item) => item.id === group.id);
    if (!group.apiKey && group.hasApiKey && !saved?.apiKey) throw new StorageError("STORAGE_INVALID");
    return { ...group, apiKey: group.apiKey || (group.hasApiKey ? saved.apiKey : ""), hasApiKey: void 0 };
  }) }));
  await storage.save("privateChannels", "channels", value, clientId);
  return { channels: publicChannels(value) };
}
async function findChannelGroup(storage, groupId) {
  const record2 = await storage.read("privateChannels", "channels");
  for (const channel of record2?.value ?? []) {
    const group = channel.groups.find((item) => item.id === groupId);
    if (group) return { channel, group };
  }
  throw new Error("MODEL_CONFIG_MISSING");
}

// ../../packages/server/src/models/execute.ts
async function executeModel2(storage, request2, signal, onText, { taskId, remote, onUpstream } = {}) {
  if (remote && (!taskId || !remote.channelFingerprint)) throw new ModelExecutionError("MODEL_LOCAL_VIDEO_CONNECTION_UNVERIFIED");
  const { channel, group } = await findChannelGroup(storage, request2.call.groupId);
  if (remote && remote.channelFingerprint !== await modelConnectionFingerprint(taskId, channel, group)) throw new ModelExecutionError("MODEL_VIDEO_CONNECTION_CHANGED");
  const model = group.models.find((item) => item.name === request2.call.model);
  if (!model || !group.apiKey || !channel.baseUrl) throw new ModelExecutionError("MODEL_CONFIG_MISSING");
  const capability = request2.action === "video-query" ? "video" : request2.action;
  if (model.capability !== capability || request2.action !== "video-query" && model.scriptId !== request2.call.scriptId) throw new ModelExecutionError("MODEL_CONFIG_MISSING");
  const config2 = { ...request2.call, baseUrl: channel.baseUrl, apiKey: group.apiKey, agentSettings: model.agentSettings };
  const workspace = await storage.read("privateConfig", "workspace");
  const toBlob = async (source) => {
    signal.throwIfAborted();
    if (source instanceof Blob) return source;
    if (source.startsWith("asset:")) {
      const url = new URL(source);
      if (!["images", "media"].includes(url.hostname)) throw new ModelExecutionError("MODEL_REFERENCE_MISSING");
      const asset2 = await storage.openAsset(url.hostname, decodeURIComponent(url.pathname.slice(1)));
      if (!asset2) throw new ModelExecutionError("MODEL_REFERENCE_MISSING");
      try {
        return new Blob([await asset2.handle.readFile({ signal })], { type: asset2.mime });
      } finally {
        await asset2.handle.close();
      }
    }
    const response = await fetch(source, { signal });
    if (!response.ok) throw new ModelExecutionError("MODEL_REFERENCE_MISSING");
    return response.blob();
  };
  const toDataUrl = async (source) => {
    if (typeof source === "string" && source.startsWith("data:")) return source;
    const blob = await toBlob(source);
    return `data:${blob.type};base64,${Buffer.from(await blob.arrayBuffer()).toString("base64")}`;
  };
  const sourceUrl = (source) => {
    if ("collection" in source) return `asset://${source.collection}/${encodeURIComponent(source.key)}`;
    if (!["http:", "https:"].includes(new URL(source.url).protocol)) throw new ModelExecutionError("MODEL_REFERENCE_MISSING");
    return source.url;
  };
  const host = {
    mapUrl: (url) => url,
    toBlob,
    toDataUrl,
    toPublicUrl: async (source) => {
      if (!workspace?.value) throw new ModelExecutionError("SCRIPT_STORAGE_REQUIRED");
      return uploadPublicMedia(source, workspace.value.objectStorage, toBlob, (url) => url, signal);
    }
  };
  const saveMedia = async (sources, collection, prefix) => {
    signal.throwIfAborted();
    const files = sources.map(() => ({ collection, key: `${prefix}:${randomUUID4()}` }));
    const results2 = await Promise.allSettled(sources.map(async (source, index) => {
      let blob;
      try {
        blob = await toBlob(source);
      } catch {
        signal.throwIfAborted();
        throw new ModelExecutionError("MODEL_RESULT_MISSING");
      }
      if (!blob.size || blob.type.includes("json") || blob.type.startsWith("text/")) throw new ModelExecutionError("MODEL_RESULT_MISSING");
      const bytes = Buffer.from(await blob.arrayBuffer());
      signal.throwIfAborted();
      const file2 = files[index];
      await storage.saveAsset(collection, file2.key, Readable2.from(bytes), blob.type, "models");
      return { ...file2, mimeType: blob.type };
    }));
    signal.throwIfAborted();
    return results2.map((item) => {
      if (item.status === "rejected") throw item.reason;
      return item.value;
    });
  };
  const run3 = { config: config2, signal, onDelta: onText, onUpstream: request2.action === "text" ? void 0 : onUpstream };
  if (request2.action === "video-query") {
    if (!remote) throw new ModelExecutionError("MODEL_TASK_MISSING");
    const state = await executeModel({ ...run3, action: "video-query", call: remote.call, taskId: remote.upstreamId }, host);
    if (state.status === "pending") return { pending: true };
    if (state.status === "failed") throw new ModelExecutionError("MODEL_TASK_FAILED", state.message);
    const [file2] = await saveMedia([state.result.blob || state.result.url], "media", "video");
    return file2;
  }
  if (request2.action === "video" && !taskId) throw new ModelExecutionError("MODEL_TASK_CONFLICT");
  const inputs = async () => ({
    images: request2.images?.map(sourceUrl),
    videos: request2.videos?.map(sourceUrl),
    audios: request2.audios?.map(sourceUrl),
    messages: await Promise.all((request2.messages || []).map(async (message2) => ({
      role: message2.role,
      content: typeof message2.content === "string" ? message2.content : await Promise.all(message2.content.map(async (part) => part.type === "text" ? part : { type: "image_url", image_url: { url: "collection" in part.image_url ? await toDataUrl(sourceUrl(part.image_url)) : sourceUrl(part.image_url) } }))
    })))
  });
  const generation = { ...run3, call: request2.call, prompt: request2.prompt, options: request2.options, inputs };
  if (request2.action === "image") return saveMedia(await executeModel({ ...generation, action: "image" }, host), "images", "image");
  if (request2.action === "text") return executeModel({ ...generation, action: "text" }, host);
  if (request2.action === "audio") {
    const [file2] = await saveMedia([await executeModel({ ...generation, action: "audio" }, host)], "media", "audio");
    return file2;
  }
  const video = await executeModel({ ...generation, action: "video" }, host);
  if ("id" in video) return { upstreamId: video.id, channelFingerprint: await modelConnectionFingerprint(taskId, channel, group), call: request2.call };
  const [file] = await saveMedia([video.result.blob || video.result.url], "media", "video");
  return file;
}

// ../../packages/server/src/models/tasks.ts
function modelErrorInfo(error) {
  const mapped = toModelError(error);
  const { code, detail } = mapped instanceof ModelExecutionError ? mapped : new ModelExecutionError("MODEL_FAILED");
  logger.warn("Model execution failed", { name: error instanceof Error ? error.name : "Error", code });
  return { code, message: detail };
}
var ModelTasks = class {
  constructor(storage) {
    this.storage = storage;
    this.ready = this.restore();
  }
  storage;
  workers = /* @__PURE__ */ new Map();
  opening = /* @__PURE__ */ new Map();
  closing = false;
  writeFailures = /* @__PURE__ */ new Set();
  observers = /* @__PURE__ */ new Map();
  ready;
  async restore() {
    for (const row of await this.storage.list("task")) {
      const record2 = row.value;
      const { status, code } = record2.snapshot;
      if (record2.remote && !record2.remote.channelFingerprint && (status === "running" || status === "paused")) {
        if (status !== "paused" || code !== "MODEL_LOCAL_VIDEO_CONNECTION_UNVERIFIED") await this.storage.save("task", row.key, { ...record2, snapshot: { ...record2.snapshot, status: "paused", code: "MODEL_LOCAL_VIDEO_CONNECTION_UNVERIFIED", updatedAt: Date.now(), revision: randomUUID5() } }, "models");
        continue;
      }
      const resumable = status === "paused" && code === "MODEL_TASK_PAUSED" && record2.remote?.channelFingerprint;
      if (status !== "running" && !resumable) continue;
      if (record2.remote) this.launch(record2);
      else await this.storage.save("task", row.key, { ...record2, snapshot: { ...record2.snapshot, status: "interrupted", code: "MODEL_TASK_INTERRUPTED", updatedAt: Date.now(), revision: randomUUID5() } }, "models");
    }
  }
  async submit(taskId, request2, target) {
    await this.ready;
    if (this.closing) throw new ModelExecutionError("MODEL_UNAVAILABLE");
    if (request2.action === "video-query") throw new ModelExecutionError("MODEL_CONFIG_MISSING");
    const fingerprint = createHash3("sha256").update(JSON.stringify([request2, target])).digest("hex");
    const opening = this.opening.get(taskId);
    if (opening) await opening;
    const action = request2.action;
    const create = async () => {
      const existing = await this.storage.read("task", taskId);
      if (existing?.value) {
        if (existing.value.fingerprint !== fingerprint) throw new ModelExecutionError("MODEL_TASK_CONFLICT");
        return existing.value.snapshot;
      }
      const createdAt = Date.now();
      const snapshot = { taskId, action, status: "running", model: request2.call.model, target, createdAt, updatedAt: createdAt, revision: randomUUID5() };
      const record2 = { snapshot, fingerprint };
      await this.storage.save("task", taskId, record2, "models");
      this.launch(record2, request2);
      return snapshot;
    };
    const pending = create();
    this.opening.set(taskId, pending);
    try {
      return await pending;
    } finally {
      if (this.opening.get(taskId) === pending) this.opening.delete(taskId);
    }
  }
  launch(record2, request2) {
    const { taskId } = record2.snapshot;
    const active = this.workers.get(taskId);
    if (active || this.closing) return active?.started;
    const controller = new AbortController();
    const { signal } = controller;
    const save = async (patch) => {
      const snapshot = { ...record2.snapshot, ...patch, updatedAt: Date.now(), revision: randomUUID5() };
      await this.storage.save("task", taskId, { ...record2, snapshot }, "models");
      record2.snapshot = snapshot;
      for (const wake of this.observers.get(taskId) ?? []) wake();
    };
    const started = request2 ? Promise.resolve() : save({ status: "running", code: void 0, message: void 0 });
    const run3 = async () => {
      let pendingWrite = Promise.resolve();
      let latestText = record2.snapshot.text;
      const upstream = [];
      const onText = (text2) => {
        latestText = text2;
        pendingWrite = pendingWrite.then(async () => {
          if (latestText !== record2.snapshot.text) await save({ text: latestText });
        });
        void pendingWrite.catch(() => {
        });
      };
      try {
        await started;
        if (request2) {
          const result2 = await executeModel2(this.storage, request2, signal, onText, { taskId, onUpstream: (entry) => upstream.push(entry) });
          await pendingWrite;
          if (typeof result2 === "object" && "upstreamId" in result2) {
            record2.remote = result2;
            await save({ upstream });
          } else {
            if (typeof result2 === "object" && "pending" in result2) throw new ModelExecutionError("MODEL_RESULT_MISSING");
            await save({ status: "completed", result: result2, upstream });
            return;
          }
        }
        const remote = record2.remote;
        let retryMs = 2500;
        while (!signal.aborted) {
          try {
            const result2 = await executeModel2(this.storage, { action: "video-query", call: remote.call }, signal, onText, { taskId, remote });
            if (typeof result2 === "object" && "collection" in result2) {
              await save({ status: "completed", result: result2 });
              return;
            }
            retryMs = 2500;
          } catch (error) {
            signal.throwIfAborted();
            const transient = ["MODEL_NETWORK", "MODEL_TIMEOUT", "MODEL_BAD_GATEWAY", "MODEL_BUSY", "MODEL_PROXY", "MODEL_UNAVAILABLE"];
            if (!transient.includes(toModelError(error).code)) throw error;
            retryMs = Math.min(retryMs * 2, 15000);
          }
          await delay(retryMs, void 0, { signal });
        }
        signal.throwIfAborted();
      } catch (error) {
        await pendingWrite.catch(() => {
        });
        if (signal.aborted) {
          if (this.closing && record2.remote) return;
          await save(this.closing ? { status: "interrupted", code: "MODEL_TASK_INTERRUPTED" } : { status: "cancelled", code: "MODEL_TASK_CANCELLED" });
        } else {
          const { code, message: message2 } = modelErrorInfo(error);
          const pauseCode = code === "MODEL_VIDEO_CONNECTION_CHANGED" || code === "MODEL_LOCAL_VIDEO_CONNECTION_UNVERIFIED" ? code : "MODEL_TASK_PAUSED";
          await save(record2.remote && code !== "MODEL_TASK_FAILED" ? { status: "paused", code: pauseCode, message: void 0 } : { status: "failed", code, message: message2, ...request2 && { upstream } });
        }
      }
    };
    const done = run3().catch((error) => {
      this.writeFailures.add(taskId);
      for (const wake of this.observers.get(taskId) ?? []) wake();
      logger.error("Task could not be saved", { taskId, error });
    }).finally(() => this.workers.delete(taskId));
    this.workers.set(taskId, { controller, started, done });
    return started;
  }
  async read(taskId, after, signal) {
    await this.ready;
    let wake;
    const changed = new Promise((resolve) => {
      wake = resolve;
    });
    const observers = this.observers.get(taskId) ?? /* @__PURE__ */ new Set();
    this.observers.set(taskId, observers);
    observers.add(wake);
    signal.addEventListener("abort", wake, { once: true });
    const heartbeat = setTimeout(wake, 15000);
    try {
      signal.throwIfAborted();
      const row = await this.storage.read("task", taskId);
      if (!row?.value) throw new ModelExecutionError("MODEL_TASK_MISSING");
      if (this.writeFailures.has(taskId)) throw new ModelExecutionError("MODEL_UNAVAILABLE");
      const task = row.value.snapshot;
      if (task.status !== "running" || task.revision !== after) return task;
      await changed;
      signal.throwIfAborted();
      if (this.writeFailures.has(taskId)) throw new ModelExecutionError("MODEL_UNAVAILABLE");
      return (await this.storage.read("task", taskId)).value.snapshot;
    } finally {
      clearTimeout(heartbeat);
      observers.delete(wake);
      if (!observers.size) this.observers.delete(taskId);
      signal.removeEventListener("abort", wake);
    }
  }
  async resume(taskId) {
    await this.ready;
    const row = await this.storage.read("task", taskId);
    if (!row?.value) throw new ModelExecutionError("MODEL_TASK_MISSING");
    if (row.value.snapshot.status === "paused" && row.value.remote?.channelFingerprint) {
      await this.workers.get(taskId)?.done;
      const latest = await this.storage.read("task", taskId);
      if (latest?.value?.snapshot.status === "paused") await this.launch(latest.value);
    }
  }
  async cancel(taskId) {
    await this.ready;
    await this.opening.get(taskId);
    const worker = this.workers.get(taskId);
    worker?.controller.abort();
    await worker?.done;
  }
  async close() {
    this.closing = true;
    await this.ready;
    await Promise.allSettled(this.opening.values());
    for (const worker of this.workers.values()) worker.controller.abort();
    await Promise.allSettled([...this.workers.values()].map((worker) => worker.done));
  }
};

// ../../packages/server/src/index.ts
import { access } from "node:fs/promises";
import path11 from "node:path";
import { createServer } from "node:http";

// ../../packages/server/src/canvas/session.ts
import crypto3 from "node:crypto";

// ../../packages/shared/src/canvas/tools/schemas.ts
import { z as z14 } from "zod";
var recordSchema = z14.record(z14.unknown());
var positionSchema2 = z14.object({ x: z14.number(), y: z14.number() });
var viewportSchema = z14.object({ x: z14.number(), y: z14.number(), k: z14.number() });
var nodeTypeSchema = z14.enum(["image", "text", "video", "audio", "group"]);
var nodePatchSchema2 = z14.object({ title: z14.string().optional(), position: positionSchema2.optional(), width: z14.number().optional(), height: z14.number().optional(), metadata: recordSchema.optional() }).strict();
var generationModeSchema2 = z14.enum(["text", "image", "video", "audio"]);
var moveNodesSchema = z14.object({ items: z14.array(z14.object({ id: z14.string(), x: z14.number().optional(), y: z14.number().optional(), dx: z14.number().optional(), dy: z14.number().optional() })).min(1) });
var groupNodesSchema = z14.object({ ids: z14.array(z14.string()).min(1), title: z14.string().optional() });
var ungroupNodesSchema = z14.object({ ids: z14.array(z14.string()).min(1) });
var groupMembersSchema = z14.object({ groupId: z14.string(), nodeIds: z14.array(z14.string()) });
var toolNames = [
  "canvas_get_state",
  "canvas_get_nodes",
  "canvas_list_models",
  "canvas_apply_ops",
  "canvas_list_references",
  "canvas_insert_media",
  "canvas_view_image",
  "canvas_render_episode",
  "canvas_create_text_nodes",
  "canvas_create_generation_flow",
  "generation_get_status",
  "prompts_search",
  "assets_list",
  "assets_add"
];
var canvasOpSchema = z14.discriminatedUnion("type", [
  z14.object({ type: z14.literal("add_node"), nodeType: nodeTypeSchema.optional(), id: z14.string().optional(), title: z14.string().optional(), x: z14.number().optional(), y: z14.number().optional(), width: z14.number().optional(), height: z14.number().optional(), position: positionSchema2.optional(), metadata: recordSchema.optional() }).passthrough(),
  z14.object({ type: z14.literal("update_node"), id: z14.string(), patch: nodePatchSchema2.optional(), metadata: recordSchema.optional() }).passthrough(),
  moveNodesSchema.extend({ type: z14.literal("move_nodes") }),
  groupNodesSchema.extend({ type: z14.literal("group_nodes"), id: z14.string().optional() }),
  ungroupNodesSchema.extend({ type: z14.literal("ungroup_nodes") }),
  groupMembersSchema.extend({ type: z14.literal("set_group_members") }),
  z14.object({ type: z14.literal("delete_node"), id: z14.string().optional(), ids: z14.array(z14.string()).optional() }).passthrough(),
  z14.object({ type: z14.literal("delete_connections"), id: z14.string().optional(), ids: z14.array(z14.string()).optional(), all: z14.boolean().optional() }).passthrough(),
  z14.object({ type: z14.literal("connect_nodes"), id: z14.string().optional(), fromNodeId: z14.string(), toNodeId: z14.string(), role: referenceRoleSchema.optional() }).passthrough(),
  z14.object({ type: z14.literal("set_reference_role"), id: z14.string(), role: referenceRoleSchema, reason: connectionSchema.shape.roleReason }).strict(),
  z14.object({ type: z14.literal("set_viewport"), viewport: viewportSchema }).passthrough(),
  z14.object({ type: z14.literal("select_nodes"), ids: z14.array(z14.string()) }).passthrough(),
  z14.object({ type: z14.literal("run_generation"), nodeId: z14.string(), mode: generationModeSchema2.optional(), prompt: z14.string().optional() }).passthrough()
]);
var textNodeSchema = z14.object({
  text: z14.string(),
  title: z14.string().optional(),
  x: z14.number().optional(),
  y: z14.number().optional(),
  width: z14.number().optional(),
  height: z14.number().optional()
});
var generationOptionsSchema = z14.object({
  model: z14.string().optional(),
  size: z14.string().optional(),
  quality: z14.string().optional(),
  count: z14.number().optional(),
  seconds: z14.string().optional(),
  vquality: z14.string().optional(),
  generateAudio: z14.string().optional(),
  watermark: z14.string().optional(),
  videoMode: z14.string().optional(),
  audioVoice: z14.string().optional(),
  audioFormat: z14.string().optional(),
  audioSpeed: z14.string().optional(),
  audioInstructions: z14.string().optional()
});
var generationFlowSchema = z14.object({
  prompt: z14.string(),
  title: z14.string().optional(),
  x: z14.number().optional(),
  y: z14.number().optional(),
  referenceRoles: z14.array(z14.object({ nodeId: z14.string(), role: referenceRoleSchema })).optional().describe("\u89C6\u9891\u6BCF\u5F20\u56FE\u7247\u7684\u7528\u9014\u3002\u9996\u5E27 first_frame\u3001\u5C3E\u5E27 last_frame\u3001\u4EBA\u7269 identity\u3001\u8863\u670D wardrobe\u3001\u73AF\u5883 environment\u3002nodeId \u4F7F\u7528\u753B\u5E03\u8282\u70B9 ID\u3002"),
  referenceNodeIds: z14.array(z14.string()).optional().describe("\u5DF2\u6709\u53C2\u8003\u8282\u70B9\u6216\u7EC4\u8282\u70B9\u7684 ID\u3002\u7EC4\u4F1A\u5C55\u5F00\u4E3A\u5176\u4E2D\u6709\u6548\u7684\u6587\u672C\u3001\u56FE\u7247\u3001\u89C6\u9891\u548C\u97F3\u9891\uFF0C\u540C\u4E00\u7D20\u6750\u4E0D\u91CD\u590D\u4F7F\u7528\u3002")
});
var episodeShotSchema = z14.object({
  nodeId: z14.string().min(1),
  startSeconds: z14.number().finite().nonnegative().optional().describe("\u955C\u5934\u7D20\u6750\u7684\u5165\u70B9\uFF0C\u9ED8\u8BA4\u4ECE\u5934\u5F00\u59CB"),
  endSeconds: z14.number().finite().positive().optional().describe("\u955C\u5934\u7D20\u6750\u7684\u51FA\u70B9\uFF0C\u9ED8\u8BA4\u5230\u7D20\u6750\u7ED3\u675F"),
  subtitle: z14.string().optional().describe("\u5728\u8BE5\u6BB5\u70E7\u5F55\u7684\u5B57\u5E55\u539F\u6587\uFF0C\u53EF\u6362\u884C\u3002\u4E0D\u540C\u5B57\u5E55\u65F6\u6BB5\u53EF\u91CD\u590D\u5F15\u7528\u540C\u4E00\u8282\u70B9\u5E76\u6307\u5B9A\u5404\u6BB5\u5165\u70B9\u548C\u51FA\u70B9\u3002")
});
var episodeSchema = z14.object({ title: z14.string().trim().min(1), shots: z14.array(episodeShotSchema).min(1) });
var toolInputSchemas = {
  canvas_get_state: z14.object({ ids: z14.array(z14.string()).optional(), types: z14.array(nodeTypeSchema).optional(), selectedOnly: z14.boolean().optional(), groupId: z14.string().optional(), keyword: z14.string().optional(), includeConnections: z14.boolean().optional(), offset: z14.number().int().min(0).optional() }),
  canvas_get_nodes: z14.object({ ids: z14.array(z14.string()).min(1).max(50) }),
  canvas_list_models: z14.object({ capability: generationModeSchema2.optional(), keyword: z14.string().optional() }),
  canvas_apply_ops: z14.object({ ops: z14.array(canvasOpSchema).max(200) }),
  canvas_list_references: z14.object({}),
  canvas_insert_media: z14.object({ assetId: z14.string().optional(), storageKey: z14.string().optional(), title: z14.string().optional(), x: z14.number().optional(), y: z14.number().optional() }),
  canvas_render_episode: episodeSchema,
  canvas_view_image: z14.object({ nodeId: z14.string().optional(), storageKey: z14.string().optional() }),
  canvas_create_text_nodes: z14.object({ items: z14.array(textNodeSchema).min(1), x: z14.number().optional(), y: z14.number().optional(), gap: z14.number().optional(), direction: z14.enum(["row", "column"]).optional() }),
  canvas_create_generation_flow: generationFlowSchema.extend({ mode: generationModeSchema2.optional(), autoRun: z14.boolean().optional() }).merge(generationOptionsSchema),
  generation_get_status: z14.object({ scope: z14.enum(["all", "canvas", "image", "video"]).optional(), taskId: z14.string().optional(), nodeIds: z14.array(z14.string()).optional(), limit: z14.number().optional() }),
  prompts_search: z14.object({ keyword: z14.string().optional(), category: z14.string().optional(), tags: z14.array(z14.string()).optional(), page: z14.number().optional(), pageSize: z14.number().optional() }),
  assets_list: z14.object({ ids: z14.array(z14.string()).optional(), includeContent: z14.boolean().optional(), kind: z14.enum(["all", "text", "image", "video"]).optional(), keyword: z14.string().optional(), page: z14.number().optional(), pageSize: z14.number().optional() }),
  assets_add: z14.object({ kind: z14.enum(["text", "image"]), title: z14.string(), content: z14.string().optional(), imageUrl: z14.string().optional(), source: z14.string().optional(), note: z14.string().optional() })
};
var toolDescriptions = {
  canvas_get_state: "\u8BFB\u53D6\u7CBE\u7B80\u753B\u5E03\u6982\u89C8\uFF1A\u8282\u70B9\u6807\u8BC6\u3001\u7C7B\u578B\u3001\u6807\u9898\u3001\u4F4D\u7F6E\u3001\u5C3A\u5BF8\u3001\u72B6\u6001\u3001\u7EC4\u6210\u5458\u548C\u6587\u672C\u9884\u89C8\u3002\u53EF\u6309 ids\u3001types\u3001selectedOnly\u3001groupId\u3001keyword \u7EC4\u5408\u7B5B\u9009\uFF1BincludeConnections=false \u53EF\u7701\u7565\u8FDE\u7EBF\uFF0C\u5426\u5219\u8FD4\u56DE\u76F8\u5173\u8FDE\u7EBF\u3002\u4E00\u6B21\u6700\u591A\u8FD4\u56DE 200 \u4E2A\u8282\u70B9\uFF0C\u8D85\u51FA\u65F6 truncated \u4E3A true\uFF0C\u7528 offset \u7FFB\u9875\u6216\u7F29\u5C0F\u7B5B\u9009\u8303\u56F4\u3002\u5B8C\u6574\u6587\u672C\u548C\u751F\u6210\u53C2\u6570\u7528 canvas_get_nodes \u6309 ID \u8BFB\u53D6\u3002\u6240\u6709\u4F4D\u7F6E\u5747\u4E3A\u753B\u5E03\u7EDD\u5BF9\u5750\u6807\u3002",
  canvas_get_nodes: "\u6309 ids\uFF08\u6700\u591A 50 \u4E2A\uFF09\u8BFB\u53D6\u8282\u70B9\u7684\u5B8C\u6574\u6587\u672C\u3001\u751F\u6210\u53C2\u6570\u3001\u5A92\u4F53\u5C3A\u5BF8\u53CA\u7EC4\u6210\u5458\uFF0C\u4E0D\u8FD4\u56DE\u5A92\u4F53\u7F16\u7801\u3001\u5386\u53F2\u56FE\u7247\u5185\u5BB9\u6216\u5185\u90E8\u5B57\u6BB5\uFF1B\u4E0D\u5B58\u5728\u7684 ID \u5728 missingIds \u4E2D\u5217\u51FA\u3002",
  canvas_list_models: "\u67E5\u8BE2\u53EF\u9009\u6A21\u578B ID\u3001\u7528\u9014\u53CA\u5F53\u524D\u9ED8\u8BA4\u6A21\u578B\uFF0C\u53EF\u6309 capability \u548C keyword \u7B5B\u9009\u3002\u751F\u6210\u65F6\u4F20\u8FD4\u56DE\u7684 id\uFF0C\u4E0D\u731C\u6A21\u578B\u540D\u3002",
  canvas_apply_ops: "\u6279\u91CF\u64CD\u4F5C\u753B\u5E03\uFF0C\u53EA\u8FD4\u56DE\u672C\u6B21\u53D8\u5316\u548C\u5DF2\u63D0\u4EA4\u751F\u6210\u7684\u8282\u70B9 ID\u3002ops \u4E00\u6B21\u6700\u591A 200 \u4E2A\uFF0Ctype \u652F\u6301 set_reference_role\uFF08\u6309\u8FDE\u7EBF id \u8BBE\u7F6E role\uFF0C\u53EF\u5199 reason\uFF09\u3001add_node\u3001update_node\uFF08title/position/width/height/metadata\uFF0C\u6587\u672C\u7528 metadata.content\uFF0C\u63D0\u793A\u8BCD\u7528 metadata.prompt\uFF09\u3001move_nodes\uFF08\u7EDD\u5BF9\u5750\u6807\u6216 dx/dy\uFF09\u3001group_nodes\u3001ungroup_nodes\u3001set_group_members\u3001delete_node\u3001delete_connections\u3001connect_nodes\u3001set_viewport\u3001select_nodes\u3001run_generation\uFF08\u8FD4\u56DE submittedNodeIds \u4EC5\u8868\u793A\u5DF2\u63D0\u4EA4\uFF09\u3002\u65B0\u8282\u70B9\u53EF\u6307\u5B9A id\uFF0C\u4F9B\u540C\u6279\u540E\u7EED\u64CD\u4F5C\u5F15\u7528\uFF1B\u65B0\u589E\u8282\u70B9\u82E5\u4E0E\u5DF2\u6709\u8282\u70B9\u91CD\u53E0\uFF0C\u4F1A\u81EA\u52A8\u5411\u53F3\u987A\u5EF6\uFF0C\u4EE5\u8FD4\u56DE\u7684 position \u4E3A\u51C6\u3002\u7EC4\u662F\u771F\u5B9E\u5206\u7EC4\uFF1Agroup_nodes \u628A\u5DF2\u6709\u8282\u70B9\u6253\u7EC4\uFF0C\u4E0D\u8981\u7528\u6587\u672C\u6807\u9898\u4EE3\u66FF\uFF1B\u4E0D\u652F\u6301\u5D4C\u5957\u7EC4\uFF0C\u7EC4\u53EF\u4F5C\u8FDE\u7EBF\u6765\u6E90\u4F46\u4E0D\u80FD\u4F5C\u76EE\u6807\uFF1B\u79FB\u52A8\u7EC4\u540C\u6B65\u79FB\u52A8\u6210\u5458\uFF0C\u540C\u6279\u663E\u5F0F\u6307\u5B9A\u6210\u5458\u4F4D\u7F6E\u65F6\u4EE5\u6210\u5458\u4E3A\u51C6\uFF1Bungroup_nodes \u53EF\u89E3\u6563\u7EC4\u6216\u628A\u6210\u5458\u79FB\u51FA\uFF1Bset_group_members \u7528 nodeIds \u66FF\u6362\u5B8C\u6574\u6210\u5458\uFF1B\u5220\u9664\u7EC4\u4FDD\u7559\u6210\u5458\uFF0C\u5220\u9664\u6210\u5458\u9700\u663E\u5F0F\u5217\u51FA ID\u3002",
  canvas_list_references: "\u5217\u51FA\u5F53\u524D\u9879\u76EE\u804A\u5929\u4E2D\u6700\u8FD1\u4E0A\u4F20\u7684 50 \u5F20\u53C2\u8003\u56FE\u7247\uFF0C\u8FD4\u56DE storageKey\u3001\u540D\u79F0\u548C\u539F\u59CB\u5C3A\u5BF8\uFF0C\u4E0D\u8FD4\u56DE\u56FE\u7247\u6570\u636E\u3002",
  canvas_insert_media: "\u628A\u7D20\u6750\u653E\u5165\u5F53\u524D\u753B\u5E03\uFF0C\u4FDD\u6301\u539F\u59CB\u6BD4\u4F8B\uFF0C\u8FD4\u56DE\u65B0\u8282\u70B9 ID\u3002assetId \u6765\u81EA assets_list\uFF0C\u652F\u6301\u6587\u672C\u3001\u56FE\u7247\u3001\u89C6\u9891\u3001\u97F3\u9891\uFF1BstorageKey \u6765\u81EA canvas_list_references\uFF0C\u63D2\u5165\u804A\u5929\u91CC\u4E0A\u4F20\u7684\u56FE\u7247\u539F\u56FE\u3002\u53EF\u9009 x\u3001y \u6307\u5B9A\u4F4D\u7F6E\uFF0C\u9ED8\u8BA4\u63A5\u5728\u73B0\u6709\u5185\u5BB9\u53F3\u4FA7\u3002\u968F\u540E\u53EF\u5C06\u8282\u70B9\u4F5C\u4E3A\u751F\u6210\u6D41\u7A0B\u7684 referenceNodeIds\u3002\u4E0D\u8981\u7528\u7A7A\u5360\u4F4D\u8282\u70B9\u6216\u7F16\u9020\u56FE\u7247\u5730\u5740\u3002",
  canvas_render_episode: "\u628A\u5F53\u524D\u753B\u5E03\u5DF2\u5B8C\u6210\u7684\u89C6\u9891\u6309 shots \u987A\u5E8F\u526A\u8F91\uFF0C\u4FDD\u7559\u97F3\u8F68\uFF0C\u5E76\u628A\u6BCF\u6BB5\u5B57\u5E55\u539F\u6587\u6392\u7248\u70E7\u5165\u753B\u9762\u3002\u521B\u5EFA\u53EF\u64AD\u653E\u548C\u4E0B\u8F7D\u7684 MP4 \u6210\u7247\u8282\u70B9\uFF0C\u8FD4\u56DE\u7D20\u6750\u5730\u5740\u3002\u751F\u6210\u6E90\u955C\u5934\u65F6\u8BF7\u4F7F\u7528\u65E0\u5B57\u5E55\u753B\u9762\u3002",
  canvas_view_image: "\u67E5\u770B\u56FE\u7247\u5185\u5BB9\uFF1AnodeId \u8BFB\u53D6\u56FE\u7247\u8282\u70B9\uFF08\u6279\u91CF\u56FE\u7247\u53D6\u7B2C\u4E00\u5F20\u6210\u529F\u7684\uFF09\uFF0C\u6216\u7528 storageKey \u8BFB\u53D6\u7D20\u6750\u3001\u53C2\u8003\u56FE\u53CA\u8282\u70B9\u8BE6\u60C5\u4E2D\u7684\u56FE\u7247\u3002\u8FD4\u56DE\u7F29\u5C0F\u5230\u957F\u8FB9 1024 \u7684\u56FE\u7247\uFF0C\u7528\u6765\u5224\u65AD\u751F\u6210\u7ED3\u679C\u6216\u7406\u89E3\u53C2\u8003\u56FE\uFF1B\u9700\u8981\u5904\u7406\u591A\u5F20\u65F6\u9010\u5F20\u67E5\u770B\u3002",
  canvas_create_text_nodes: "\u521B\u5EFA\u4E00\u4E2A\u6216\u591A\u4E2A\u6587\u672C\u8282\u70B9\uFF1Bitems \u586B text\u3001title \u548C\u53EF\u9009\u4F4D\u7F6E\uFF0C\u652F\u6301\u7EDF\u4E00\u6392\u5217\u3002",
  canvas_create_generation_flow: "\u521B\u5EFA\u751F\u6210\u6D41\u7A0B\uFF0Cmode \u9009\u62E9 text/image/video/audio\uFF0CreferenceNodeIds \u590D\u7528\u5DF2\u6709\u7D20\u6750\u3002autoRun=true \u63D0\u4EA4\u751F\u6210\uFF0C\u7701\u7565\u6216 false \u53EA\u521B\u5EFA\u6D41\u7A0B\u3002\u8FD4\u56DE createdNodeIds\u3001\u53D8\u5316\u8282\u70B9\u53CA submittedNodeIds\uFF1B\u63D0\u4EA4\u540E\u7528 generation_get_status \u67E5\u8BE2\u7ED3\u679C\u3002",
  generation_get_status: "\u67E5\u8BE2\u5F53\u524D\u753B\u5E03\u548C\u5DE5\u4F5C\u53F0\u751F\u6210\u8BB0\u5F55\u3002scope \u8FC7\u6EE4\u6765\u6E90\uFF0CtaskId \u67E5\u8BE2\u5DE5\u4F5C\u53F0\u8FD4\u56DE\u7684\u8BB0\u5F55\u7F16\u53F7\uFF0CnodeIds \u67E5\u8BE2\u753B\u5E03\u8282\u70B9\u3002\u6279\u91CF\u7ED3\u679C\u5305\u542B\u6210\u529F\u6570\u3001\u5931\u8D25\u6570\u53CA\u672C\u5730\u8C03\u7528\u7F16\u53F7 taskIds\u3002",
  prompts_search: "\u641C\u7D22\u63D0\u793A\u8BCD\u5E93\uFF08\u7B2C\u4E09\u65B9\u63D0\u793A\u8BCD\u5408\u96C6\uFF09\uFF0C\u652F\u6301 keyword\u3001category\u3001tags \u8FC7\u6EE4\u548C page/pageSize \u5206\u9875\uFF0C\u8FD4\u56DE\u6807\u9898\u3001\u63D0\u793A\u8BCD\u3001\u5206\u7C7B\u4E0E\u6807\u7B7E\u3002",
  assets_list: "\u5217\u51FA\u7528\u6237\u300C\u6211\u7684\u7D20\u6750\u300D\uFF0C\u652F\u6301 ids\u3001kind\u3001keyword \u548C\u5206\u9875\u3002\u9ED8\u8BA4\u53EA\u8FD4\u56DE\u6807\u8BC6\u4E0E\u6458\u8981\uFF1BincludeContent=true \u6309\u9700\u8BFB\u53D6\u6587\u672C\u539F\u6587\uFF08\u6B64\u65F6\u6BCF\u9875\u6700\u591A 20 \u6761\uFF09\u6216\u56FE\u7247\u5B58\u50A8\u6807\u8BC6\u548C\u5C3A\u5BF8\uFF0C\u4E0D\u8FD4\u56DE\u5A92\u4F53\u7F16\u7801\u3002",
  assets_add: "\u5411\u300C\u6211\u7684\u7D20\u6750\u300D\u65B0\u589E\u7D20\u6750\u3002kind=text \u65F6\u7528 content \u4F20\u6587\u672C\u5185\u5BB9\uFF1Bkind=image \u65F6\u7528 imageUrl \u4F20\u56FE\u7247\u5730\u5740\u6216 dataURL\u3002\u53EF\u9644\u5E26 title\u3001source\u3001note\u3002"
};

// ../../packages/shared/src/canvas/tools/tools.ts
function isToolName(name) {
  return typeof name === "string" && toolNames.includes(name);
}
function parseToolInput(name, input) {
  return toolInputSchemas[name].parse(input ?? {});
}

// ../../packages/shared/src/canvas/tools/plugin-tools.ts
import { z as z15 } from "zod";
var agentCatalogRequest = "plugin_tools_list";
var agentToolCallSchema = z15.object({ binding: z15.string().uuid(), input: z15.record(z15.unknown()) }).strict();
var objectSchema = z15.object({ type: z15.literal("object") }).passthrough();
var agentToolNameSchema = z15.string().regex(/^plugin_(?:read|call)_[a-z0-9-]+_[A-Za-z0-9_-]+$/);
var agentToolDescriptorSchema = z15.object({
  name: agentToolNameSchema,
  description: z15.string(),
  binding: z15.string().uuid(),
  readOnly: z15.boolean(),
  inputSchema: objectSchema,
  outputSchema: objectSchema
}).strict();

// ../../packages/server/src/canvas/session.ts
var AGENT_PROTOCOL_VERSION = 12;
var CanvasSession = class {
  clients = /* @__PURE__ */ new Map();
  states = /* @__PURE__ */ new Map();
  focusOrder = /* @__PURE__ */ new Map();
  pending = /* @__PURE__ */ new Map();
  pluginClients = /* @__PURE__ */ new Set();
  activeClientId = "";
  focusSequence = 0;
  health() {
    return { ok: true, protocolVersion: AGENT_PROTOCOL_VERSION, clients: this.clients.size, hasCanvas: this.states.has(this.activeClientId) };
  }
  openEvents(clientId, socket) {
    for (const [id4, request2] of this.pending) if (request2.clientId === clientId) {
      this.pending.delete(id4);
      request2.reject(new Error("CANVAS_DISCONNECTED"));
    }
    this.pluginClients.delete(clientId);
    this.clients.get(clientId)?.close();
    this.clients.set(clientId, socket);
    if (!this.activeClientId) this.activateClient(clientId);
    sendEvent(socket, "hello", { protocolVersion: AGENT_PROTOCOL_VERSION, clientId });
    socket.on("close", () => {
      if (this.clients.get(clientId) !== socket) return;
      this.clients.delete(clientId);
      this.pluginClients.delete(clientId);
      this.states.delete(clientId);
      this.focusOrder.delete(clientId);
      this.pending.forEach((request2, id4) => {
        if (request2.clientId !== clientId) return;
        this.pending.delete(id4);
        request2.reject(new Error("CANVAS_DISCONNECTED"));
      });
      if (this.activeClientId === clientId) {
        this.activeClientId = [...this.clients.keys()].sort((a, b) => (this.focusOrder.get(b) ?? 0) - (this.focusOrder.get(a) ?? 0))[0] ?? "";
      }
    });
  }
  updateState(clientId, state, pluginTools = false) {
    if (!this.clients.has(clientId)) throw new Error("CANVAS_DISCONNECTED");
    if (state) this.states.set(clientId, { projectId: state.projectId, title: state.title });
    else this.states.delete(clientId);
    if (pluginTools) this.pluginClients.add(clientId);
    else this.pluginClients.delete(clientId);
  }
  activateClient(clientId) {
    if (!this.clients.has(clientId)) throw new Error("CANVAS_DISCONNECTED");
    this.activeClientId = clientId;
    this.focusOrder.set(clientId, ++this.focusSequence);
  }
  resolveResult(clientId, body) {
    const request2 = this.pending.get(body.requestId);
    if (!request2 || request2.clientId !== clientId) return false;
    this.pending.delete(body.requestId);
    if (body.error) request2.reject(new Error(body.error.code));
    else request2.resolve(body.result);
    return true;
  }
  async listPluginTools(clientId = this.activeClientId, projectId2, signal) {
    if (!this.pluginClients.has(clientId)) return [];
    const result2 = await this.requestTool(clientId, agentCatalogRequest, {}, projectId2 ?? this.states.get(clientId)?.projectId, signal);
    return agentToolDescriptorSchema.array().parse(result2);
  }
  async callTool(name, rawInput, clientId = this.activeClientId, projectId2, signal) {
    if (agentToolNameSchema.safeParse(name).success) {
      if (!this.pluginClients.has(clientId)) throw new Error("UNKNOWN_TOOL");
      return this.requestTool(clientId, name, agentToolCallSchema.parse(rawInput), projectId2 ?? this.states.get(clientId)?.projectId, signal);
    }
    if (!isToolName(name)) throw new Error("UNKNOWN_TOOL");
    const input = parseToolInput(name, rawInput);
    if (!this.clients.has(clientId)) throw new Error("CANVAS_DISCONNECTED");
    return this.requestTool(clientId, name, input, projectId2, signal);
  }
  requestTool(clientId, name, input, projectId2, signal) {
    signal?.throwIfAborted();
    const client = this.clients.get(clientId);
    const requestId = crypto3.randomUUID();
    return new Promise((resolve, reject) => {
      const cancel = (reason) => {
        this.pending.delete(requestId);
        clearTimeout(timer);
        signal?.removeEventListener("abort", abort);
        sendEvent(client, "tool_cancel", { requestId });
        reject(reason);
      };
      const abort = () => cancel(new Error("TOOL_CANCELLED"));
      const timer = setTimeout(() => cancel(new Error("CANVAS_TIMEOUT")), 3e4);
      signal?.addEventListener("abort", abort, { once: true });
      this.pending.set(requestId, {
        clientId,
        resolve: (value) => {
          clearTimeout(timer);
          signal?.removeEventListener("abort", abort);
          resolve(value);
        },
        reject: (error) => {
          clearTimeout(timer);
          signal?.removeEventListener("abort", abort);
          reject(error);
        }
      });
      sendEvent(client, "tool_call", { requestId, name, input, projectId: projectId2 });
    });
  }
};
function sendEvent(socket, type, data) {
  socket.send(JSON.stringify({ type, data }));
}

// ../../packages/server/src/server/asset-derivation.ts
import { randomUUID as randomUUID6 } from "node:crypto";
import { execFile } from "node:child_process";
import { createWriteStream as createWriteStream2 } from "node:fs";
import { mkdtemp, readFile as readFile4, rm as rm4 } from "node:fs/promises";
import os3 from "node:os";
import path6 from "node:path";
import { Readable as Readable3 } from "node:stream";
import { pipeline as pipeline2 } from "node:stream/promises";
import { promisify } from "node:util";
import sharp from "sharp";

// ../../packages/shared/src/asset-derivation.ts
import { z as z16 } from "zod";
var ratio = z16.number().finite().min(0).max(1);
var maskDrawingSchema = z16.object({
  width: z16.number().int().positive(),
  height: z16.number().int().positive(),
  strokes: z16.array(z16.object({ mode: z16.enum(["paint", "erase"]), size: z16.number().finite().positive(), points: z16.array(z16.object({ x: z16.number().finite(), y: z16.number().finite() }).strict()).min(1) }).strict()).min(1)
}).strict();
var assetDerivationSchema = z16.object({
  key: z16.string().min(1),
  operation: z16.discriminatedUnion("kind", [
    z16.object({ kind: z16.literal("crop"), x: ratio, y: ratio, width: ratio.gt(0), height: ratio.gt(0) }).strict(),
    z16.object({ kind: z16.literal("resize"), targetLongEdge: z16.number().int().min(1).max(4096), algorithm: z16.enum(["nearest", "bilinear", "high"]) }).strict(),
    z16.object({ kind: z16.literal("frame"), position: z16.enum(["first", "last", "current"]), seconds: z16.number().finite().nonnegative().optional() }).strict(),
    z16.object({ kind: z16.literal("mask"), drawing: maskDrawingSchema }).strict()
  ])
}).strict();

// ../../packages/server/src/server/request-signal.ts
function requestSignal(res) {
  const controller = new AbortController();
  res.on("close", () => {
    if (!res.writableEnded) controller.abort();
  });
  return controller.signal;
}

// ../../packages/server/src/server/asset-derivation.ts
var run = promisify(execFile);
var mediaInput = ["-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm,avi,mpegts,mpeg,flv,asf,m4v"];
async function maskOverlay(source, drawing) {
  const { width, height, strokes } = drawing;
  const size = await sharp(source).metadata();
  if (width > size.width || height > size.height) throw new Error("INVALID_DERIVATION");
  const marks = strokes.map((s) => {
    const color = s.mode === "paint" ? "white" : "black";
    return s.points.length === 1 ? `<circle cx="${s.points[0].x}" cy="${s.points[0].y}" r="${s.size / 2}" fill="${color}"/>` : `<polyline points="${s.points.map((p) => `${p.x},${p.y}`).join(" ")}" fill="none" stroke="${color}" stroke-width="${s.size}" stroke-linecap="round" stroke-linejoin="round"/>`;
  }).join("");
  const svg = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}"><defs><mask id="m"><rect width="100%" height="100%" fill="black"/>${marks}</mask></defs><rect width="100%" height="100%" fill="#2563eb" fill-opacity="0.4" mask="url(#m)"/></svg>`);
  return sharp(source).resize(width, height, { fit: "fill" }).composite([{ input: svg }]).png().toBuffer();
}
function mountAssetDerivation(app, storage) {
  app.post("/api/assets/derive", async (req, res) => {
    const parsed = assetDerivationSchema.safeParse(req.body);
    if (!parsed.success) return void res.status(400).json({ error: "INVALID_DERIVATION" });
    const { key: key2, operation } = parsed.data;
    const collection = operation.kind === "frame" ? "media" : "images";
    const asset2 = await storage.openAsset(collection, key2);
    if (!asset2) return void res.status(404).json({ error: "ASSET_NOT_FOUND" });
    const signal = requestSignal(res);
    let work2;
    try {
      let bytes;
      if (operation.kind === "frame") {
        work2 = await mkdtemp(path6.join(os3.tmpdir(), "canvas-frame-"));
        const input = path6.join(work2, "source"), output = path6.join(work2, "frame.png");
        await pipeline2(asset2.handle.createReadStream(), createWriteStream2(input), { signal });
        const probe2 = await run("ffprobe", ["-v", "error", ...mediaInput, "-show_entries", "stream=codec_type,duration,avg_frame_rate:format=duration", "-of", "json", input], { signal });
        const info = JSON.parse(probe2.stdout);
        const video = info.streams.find((s) => s.codec_type === "video");
        const duration = Number(video?.duration ?? info.format.duration);
        if (!video || !Number.isFinite(duration) || duration <= 0) throw new Error("INVALID_DERIVATION");
        const [a, b] = String(video.avg_frame_rate).split("/").map(Number);
        const frameDuration = a > 0 && b > 0 ? b / a : 1 / 24;
        const seek = operation.position === "last" ? ["-sseof", String(-Math.min(1, duration))] : ["-ss", String(operation.position === "current" ? Math.min(operation.seconds ?? 0, Math.max(0, duration - frameDuration)) : 0)];
        await run("ffmpeg", ["-v", "error", "-nostdin", ...seek, ...mediaInput, "-i", input, "-map", "0:v:0", "-an", ...operation.position === "last" ? ["-fps_mode", "passthrough", "-update", "1"] : ["-frames:v", "1"], output], { signal });
        bytes = await readFile4(output);
      } else {
        const source = await asset2.handle.readFile({ signal });
        const normalized = await sharp(source).rotate().png().toBuffer();
        const { width, height } = await sharp(normalized).metadata();
        if (operation.kind === "mask") bytes = await maskOverlay(normalized, operation.drawing);
        else if (operation.kind === "crop") {
          if (operation.x + operation.width > 1.000001 || operation.y + operation.height > 1.000001) throw new Error("INVALID_DERIVATION");
          const left = Math.floor(operation.x * width), top = Math.floor(operation.y * height);
          bytes = await sharp(normalized).extract({ left, top, width: Math.min(width - left, Math.ceil(operation.width * width)), height: Math.min(height - top, Math.ceil(operation.height * height)) }).png().toBuffer();
        } else {
          const scale = operation.targetLongEdge / Math.max(width, height);
          bytes = await sharp(normalized).resize(Math.max(1, Math.round(width * scale)), Math.max(1, Math.round(height * scale)), { kernel: operation.algorithm === "nearest" ? "nearest" : operation.algorithm === "bilinear" ? "linear" : "lanczos3" }).png().toBuffer();
        }
      }
      signal.throwIfAborted();
      const result2 = "image:" + randomUUID6();
      await storage.saveAsset("images", result2, Readable3.from(bytes), "image/png", "asset-derivation");
      await storage.save("assetDerivations", result2, { source: { collection, key: key2 }, operation, createdAt: (/* @__PURE__ */ new Date()).toISOString() }, "asset-derivation");
      res.json({ key: result2, url: "/api/assets/images/" + encodeURIComponent(result2) });
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof Error && error.message === "INVALID_DERIVATION") return void res.status(400).json({ error: error.message });
      throw error;
    } finally {
      await asset2.handle.close().catch(() => {
      });
      if (work2) await rm4(work2, { recursive: true, force: true });
    }
  });
}

// ../../packages/server/src/server/plugins.ts
import express, { Router } from "express";
import { z as z17 } from "zod";
function mountPlugins(app, manager) {
  const router = Router();
  router.get("/", async (_req, res) => {
    res.json(await manager.list());
  });
  router.get("/local-directory", async (_req, res) => {
    res.json(await manager.localDirectoryPath());
  });
  router.get("/config", async (_req, res) => {
    res.json(await manager.config());
  });
  router.get("/index", async (_req, res) => {
    res.json(await manager.index());
  });
  router.put("/config", async (req, res) => {
    await manager.configure(pluginRegistrySchema.parse(req.body));
    res.json(null);
  });
  router.post("/install", async (req, res) => {
    res.json(await manager.install(pluginInstallSchema.parse(req.body), requestSignal(res)));
  });
  const packageBody = express.raw({ type: ["application/octet-stream", "application/gzip"], limit: PLUGIN_PACKAGE_MAX_BYTES });
  const packageBytes = (body) => {
    if (!Buffer.isBuffer(body) || !body.byteLength) throw new PluginError("PLUGIN_PACKAGE_INVALID");
    return body;
  };
  router.post("/package/inspect", packageBody, async (req, res) => {
    res.json(await manager.inspectPackage(packageBytes(req.body)));
  });
  router.post("/package", packageBody, async (req, res) => {
    res.json(await manager.installPackage(packageBytes(req.body), requestSignal(res)));
  });
  router.put("/:id/enabled", async (req, res) => {
    await manager.enable(req.params.id, z17.object({ enabled: z17.boolean() }).strict().parse(req.body).enabled);
    res.json(null);
  });
  router.delete("/:id", async (req, res) => {
    await manager.remove(req.params.id);
    res.json(null);
  });
  router.get("/:id/source", async (req, res) => {
    res.json(await manager.source(req.params.id, z17.string().parse(req.query.version), z17.string().regex(/^[a-f0-9]+$/).optional().parse(req.query.generation)));
  });
  router.get("/:id/assets/:kind", async (req, res) => {
    res.json(await manager.asset(req.params.id, z17.string().parse(req.query.version), z17.enum(["icon", "readme"]).parse(req.params.kind), z17.string().regex(/^[a-f0-9]+$/).optional().parse(req.query.generation)));
  });
  router.get("/:id/files/:version/:generation/:instance/*path", async (req, res) => {
    res.set({ "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff" });
    z17.string().uuid().parse(req.params.instance);
    const file = z17.array(z17.string()).parse(req.params.path).join("/");
    const target = await manager.readClientFile(req.params.id, req.params.version, z17.string().regex(/^[a-f0-9]+$/).parse(req.params.generation), file);
    res.sendFile(target, { cacheControl: false, dotfiles: "allow" });
  });
  router.use((error, _req, res, _next) => {
    logger.error("\u63D2\u4EF6\u8BF7\u6C42\u5931\u8D25", { error });
    const tooLarge = error?.type === "entity.too.large";
    const code = error instanceof PluginError ? error.code : tooLarge ? "PLUGIN_PACKAGE_TOO_LARGE" : "PLUGIN_OPERATION_FAILED";
    res.status(tooLarge ? 413 : code === "PLUGIN_NOT_FOUND" ? 404 : 400).json({ code });
  });
  app.use("/api/plugins", router);
}

// ../../packages/server/src/server/http.ts
import express3 from "express";
import { WebSocketServer } from "ws";

// ../../packages/server/src/server/episode-render.ts
import { createHash as createHash4 } from "node:crypto";
import { execFile as execFile2 } from "node:child_process";
import { createReadStream, createWriteStream as createWriteStream3 } from "node:fs";
import { mkdtemp as mkdtemp2, rm as rm5, stat as stat3, writeFile as writeFile4 } from "node:fs/promises";
import os4 from "node:os";
import path8 from "node:path";
import { pipeline as pipeline3 } from "node:stream/promises";
import { promisify as promisify2 } from "node:util";
import { z as z19 } from "zod";
var run2 = promisify2(execFile2);
var request = z19.object({
  projectId: z19.string().regex(/^[\w-]+$/),
  shots: z19.array(episodeShotSchema.extend({
    asset: z19.string().min(1),
    captionPng: z19.string().regex(/^[A-Za-z0-9+/]+=*$/).optional()
  })).min(1)
});
var mediaInput2 = ["-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm,avi,mpegts,mpeg,flv,asf,m4v"];
async function probe(file, signal) {
  const result2 = await run2("ffprobe", ["-v", "error", ...mediaInput2, "-show_entries", "stream=codec_type,width,height,duration:format=duration", "-of", "json", file], { signal });
  const info = JSON.parse(result2.stdout);
  const video = info.streams.find((s) => s.codec_type === "video");
  const duration = Number(video?.duration ?? info.format.duration);
  if (!video?.width || !video.height || !Number.isFinite(duration) || duration <= 0) throw new Error("EPISODE_SOURCE_INVALID");
  return { width: video.width, height: video.height, audio: info.streams.some((s) => s.codec_type === "audio"), duration };
}
function mountEpisodeRender(app, storage) {
  app.post("/api/episode-render", async (req, res) => {
    const parsed = request.safeParse(req.body);
    if (!parsed.success) return void res.status(400).json({ error: "INVALID_ARGUMENTS" });
    const { projectId: projectId2, shots } = parsed.data;
    const project = await storage.read("projects", projectId2);
    const nodes = new Map(project?.value?.nodes.map((n) => [n.id, n]));
    for (const shot of shots) {
      const node = nodes.get(shot.nodeId);
      if (node?.type !== "video" || node.metadata?.storageKey !== shot.asset) return void res.status(409).json({ error: "EPISODE_SOURCE_INVALID" });
      if (Boolean(shot.subtitle?.trim()) !== Boolean(shot.captionPng)) return void res.status(400).json({ error: "INVALID_ARGUMENTS" });
    }
    const signal = requestSignal(res);
    const work2 = await mkdtemp2(path8.join(os4.tmpdir(), "canvas-render-"));
    try {
      const sources = /* @__PURE__ */ new Map();
      let width = 0, height = 0;
      const parts = [];
      for (const [index, shot] of shots.entries()) {
        let source = sources.get(shot.asset);
        if (!source) {
          const asset2 = await storage.openAsset("media", shot.asset);
          if (!asset2) throw new Error("EPISODE_SOURCE_INVALID");
          const file = path8.join(work2, "input-" + sources.size);
          await pipeline3(asset2.handle.createReadStream(), createWriteStream3(file), { signal });
          source = { file, info: await probe(file, signal) };
          sources.set(shot.asset, source);
        }
        const info2 = source.info;
        if (!width) {
          width = Math.ceil(info2.width / 2) * 2;
          height = Math.ceil(info2.height / 2) * 2;
        }
        const start = shot.startSeconds ?? 0, end = Math.min(shot.endSeconds ?? info2.duration, info2.duration);
        if (end <= start) throw new Error("EPISODE_TRIM_INVALID");
        const frames = Math.max(1, Math.round((end - start) * 24));
        const seconds = String(frames / 24);
        const args = ["-v", "error", "-nostdin", "-ss", String(start), ...mediaInput2, "-i", source.file];
        if (!info2.audio) args.push("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo");
        const filters = ["[0:v:0]scale=" + width + ":" + height + ":force_original_aspect_ratio=decrease,pad=" + width + ":" + height + ":(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24,tpad=stop_mode=clone:stop_duration=1,trim=end_frame=" + frames + "[base]"];
        let video = "[base]";
        if (shot.captionPng) {
          const caption = path8.join(work2, "caption-" + index + ".png");
          await writeFile4(caption, Buffer.from(shot.captionPng, "base64"));
          args.push("-f", "image2", "-pattern_type", "none", "-c:v", "png", "-i", caption);
          filters.push("[" + (info2.audio ? 1 : 2) + ":v]scale=" + width + ":-1[caption]", "[base][caption]overlay=(W-w)/2:H-h-H*0.055[v]");
          video = "[v]";
        }
        const part = "part-" + index + ".mkv";
        await run2("ffmpeg", [
          ...args,
          "-filter_complex",
          filters.join(";"),
          "-map",
          video,
          "-map",
          info2.audio ? "0:a:0" : "1:a:0",
          "-af",
          "aresample=48000,apad",
          "-t",
          seconds,
          "-ac",
          "2",
          "-c:a",
          "pcm_s16le",
          "-c:v",
          "libx264",
          "-pix_fmt",
          "yuv420p",
          "-preset",
          "veryfast",
          part
        ], { cwd: work2, signal });
        parts.push("file " + part);
      }
      await writeFile4(path8.join(work2, "parts.txt"), parts.join("\n"));
      const output = path8.join(work2, "episode.mp4");
      await run2("ffmpeg", ["-v", "error", "-nostdin", "-f", "concat", "-safe", "1", "-i", "parts.txt", "-c:v", "copy", "-c:a", "aac", "-movflags", "+faststart", output], { cwd: work2, signal });
      const info = await probe(output, signal);
      const hash2 = createHash4("sha256");
      for await (const chunk of createReadStream(output)) hash2.update(chunk);
      const storageKey = "video:episode-" + hash2.digest("hex");
      await storage.saveAsset("media", storageKey, createReadStream(output), "video/mp4", "episode-render");
      res.json({ storageKey, url: "/api/assets/media/" + encodeURIComponent(storageKey), width, height, durationMs: Math.round(info.duration * 1e3), bytes: (await stat3(output)).size, mimeType: "video/mp4" });
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof Error && ["EPISODE_SOURCE_INVALID", "EPISODE_TRIM_INVALID"].includes(error.message)) return void res.status(400).json({ error: error.message });
      throw error;
    } finally {
      await rm5(work2, { recursive: true, force: true });
    }
  });
}

// ../../packages/shared/src/asset-policy.ts
var ARCHIVE_UPLOADS_ENABLED = false;
var ASSET_UPLOAD_DISABLED = "\u5DF2\u6682\u505C\u4E0A\u4F20\u5916\u90E8\u7D20\u6750\uFF0C\u8BF7\u901A\u8FC7\u6A21\u578B\u751F\u6210\u56FE\u7247\u3001\u89C6\u9891\u6216\u97F3\u9891\u3002";

// ../../packages/server/src/server/storage.ts
import express2 from "express";
import { z as z20 } from "zod";
import { spawn } from "node:child_process";
import { pipeline as pipeline4 } from "node:stream/promises";
import { buffer } from "node:stream/consumers";
var syncWriteSchema = z20.object({ expected: z20.string().regex(/^[a-f0-9]{64}$/).nullable(), next: pluginSyncSnapshotSchema, clientId: z20.string() }).strict();
var workSyncWriteSchema = syncWriteSchema.extend({ next: workSyncRecordSchema });
var chatSyncWriteSchema = syncWriteSchema.extend({ next: chatSyncRecordSchema });
var chatDeletionSchema = z20.object({ next: chatSyncRecordSchema, clientId: z20.string() }).strict();
async function sendAsset(res, asset2) {
  try {
    if (res.destroyed) return;
    res.setHeader("Content-Type", asset2.mime);
    res.setHeader("X-Content-Type-Options", "nosniff");
    res.setHeader("Cache-Control", "private, no-cache");
    res.setHeader("Content-Disposition", "attachment");
    const { size, mtimeMs } = await asset2.handle.stat();
    const etag = `"${size.toString(16)}-${mtimeMs.toString(16)}"`;
    res.setHeader("ETag", etag);
    res.setHeader("Vary", "Origin, Cookie");
    if (res.req.fresh) {
      res.status(304).end();
      return;
    }
    res.setHeader("Accept-Ranges", "bytes");
    const ranges = res.req.headers["if-range"] && res.req.headers["if-range"] !== etag ? void 0 : res.req.range(size, { combine: true });
    if (ranges === -1) {
      res.setHeader("Content-Range", `bytes */${size}`);
      res.status(416).end();
      return;
    }
    const range = Array.isArray(ranges) && ranges.type === "bytes" && ranges.length === 1 ? ranges[0] : void 0;
    res.setHeader("Content-Length", range ? range.end - range.start + 1 : size);
    if (range) res.status(206).setHeader("Content-Range", `bytes ${range.start}-${range.end}/${size}`);
    if (res.req.method === "HEAD") {
      res.end();
      return;
    }
    await pipeline4(asset2.handle.createReadStream({ start: range?.start ?? 0, ...range ? { end: range.end } : {} }), res);
  } catch (error) {
    if (!res.destroyed) throw error;
  } finally {
    await asset2.handle.close();
  }
}
function assetCollection(collection) {
  if (!["images", "previews", "media"].includes(collection) && !collection.startsWith("plugin-files:")) throw new StorageError("STORAGE_INVALID");
  return collection;
}
function mountStorage(app, storage) {
  app.post("/api/archive/install", async (req, res) => {
    if (!ARCHIVE_UPLOADS_ENABLED) return void res.status(403).json({ error: "ASSET_UPLOAD_DISABLED", message: ASSET_UPLOAD_DISABLED });
    const clientId = req.headers["x-canvas-client-id"];
    if (typeof clientId !== "string") throw new StorageError("STORAGE_INVALID");
    const bytes = await buffer(req);
    const install = decodeArchiveInstall(bytes);
    await storage.installArchive(install, clientId);
    res.json({ ok: true });
  });
  app.get("/api/storage-inspection", async (req, res) => {
    res.json(await storage.inspectUsage());
  });
  app.get("/api/storage-inspection/references", async (req, res) => {
    const parsed = archiveResourceSchema.safeParse(req.query);
    if (!parsed.success) throw new StorageError("STORAGE_INVALID");
    const controller = new AbortController();
    const close = () => controller.abort();
    res.once("close", close);
    try {
      const references = await storage.inspectReferences(parsed.data, controller.signal);
      if (!controller.signal.aborted) res.json(references);
    } catch (error) {
      if (!controller.signal.aborted) throw error;
    } finally {
      res.off("close", close);
    }
  });
  app.get("/api/storage-inspection/images/:key/preview", async (req, res) => {
    const preview = await storage.inspectImagePreview(req.params.key);
    res.setHeader("Cache-Control", "private, no-store");
    if (!preview) return void res.status(204).end();
    await sendAsset(res, preview);
  });
  app.post("/api/storage-inspection/cleanup", async (_req, res) => {
    res.json(await storage.cleanup());
  });
  app.post("/api/storage-inspection/open-folder", (_req, res) => {
    const command = process.platform === "darwin" ? "open" : process.platform === "win32" ? "explorer" : "xdg-open";
    spawn(command, [storage.directory], { detached: true, stdio: "ignore" }).unref();
    res.status(204).end();
  });
  app.get("/api/storage-inspection/:collection", async (req, res) => {
    res.json(await storage.inspectEntries(req.params.collection));
  });
  app.use("/api/storage/:collection", (req, res, next) => {
    if (!publicStorageCollections.some((name) => name === req.params.collection) && !req.params.collection.startsWith("plugin:") && !req.params.collection.startsWith("plugin-files:")) throw new StorageError("STORAGE_INVALID");
    next();
  });
  app.get("/api/storage/:collection", async (req, res) => {
    res.json(await storage.list(req.params.collection));
  });
  app.get("/api/storage/:collection/:key", async (req, res) => {
    const { collection, key } = req.params;
    const record = await storage.read(collection, key);
    if (collection !== "projects" || !Array.isArray(record?.value?.nodes)) return void res.json(record);
    const nodes = await Promise.all(record.value.nodes.map(async (node) => {
      const metadata = node.metadata;
      if (node.type !== "video" || !["error", "loading"].includes(metadata?.status) || !metadata.tasks?.length) return node;
      const last = metadata.tasks.at(-1);
      if (typeof last.taskId !== "string" || last.projectId !== key || last.nodeId !== node.id) return node;
      const task = (await storage.read("task", last.taskId))?.value?.snapshot;
      if (!task || task.target?.projectId !== key || task.target?.nodeId !== node.id) return node;
      if (task.status === "running") return { ...node, metadata: { ...metadata, status: "loading", errorDetails: void 0 } };
      if (task.status !== "completed" || task.result?.collection !== "media" || task.result.mimeType !== "video/mp4") return node;
      return {
        ...node,
        metadata: {
          ...metadata, status: "success", storageKey: task.result.key,
          mimeType: task.result.mimeType, errorDetails: void 0,
          tasks: metadata.tasks.filter((pending) => pending.taskId !== last.taskId),
        },
      };
    }));
    return void res.json({ ...record, value: { ...record.value, nodes } });
  });
  app.patch("/api/storage/library/state", express2.json({ limit: "30mb" }), async (req, res) => {
    const clientId = req.get("x-canvas-client-id");
    if (typeof clientId !== "string") throw new StorageError("STORAGE_INVALID");
    await storage.editAssetLibrary(req.body, clientId);
    res.status(204).end();
  });
  app.post("/api/storage/works/:key", express2.json({ limit: "30mb" }), async (req, res) => {
    const parsed = storageWriteSchema.safeParse(req.body);
    if (!parsed.success) throw new StorageError("STORAGE_INVALID");
    res.json(await storage.createWork(req.params.key, parsed.data.value, parsed.data.clientId));
  });
  app.post("/api/storage/works/:key/sync", express2.json({ limit: "30mb" }), async (req, res) => {
    const parsed = workSyncWriteSchema.safeParse(req.body);
    if (!parsed.success) throw new StorageError("STORAGE_INVALID");
    const { expected, next, clientId } = parsed.data;
    res.json(await storage.compareWorkSync(req.params.key, expected, next, clientId));
  });
  app.post("/api/storage/chats/:key/sync", express2.json({ limit: "30mb" }), async (req, res) => {
    const parsed = chatSyncWriteSchema.safeParse(req.body);
    if (!parsed.success) throw new StorageError("STORAGE_INVALID");
    const { expected, next, clientId } = parsed.data;
    res.json(Boolean(await storage.writeChat(req.params.key, next, clientId, expected)));
  });
  app.post("/api/storage/chats/:key/delete", express2.json({ limit: "30mb" }), async (req, res) => {
    const parsed = chatDeletionSchema.safeParse(req.body);
    if (!parsed.success || parsed.data.next.thread !== null) throw new StorageError("STORAGE_INVALID");
    res.json(await storage.writeChat(req.params.key, parsed.data.next, parsed.data.clientId));
  });
  app.post("/api/storage/:collection/:domainId/sync", express2.json({ limit: "30mb" }), async (req, res) => {
    const parsed = syncWriteSchema.safeParse(req.body);
    if (!req.params.collection.startsWith("plugin:") || !parsed.success) throw new StorageError("STORAGE_INVALID");
    const { expected, next, clientId } = parsed.data;
    res.json(await storage.comparePluginSyncData(req.params.collection.slice("plugin:".length), req.params.domainId, expected, next, clientId));
  });
  app.put("/api/storage/:collection/:key", express2.json({ limit: "30mb" }), async (req, res) => {
    const parsed = storageWriteSchema.extend({ deletion: projectDeletionSchema.optional() }).safeParse(req.body);
    if (!parsed.success) throw new StorageError("STORAGE_INVALID");
    const { value, clientId, deletion } = parsed.data;
    if (req.params.collection === "projects" && value === null) {
      res.status(403).json({ error: "PROJECT_DELETION_DISABLED", message: "\u9879\u76EE\u5220\u9664\u529F\u80FD\u5DF2\u6682\u505C\u3002" });
      return;
    }
    if (deletion && (req.params.collection !== "projects" || value !== null)) throw new StorageError("STORAGE_INVALID");
    const record2 = deletion ? await storage.deleteProject(req.params.key, deletion, clientId) : await storage.save(req.params.collection, req.params.key, value, clientId);
    if (req.params.collection === "chats" && value !== null && req.get("prefer") === "return=minimal") {
      res.set("x-canvas-updated-at", record2.value.updatedAt).status(204).end();
    } else res.json(record2);
  });
  app.delete("/api/storage/:collection/:key", async (req, res) => {
    if (req.params.collection === "projects") {
      res.status(403).json({ error: "PROJECT_DELETION_DISABLED", message: "\u9879\u76EE\u5220\u9664\u529F\u80FD\u5DF2\u6682\u505C\u3002" });
      return;
    }
    const clientId = req.get("x-canvas-client-id");
    if (typeof clientId !== "string") throw new StorageError("STORAGE_INVALID");
    res.json(await storage.save(req.params.collection, req.params.key, null, clientId));
  });
  app.get("/api/assets/:collection/:key", async (req, res) => {
    const asset2 = await storage.openAsset(assetCollection(req.params.collection), req.params.key);
    if (!asset2) return void res.sendStatus(404);
    await sendAsset(res, asset2);
  });
  app.put("/api/assets/:collection/:key", async (req, res) => {
    const clientId = req.headers["x-canvas-client-id"];
    if (typeof clientId !== "string") throw new StorageError("STORAGE_INVALID");
    const mime = req.headers["content-type"] ?? "application/octet-stream";
    await storage.saveAsset(assetCollection(req.params.collection), req.params.key, req, mime, clientId);
    res.json({ key: req.params.key, value: { mime } });
  });
  app.delete("/api/assets/:collection/:key", async (req, res) => {
    const clientId = req.headers["x-canvas-client-id"];
    if (typeof clientId !== "string") throw new StorageError("STORAGE_INVALID");
    await storage.removeAsset(assetCollection(req.params.collection), req.params.key, clientId);
    res.status(204).end();
  });
}
function watchStorage(socket, storage) {
  socket.send(JSON.stringify({ type: "ready", data: {} }));
  const unsubscribe = storage.subscribe((event) => {
    if (publicStorageCollections.some((name) => name === event.collection) || event.collection.startsWith("plugin:") || event.collection.startsWith("plugin-files:")) socket.send(JSON.stringify({ type: "change", data: event }));
  });
  socket.on("close", unsubscribe);
}

// ../../packages/server/src/server/models.ts
import { z as z21 } from "zod";

// ../../packages/model-runtime/src/channels.ts
import axios3 from "axios";
async function fetchChannelModels(baseUrl, apiKey, format2, mapUrl, signal) {
  const base = baseUrl.replace(/\/+$/, "");
  const root = /\/v1(?:beta)?$/i.test(base) ? base : `${base}/v1beta`;
  const endpoint = format2 === "gemini" ? `${root}/models` : buildModelApiUrl(baseUrl, "/models");
  const url = mapUrl(endpoint);
  try {
    const response = await axios3.get(url, {
      headers: format2 === "gemini" ? { "x-goog-api-key": apiKey, "Content-Type": "application/json" } : { Authorization: `Bearer ${apiKey}` },
      signal
    });
    if (response.data.error) throw new axios3.AxiosError("Model list failed", void 0, response.config, response.request, response);
    const names = format2 === "gemini" ? (response.data.models || []).map((item) => item.name?.replace(/^models\//, "")) : (response.data.data || []).map((item) => item.id);
    return names.filter((name) => Boolean(name)).sort((a, b) => a.localeCompare(b));
  } catch (error) {
    signal?.throwIfAborted();
    if (axios3.isCancel(error)) throw error;
    if (axios3.isAxiosError(error)) {
      const status = error.response?.status;
      console.warn("[channels] model list request failed", { status, code: error.code });
      if (status === 401 || status === 403 || error.response?.data?.error?.code === "invalid_api_key") throw new ModelExecutionError("MODEL_LIST_AUTH");
      if (status === 429) throw new ModelExecutionError("MODEL_LIST_LIMITED");
      if (!error.response) throw new ModelExecutionError(url !== endpoint ? "MODEL_PROXY" : "MODEL_LIST_CONNECTION");
    }
    throw new ModelExecutionError("MODEL_LIST_FAILED");
  }
}

// ../../packages/server/src/server/models.ts
import { appendFile } from "node:fs/promises";
import path9 from "node:path";
async function logModelFailure(storage, line) {
  try {
    await appendFile(path9.join(storage.directory, "private", "model-diagnostics.log"), `${(/* @__PURE__ */ new Date()).toISOString()} ${line.slice(0, 1e3)}
`, "utf8");
  } catch {
  }
}
function mountModels(app, storage, tasks) {
  app.post("/api/models/task", async (req, res) => {
    const input = taskSubmissionSchema.safeParse(req.body);
    if (!input.success) return void res.status(400).json({ error: { code: "MODEL_CONFIG_MISSING" } });
    try {
      res.status(202).json(await tasks.submit(input.data.taskId, input.data.request, input.data.target));
    } catch (error) {
      const info = modelErrorInfo(error);
      res.status(info.code === "MODEL_TASK_CONFLICT" ? 409 : 400).json({ error: info });
    }
  });
  app.post("/api/models/task/changes", async (req, res) => {
    const input = z21.array(z21.object({ taskId: z21.string(), revision: z21.string() })).nonempty().safeParse(req.body);
    if (!input.success) return void res.status(400).json({ error: { code: "MODEL_CONFIG_MISSING" } });
    const controller = new AbortController();
    const signal = AbortSignal.any([requestSignal(res), controller.signal]);
    try {
      res.json(await Promise.race(input.data.map(({ taskId, revision }) => tasks.read(taskId, revision, signal))));
    } catch (error) {
      if (!signal.aborted) res.status(503).json({ error: modelErrorInfo(error) });
    } finally {
      controller.abort();
    }
  });
  app.get("/api/models/task/:taskId", async (req, res) => {
    const signal = requestSignal(res);
    try {
      res.json(await tasks.read(req.params.taskId, typeof req.query.after === "string" ? req.query.after : void 0, signal));
    } catch (error) {
      if (signal.aborted) return;
      const info = modelErrorInfo(error);
      res.status(info.code === "MODEL_TASK_MISSING" ? 404 : 503).json({ error: info });
    }
  });
  app.post("/api/models/task/:taskId/resume", async (req, res) => {
    try {
      await tasks.resume(req.params.taskId);
      res.sendStatus(204);
    } catch (error) {
      res.status(400).json({ error: modelErrorInfo(error) });
    }
  });
  app.post("/api/models/task/:taskId/cancel", async (req, res) => {
    await tasks.cancel(req.params.taskId);
    res.sendStatus(204);
  });
  app.get("/api/channels", async (req, res) => {
    const saved = await storage.read("privateChannels", "channels");
    res.json(saved?.value ? { channels: publicChannels(saved.value) } : null);
  });
  app.put("/api/channels", async (req, res) => {
    const input = z21.object({ channels: channelsSchema, clientId: z21.string() }).safeParse(req.body);
    if (!input.success) throw new StorageError("STORAGE_INVALID");
    res.json(await saveChannels(storage, input.data.channels, input.data.clientId));
  });
  app.post("/api/channels/models", async (req, res) => {
    const input = z21.object({ groupId: z21.string(), format: z21.enum(["openai", "gemini"]) }).safeParse(req.body);
    if (!input.success) return void res.sendStatus(400);
    const signal = requestSignal(res);
    try {
      const { channel, group } = await findChannelGroup(storage, input.data.groupId);
      res.json(await fetchChannelModels(channel.baseUrl, group.apiKey, input.data.format, (url) => url, signal));
    } catch (error) {
      if (signal.aborted) return;
      if (error instanceof ModelExecutionError) return void res.status(502).json({ error: { code: error.code } });
      if (error instanceof Error && error.message === "MODEL_CONFIG_MISSING") return void res.status(400).json({ error: { code: "MODEL_CONFIG_MISSING" } });
      throw error instanceof StorageError ? error : new StorageError("STORAGE_UNAVAILABLE");
    }
  });
  app.post("/api/models/execute", async (req, res) => {
    const input = localModelRequestSchema.safeParse(req.body);
    if (!input.success || input.data.action === "video" || input.data.action === "video-query") return void res.status(400).json({ error: { code: "MODEL_CONFIG_MISSING" } });
    const signal = requestSignal(res);
    res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store", "X-Accel-Buffering": "no" });
    res.flushHeaders();
    const send = (event) => {
      if (!signal.aborted) res.write(`data: ${JSON.stringify(event)}

`);
    };
    const upstream = [];
    const sendUpstream = () => {
      if (upstream.length) send({ type: "upstream", upstream });
    };
    try {
      const result2 = await executeModel2(storage, input.data, signal, (text2) => send({ type: "text", text: text2 }), { onUpstream: (entry) => upstream.push(entry) });
      sendUpstream();
      send({ type: "result", result: result2 });
    } catch (error) {
      if (!signal.aborted) {
        sendUpstream();
        const detail = error instanceof Error ? error.message : String(error);
        console.error("[models] execute failed", input.data.action, input.data.call.model, detail);
        await logModelFailure(storage, `${input.data.action} ${input.data.call.model} ${detail}`);
        send({ type: "error", ...modelErrorInfo(error) });
      }
    } finally {
      res.end();
    }
  });
  app.post("/api/models/agent", async (req, res) => {
    const input = z21.object({ groupId: z21.string(), model: z21.string(), protocol: z21.enum(["responses", "chat-completions", "anthropic", "gemini"]), protocolHeaders: z21.object({ "anthropic-version": z21.string().optional(), "anthropic-beta": z21.string().optional(), "openai-beta": z21.string().optional() }), stream: z21.boolean(), body: z21.record(z21.unknown()) }).safeParse(req.body);
    if (!input.success) return void res.sendStatus(400);
    const signal = requestSignal(res);
    const { groupId, model, protocol, stream, body } = input.data;
    const failure2 = { error: { type: "api_error", code: "MODEL_FAILED", message: modelErrorMessages.MODEL_FAILED } };
    try {
      const { channel, group } = await findChannelGroup(storage, groupId);
      if (!group.apiKey || !group.models.some((item) => item.name === model && item.capability === "text")) throw new ModelExecutionError("MODEL_CONFIG_MISSING");
      const base = channel.baseUrl.replace(/\/+$/, "");
      const googleRoot = /\/v1(?:beta)?$/.test(base) ? base : `${base}/v1beta`;
      const url = protocol === "gemini" ? `${googleRoot}/models/${encodeURIComponent(model)}:${stream ? "streamGenerateContent?alt=sse" : "generateContent"}` : buildModelApiUrl(base, protocol === "responses" ? "/responses" : protocol === "anthropic" ? "/messages" : "/chat/completions");
      const headers = protocol === "gemini" ? { "x-goog-api-key": group.apiKey } : protocol === "anthropic" ? { "x-api-key": group.apiKey, "anthropic-version": "2023-06-01" } : { Authorization: `Bearer ${group.apiKey}` };
      const response = await fetch(url, { method: "POST", headers: { "content-type": "application/json", ...headers, ...input.data.protocolHeaders }, body: JSON.stringify(protocol === "gemini" ? body : { ...body, model }), signal });
      if (!response.ok) return void res.status(response.status).type(response.headers.get("content-type") ?? "application/json").send(await response.text());
      if (!response.headers.get("content-type")?.includes("text/event-stream")) {
        const data = await response.json();
        return void res.json(data);
      }
      res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store", "X-Accel-Buffering": "no" });
      res.flushHeaders();
      const parser = createParser({ onEvent: (event) => {
        if (event.data === "[DONE]") {
          res.write("data: [DONE]\n\n");
          return;
        }
        const data = JSON.parse(event.data);
        res.write(`${event.event ? `event: ${event.event}
` : ""}data: ${JSON.stringify(data)}

`);
      } });
      const decoder2 = new TextDecoder();
      const reader = response.body.getReader();
      const heartbeat = setInterval(() => res.write(": pending\n\n"), 12000);
      try {
        for (; ; ) {
          const chunk = await reader.read();
          if (chunk.done) break;
          parser.feed(decoder2.decode(chunk.value, { stream: true }));
        }
        parser.feed(decoder2.decode());
        parser.reset({ consume: true });
      } finally {
        clearInterval(heartbeat);
        await reader.cancel();
        reader.releaseLock();
      }
      res.end();
    } catch (error) {
      if (signal.aborted) return;
      const detail = error instanceof Error ? `${error.message} ${String(error.cause?.code ?? "")}` : String(error);
      console.error("[models] agent failed", protocol, model, detail);
      await logModelFailure(storage, `agent ${protocol} ${model} ${detail}`);
      modelErrorInfo(error);
      if (res.headersSent) {
        const event = protocol === "anthropic" ? { type: "error", ...failure2 } : protocol === "gemini" ? { error: { code: 500, status: "INTERNAL", message: modelErrorMessages.MODEL_FAILED } } : { type: "error", ...failure2 };
        res.end(`event: error
data: ${JSON.stringify(event)}

`);
      } else res.status(502).json(failure2);
    }
  });
}

// ../../packages/server/src/server/network.ts
import { pipeline as pipeline5 } from "node:stream/promises";
import axios4 from "axios";
var requestHeaders = /* @__PURE__ */ new Set(["accept", "accept-language", "authorization", "content-type", "depth", "range", "if-none-match", "if-modified-since", "if-match", "if-unmodified-since", "x-amz-date", "x-amz-content-sha256", "x-amz-security-token"]);
var responseHeaders = ["content-type", "content-range", "accept-ranges", "etag", "last-modified"];
var failure = { error: { code: "NETWORK_REQUEST_FAILED", message: "\u8BF7\u6C42\u672A\u5B8C\u6210\uFF0C\u8BF7\u68C0\u67E5\u76EE\u6807\u5730\u5740\u3001\u767B\u5F55\u4FE1\u606F\u6216\u7F51\u7EDC\u8FDE\u63A5\u540E\u91CD\u8BD5\u3002" } };
function mountNetwork(app) {
  app.all(["/api/network", "/api/network/sync"], async (req, res) => {
    const scoped = /^\/api\/network\/sync\/?$/i.test(req.path);
    if (scoped) res.setHeader("x-canvas-sync-proxy", "1");
    if (typeof req.query.url !== "string" || !URL.canParse(req.query.url)) return void res.status(400).json(failure);
    const target = new URL(req.query.url);
    if (!["http:", "https:"].includes(target.protocol) || target.username || target.password || target.origin === `http://${req.headers.host}`) return void res.status(400).json(failure);
    const controller = new AbortController();
    req.on("aborted", () => controller.abort());
    res.on("close", () => {
      if (!res.writableEnded) controller.abort();
    });
    const headers = {};
    for (const [name, value] of Object.entries(req.headers)) {
      if ((requestHeaders.has(name) || scoped && name === "cache-control") && typeof value === "string") headers[name] = value;
    }
    try {
      const upstream = await axios4.request({
        url: target.href,
        method: req.method,
        headers,
        ...scoped && { maxRedirects: 0 },
        data: req.headers["content-length"] || req.headers["transfer-encoding"] ? req : void 0,
        responseType: "stream",
        validateStatus: () => true,
        signal: controller.signal
      });
      res.status(upstream.status);
      res.setHeader("Content-Security-Policy", "sandbox; default-src 'none'");
      if (upstream.status >= 400) {
        upstream.data.destroy();
        return void res.json(failure);
      }
      for (const name of responseHeaders) {
        const value = upstream.headers[name];
        if (typeof value === "string") res.setHeader(name, value);
      }
      await pipeline5(upstream.data, res, { signal: controller.signal });
    } catch {
      if (controller.signal.aborted) return;
      if (res.headersSent) res.destroy();
      else res.status(502).json(failure);
    }
  });
}

// ../../packages/server/src/server/workspace-config.ts
function mountWorkspaceConfig(app, storage) {
  app.get("/api/workspace-config", async (req, res) => {
    const record2 = await storage.read("privateConfig", "workspace");
    if (!record2 || record2.value === null) return void res.json(record2);
    const config2 = storedWorkspaceConfigSchema.safeParse(record2.value);
    if (!config2.success) throw new StorageError("STORAGE_INVALID");
    res.json({ ...record2, value: config2.data });
  });
  app.put("/api/workspace-config", async (req, res) => {
    const input = storageWriteSchema.extend({ value: workspaceConfigSchema }).safeParse(req.body);
    if (!input.success) throw new StorageError("STORAGE_INVALID");
    const { value, clientId } = input.data;
    res.json(await storage.save("privateConfig", "workspace", value, clientId));
  });
  app.patch("/api/workspace-config", async (req, res) => {
    const input = storageWriteSchema.extend({ value: workspaceConfigMutationSchema }).safeParse(req.body);
    if (!input.success) throw new StorageError("STORAGE_INVALID");
    res.json(await storage.updateWorkspaceConfig(input.data.value, input.data.clientId));
  });
}

// ../../packages/server/src/server/http.ts
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";

// ../../packages/server/src/server/mcp.ts
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import { toJsonSchemaCompat } from "@modelcontextprotocol/sdk/server/zod-json-schema-compat.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z as z22 } from "zod";

// ../../packages/shared/src/canvas/tools/errors.ts
var messages = {
  EPISODE_SOURCE_INVALID: "\u8BF7\u9009\u62E9\u5F53\u524D\u753B\u5E03\u4E2D\u5DF2\u5B8C\u6210\u4E14\u53EF\u8BFB\u53D6\u7684\u89C6\u9891\u3002",
  EPISODE_TRIM_INVALID: "\u955C\u5934\u51FA\u70B9\u5FC5\u987B\u665A\u4E8E\u5165\u70B9\uFF0C\u5165\u70B9\u987B\u4F4D\u4E8E\u7D20\u6750\u65F6\u957F\u5185\u3002",
  EPISODE_LOCAL_ONLY: "\u6210\u7247\u5BFC\u51FA\u9700\u8981\u672C\u5730\u5DE5\u4F5C\u53F0\u3002",
  EPISODE_RENDER_FAILED: "\u6210\u7247\u6E32\u67D3\u5931\u8D25\uFF0C\u8BF7\u68C0\u67E5\u5DE5\u4F5C\u533A\u548C FFmpeg\u3002",
  CANVAS_DISCONNECTED: "\u76EE\u6807\u7F51\u9875\u5DF2\u65AD\u5F00\uFF0C\u8BF7\u91CD\u65B0\u8FDE\u63A5\u540E\u7EE7\u7EED\u3002",
  CANVAS_NOT_OPEN: "\u8BF7\u5148\u6253\u5F00\u5177\u4F53\u753B\u5E03\uFF0C\u518D\u6267\u884C\u6B64\u64CD\u4F5C\u3002",
  CANVAS_CHANGED: "\u5F53\u524D\u753B\u5E03\u5DF2\u5207\u6362\uFF0C\u8BF7\u91CD\u65B0\u8BFB\u53D6\u76EE\u6807\u753B\u5E03\u540E\u7EE7\u7EED\u3002",
  CANVAS_TIMEOUT: "\u753B\u5E03\u5C1A\u672A\u8FD4\u56DE\u7ED3\u679C\uFF0C\u8BF7\u5148\u67E5\u770B\u5B9E\u9645\u72B6\u6001\uFF0C\u4E0D\u8981\u91CD\u590D\u63D0\u4EA4\u751F\u6210\u3002",
  UNKNOWN_TOOL: "\u8BE5\u5DE5\u5177\u4E0D\u5B58\u5728\uFF0C\u8BF7\u91CD\u65B0\u52A0\u8F7D\u5DE5\u5177\u5217\u8868\u3002",
  TOOL_CANCELLED: "\u672C\u6B21\u64CD\u4F5C\u5DF2\u7531\u7528\u6237\u53D6\u6D88\u6216\u4E2D\u65AD\u3002\u8BF7\u7B49\u5F85\u7528\u6237\u7EE7\u7EED\uFF0C\u4E0D\u8981\u81EA\u52A8\u91CD\u8BD5\u3002",
  INVALID_ARGUMENTS: "\u53C2\u6570\u4E0D\u7B26\u5408\u5DE5\u5177\u8981\u6C42\uFF0C\u8BF7\u6309\u5DE5\u5177\u8BF4\u660E\u4FEE\u6539\u3002",
  INVALID_PATH: "\u8BF7\u63D0\u4F9B\u672C\u7AD9\u9875\u9762\u8DEF\u5F84\u3002",
  NODE_NOT_FOUND: "\u90E8\u5206\u8282\u70B9\u5DF2\u4E0D\u5B58\u5728\uFF0C\u8BF7\u91CD\u65B0\u8BFB\u53D6\u753B\u5E03\u5E76\u4F7F\u7528\u73B0\u6709\u8282\u70B9 ID\u3002",
  STORAGE_UNAVAILABLE: "\u753B\u5E03\u5C1A\u672A\u4FDD\u5B58\uFF0C\u8BF7\u786E\u8BA4\u4FDD\u5B58\u4F4D\u7F6E\u53EF\u7528\u540E\u91CD\u8BD5\u3002",
  CONNECTION_ID_EXISTS: "\u8FDE\u7EBF ID \u5DF2\u5B58\u5728\uFF0C\u8BF7\u4F7F\u7528\u65B0\u7684 ID\u3002",
  NODE_ID_EXISTS: "\u8282\u70B9 ID \u5DF2\u5B58\u5728\uFF0C\u8BF7\u4F7F\u7528\u65B0\u7684 ID\u3002",
  GROUP_NOT_FOUND: "\u6307\u5B9A\u7EC4\u4E0D\u5B58\u5728\uFF0C\u6216\u6240\u9009\u8282\u70B9\u5C1A\u672A\u5206\u7EC4\u3002",
  GROUP_REQUIRES_MEMBERS: "\u6253\u7EC4\u81F3\u5C11\u9700\u8981\u4E24\u4E2A\u6210\u5458\uFF0C\u8BF7\u8865\u5145\u8282\u70B9\u3002",
  GROUP_MEMBER_INVALID: "\u6210\u5458\u5FC5\u987B\u662F\u5F53\u524D\u753B\u5E03\u4E2D\u5B58\u5728\u7684\u666E\u901A\u8282\u70B9\uFF0C\u4E0D\u80FD\u5305\u542B\u7EC4\u3002",
  GROUP_CONNECTION_TARGET: "\u7EC4\u53EA\u80FD\u4F5C\u4E3A\u8FDE\u7EBF\u6765\u6E90\uFF0C\u8BF7\u8FDE\u63A5\u5230\u9700\u8981\u751F\u6210\u7684\u8282\u70B9\u3002",
  ASSET_NOT_FOUND: "\u6307\u5B9A\u7D20\u6750\u4E0D\u5B58\u5728\uFF0C\u8BF7\u91CD\u65B0\u67E5\u8BE2\u7D20\u6750\u5217\u8868\u3002",
  REFERENCE_IMAGE_MISSING: "\u5F53\u524D\u9879\u76EE\u627E\u4E0D\u5230\u8FD9\u5F20\u53C2\u8003\u56FE\uFF0C\u8BF7\u91CD\u65B0\u9009\u62E9\u6216\u4E0A\u4F20\u3002",
  CANVAS_TOOL_FAILED: "\u64CD\u4F5C\u672A\u5B8C\u6210\uFF0C\u8BF7\u68C0\u67E5\u5F53\u524D\u753B\u5E03\u548C\u53C2\u6570\u540E\u91CD\u8BD5\u3002"
};
function canvasToolError(error) {
  const value = error instanceof Error ? error.name === "AbortError" ? "TOOL_CANCELLED" : error.name === "ZodError" ? "INVALID_ARGUMENTS" : "code" in error && typeof error.code === "string" ? error.code : error.message : "CANVAS_TOOL_FAILED";
  const code = Object.hasOwn(messages, value) ? value : "CANVAS_TOOL_FAILED";
  return { code, message: messages[code] };
}

// ../../packages/server/src/server/mcp.ts
var routing = { projectId: z22.string().optional().describe("\u9996\u6B21\u8BFB\u53D6\u8FD4\u56DE\u7684\u9879\u76EE ID\uFF1B\u540E\u7EED\u4F20\u5165\u53EF\u963B\u6B62\u8BEF\u64CD\u4F5C\u5207\u6362\u540E\u7684\u753B\u5E03\u3002") };
var builtins = toolNames.map((name) => {
  const readOnlyHint = ["canvas_get_state", "canvas_get_nodes", "canvas_list_models", "canvas_list_references", "canvas_view_image", "generation_get_status", "prompts_search", "assets_list"].includes(name);
  return {
    name,
    description: toolDescriptions[name],
    inputSchema: toJsonSchemaCompat(toolInputSchemas[name].extend(routing)),
    annotations: { readOnlyHint, ...readOnlyHint && { destructiveHint: false, idempotentHint: true } }
  };
});
function createCanvasMcpServer(callTool, listPlugins = async () => []) {
  const server = new Server({ name: "infinite-canvas", version: VERSION }, { capabilities: { tools: {} }, instructions: AGENT_PROMPT });
  server.setRequestHandler(ListToolsRequestSchema, async (_2, { signal }) => {
    const plugins = (await listPlugins(signal)).map(({ name, description, binding, inputSchema, outputSchema, readOnly }) => ({
      name,
      description,
      outputSchema,
      annotations: { readOnlyHint: readOnly },
      inputSchema: { type: "object", properties: {
        binding: { type: "string", enum: [binding] },
        input: inputSchema,
        projectId: { type: "string" }
      }, required: ["binding", "input"], additionalProperties: false }
    }));
    return { tools: [...builtins, ...plugins] };
  });
  server.setRequestHandler(CallToolRequestSchema, async ({ params }, { signal }) => {
    try {
      const { projectId: projectId2, ...args } = z22.object(routing).passthrough().parse(params.arguments ?? {});
      const plugin = !isToolName(params.name);
      if (plugin && !agentToolNameSchema.safeParse(params.name).success) throw new Error("UNKNOWN_TOOL");
      const input = isToolName(params.name) ? parseToolInput(params.name, args) : agentToolCallSchema.parse(args);
      const result2 = await callTool(params.name, input, void 0, projectId2, signal);
      const { image, ...rest } = result2 ?? {};
      return { content: [...image ? [{ type: "image", data: image.data, mimeType: image.mimeType }] : [], { type: "text", text: JSON.stringify(image ? rest : result2) }], ...plugin && { structuredContent: result2 } };
    } catch (error) {
      logger.error("Canvas MCP tool failed", { name: params.name, error });
      return { isError: true, content: [{ type: "text", text: JSON.stringify(canvasToolError(error)) }] };
    }
  });
  return server;
}
async function startMcpServer() {
  const config2 = loadConfig(true);
  async function request2(path13, input, signal) {
    const response = await fetch(new URL(path13, config2.url), {
      method: "POST",
      signal,
      headers: { "content-type": "application/json" },
      body: JSON.stringify(input)
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error?.code ?? "CANVAS_TOOL_FAILED");
    return body.result;
  }
  const server = createCanvasMcpServer(
    (name, input, clientId, projectId2, signal) => request2("/api/tools", { name, input, clientId, projectId: projectId2 }, signal),
    async (signal) => agentToolDescriptorSchema.array().parse(await request2("/api/tools/list", {}, signal))
  );
  await server.connect(new StdioServerTransport());
}

// ../../packages/server/src/server/http.ts
function createCanvasHttpApp(config2, session, options) {
  const app = express3();
  app.disable("x-powered-by");
  app.use((req, res, next) => {
    if (!["127.0.0.1", "localhost", "[::1]"].includes(req.hostname)) return void res.sendStatus(403);
    res.setHeader("Cache-Control", "no-store");
    res.setHeader("X-Content-Type-Options", "nosniff");
    const origin = req.headers.origin;
    const sameOrigin = !origin || origin === `http://${req.headers.host}`;
    const storageRequest = /^\/api\/(?:canvas-traces|episode-render|archive|storage|storage-inspection|assets|models|channels|network|workspace-config|plugins)(?:\/|$)/i.test(req.path);
    if (storageRequest && !sameOrigin) return void res.sendStatus(403);
    res.setHeader("Vary", "Origin");
    res.setHeader("Access-Control-Allow-Headers", "content-type,x-canvas-client-id,x-canvas-project-id,mcp-protocol-version,mcp-session-id");
    res.setHeader("Access-Control-Allow-Methods", "GET,POST,DELETE,OPTIONS");
    res.setHeader("Access-Control-Allow-Private-Network", "true");
    if (origin && !storageRequest) res.setHeader("Access-Control-Allow-Origin", origin);
    if (req.method === "OPTIONS" && (req.headers["access-control-request-method"] || !/^\/api\/network\/sync\/?$/i.test(req.path))) return void res.sendStatus(204);
    const protectedRoute = storageRequest || /^\/(?:mcp|api\/tools(?:\/list)?)\/?$/i.test(req.path) || ["/canvas/state", "/canvas/activate", "/canvas/result"].includes(req.path) && req.method === "POST";
    if (protectedRoute && !sameOrigin) return void res.sendStatus(403);
    next();
  });
  if (options) mountStorage(app, options.storage);
  if (options) mountNetwork(app);
  app.use(["/api/models", "/api/channels", "/api/workspace-config"], express3.json({ limit: Infinity }));
  app.use(express3.json({ limit: "30mb" }));
  if (options) {
    mountEpisodeRender(app, options.storage);
    mountAssetDerivation(app, options.storage);
  }
  if (options?.plugins) mountPlugins(app, options.plugins);
  if (options) mountModels(app, options.storage, options.tasks ?? new ModelTasks(options.storage));
  if (options) mountWorkspaceConfig(app, options.storage);
  app.get("/health", (_req, res) => res.json(session.health()));
  app.get("/config", (_req, res) => res.json({ ok: true, protocolVersion: AGENT_PROTOCOL_VERSION, url: config2.url, mcp: config2.mcp }));
  app.post("/canvas/state", (req, res) => {
    session.updateState(req.query.clientId, req.body.snapshot, req.body.pluginTools === true);
    res.json({ ok: true });
  });
  app.post("/canvas/activate", (req, res) => {
    session.activateClient(req.query.clientId);
    res.json({ ok: true });
  });
  app.post("/canvas/result", (req, res) => {
    const ok = session.resolveResult(req.query.clientId, req.body);
    res.status(ok ? 200 : 409).json({ ok });
  });
  app.post("/api/tools/list", async (req, res) => {
    res.json({ ok: true, result: await session.listPluginTools(req.body.clientId, req.body.projectId, requestSignal(res)) });
  });
  app.post("/api/tools", async (req, res) => {
    res.json({ ok: true, result: await session.callTool(req.body.name, req.body.input, req.body.clientId, req.body.projectId, requestSignal(res)) });
  });
  app.post("/mcp", async (req, res) => {
    const targetClientId = req.headers["x-canvas-client-id"];
    const projectId2 = req.headers["x-canvas-project-id"];
    const connection = requestSignal(res);
    const server = createCanvasMcpServer(
      (name, input, clientId, requestedProjectId, signal) => session.callTool(name, input, targetClientId ?? clientId, projectId2 ?? requestedProjectId, signal ? AbortSignal.any([connection, signal]) : connection),
      (signal) => session.listPluginTools(targetClientId, projectId2, AbortSignal.any([connection, signal]))
    );
    const transport = new StreamableHTTPServerTransport({ sessionIdGenerator: void 0, enableJsonResponse: true });
    res.on("close", () => {
      void transport.close();
      void server.close();
    });
    await server.connect(transport);
    await transport.handleRequest(req, res, req.body);
  });
  app.get("/mcp", (_req, res) => res.sendStatus(405));
  app.delete("/mcp", (_req, res) => res.sendStatus(405));
  if (options?.web) {
    const web = options.web;
    app.use((req, res, next) => req.path === "/api" || req.path.startsWith("/api/") ? next() : web(req, res, next));
  }
  app.use((_req, res) => res.status(404).json({ ok: false, error: "\u8BE5\u64CD\u4F5C\u4E0D\u5B58\u5728\u3002" }));
  app.use((error, req, res, _next) => {
    logger.error("Canvas MCP request failed", { path: req.path, name: req.body?.name, clientId: req.body?.clientId, error });
    if (error instanceof StorageError) return void res.status(400).json({ ok: false, error: { code: error.code, message: error.message } });
    res.status(500).json({ ok: false, error: /^\/api\/(?:archive|storage|storage-inspection|assets)(?:\/|$)/i.test(req.path) ? { code: "STORAGE_UNAVAILABLE", message: new StorageError("STORAGE_UNAVAILABLE").message } : canvasToolError(error) });
  });
  return app;
}
function mountEventSockets(http, session, storage) {
  const sockets = new WebSocketServer({ noServer: true });
  http.on("upgrade", (req, socket, head) => {
    const url = new URL(req.url, "http://127.0.0.1");
    if (url.pathname !== "/events" && url.pathname !== "/api/storage/events") return;
    if (!["127.0.0.1", "localhost", "[::1]"].includes(new URL(`http://${req.headers.host}`).hostname) || req.headers.origin !== `http://${req.headers.host}`) return void socket.destroy();
    sockets.handleUpgrade(req, socket, head, (client) => {
      if (url.pathname === "/api/storage/events") return watchStorage(client, storage);
      const clientId = url.searchParams.get("clientId");
      if (!clientId) return void client.close(1008);
      session.openEvents(clientId, client);
    });
  });
}

// ../../packages/server/src/server/web.ts
import express4 from "express";
import path10 from "node:path";
function createStaticWeb(directory) {
  const router = express4.Router();
  router.use(express4.static(directory, { setHeaders(res, file) {
    if (file.includes(`${path10.sep}assets${path10.sep}`)) res.setHeader("Cache-Control", "private, no-cache");
  } }));
  router.get("/{*path}", (req, res, next) => {
    if (path10.extname(req.path)) return next();
    res.sendFile("index.html", { root: directory });
  });
  return router;
}

// ../../packages/server/src/index.ts
async function startLocalServer(options) {
  if ("directory" in options.web) await access(path11.join(options.web.directory, "index.html"));
  const storage = await FsStorage.open(options.dataDirectory);
  const plugins = new PluginManager(storage, options.skipThirdPartyPlugins);
  let tasks;
  const config2 = { url: `http://127.0.0.1:${options.port}`, mcp: options.mcp };
  const http = createServer();
  let web;
  let stopping;
  const close = () => stopping ??= (async () => {
    const closed = new Promise((resolve) => http.close(() => resolve()));
    try {
      try {
        await tasks?.close();
      } finally {
        try {
          await plugins.close();
        } finally {
          const results2 = await Promise.allSettled([storage.close(), web?.close()]);
          for (const result2 of results2) if (result2.status === "rejected") throw result2.reason;
        }
      }
    } finally {
      http.closeAllConnections();
      await closed;
    }
  })();
  try {
    tasks = new ModelTasks(storage);
    await tasks.ready;
    const middleware = "directory" in options.web ? createStaticWeb(options.web.directory) : (web = await options.web.create(http)).middleware;
    const session = new CanvasSession();
    http.on("request", createCanvasHttpApp(config2, session, { storage, web: middleware, plugins, tasks }));
    mountEventSockets(http, session, storage);
    await new Promise((resolve, reject) => {
      http.once("error", reject);
      http.listen(options.port, "127.0.0.1", () => {
        http.off("error", reject);
        resolve();
      });
    });
    config2.url = `http://127.0.0.1:${http.address().port}`;
  } catch (error) {
    try {
      await close();
    } finally {
      throw error;
    }
  }
  return { url: config2.url, close };
}

// src/cli.ts
async function runCli(web, entryUrl) {
  const desktop = process.env.INFINITE_CANVAS_DESKTOP_HOST === "1" && typeof process.send === "function";
  try {
    const { values, positionals } = parseArgs({
      allowPositionals: true,
      options: { registry: { type: "string" }, "data-dir": { type: "string", default: path12.join(homedir(), ".infinite-canvas", "workspace") }, port: { type: "string", default: String(DEFAULT_PORT) }, open: { type: "boolean" }, "skip-plugins": { type: "boolean" }, help: { type: "boolean", short: "h" }, debug: { type: "boolean" } }
    });
    if (values.help) {
      console.log("\u7528\u6CD5\uFF1Ainfinite-canvas serve [--data-dir <\u76EE\u5F55>] [--port <\u7AEF\u53E3>] [--open] [--skip-plugins]\n      infinite-canvas mcp\n      infinite-canvas plugin add|update|remove|enable|disable|list|registry\n\nserve \u542F\u52A8\u753B\u5E03\u5E76\u628A\u4E1A\u52A1\u6570\u636E\u4FDD\u5B58\u5728\u76EE\u5F55\u4E2D\uFF1Bmcp \u8FDE\u63A5\u5DF2\u542F\u52A8\u7684\u670D\u52A1\u3002\n--skip-plugins \u672C\u6B21\u8DF3\u8FC7\u7B2C\u4E09\u65B9\u63D2\u4EF6\u542F\u52A8\uFF0C\u4FDD\u7559\u6570\u636E\u548C\u542F\u7528\u9009\u62E9\uFF0C\u53EF\u5728\u63D2\u4EF6\u8BBE\u7F6E\u4E2D\u9010\u4E2A\u91CD\u65B0\u542F\u7528\u3002\n\u9700\u8981 Node.js 22 \u6216\u66F4\u9AD8\u7248\u672C\u3002\u6309 Ctrl+C \u505C\u6B62\u670D\u52A1\u3002");
    } else if (positionals[0] === "plugin") {
      await runPluginCommand(positionals.slice(1), path12.resolve(values["data-dir"]), values.registry);
    } else if (positionals.length === 1 && positionals[0] === "mcp") {
      await startMcpServer();
    } else if (positionals.length === 0 || positionals.length === 1 && positionals[0] === "serve") {
      const port = Number(values.port);
      if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("INVALID_PORT");
      const development = entryUrl.endsWith(".ts");
      const dataDirectory = path12.resolve(values["data-dir"]);
      const mcp = development ? { command: process.execPath, args: ["--import", import.meta.resolve("tsx"), fileURLToPath(entryUrl), "mcp"] } : { command: process.execPath, args: [fileURLToPath(entryUrl), "mcp"] };
      const urlFile = path12.join(dataDirectory, ".canvas.url");
      const service = await startLocalServer({ dataDirectory, web, port, skipThirdPartyPlugins: values["skip-plugins"], mcp: development ? mcp : void 0 }).catch(async (error) => {
        if (desktop || !(error instanceof StorageError && error.code === "WORKSPACE_LOCKED")) throw error;
        const url = await readFile6(urlFile, "utf8").catch(() => "");
        if (!url || !await fetch(`${url}/health`).then((response) => response.ok, () => false)) throw error;
        return url;
      });
      if (typeof service === "string") {
        console.log(`\u65E0\u9650\u753B\u5E03\u5DF2\u5728\u8FD0\u884C\uFF0C\u76F4\u63A5\u4F7F\u7528\u5DF2\u6709\u670D\u52A1
\u6253\u5F00\u5730\u5740\uFF1A${service}
\u6570\u636E\u76EE\u5F55\uFF1A${dataDirectory}`);
        if (values.open) await open2(service).catch(() => console.error("\u672A\u80FD\u81EA\u52A8\u6253\u5F00\u6D4F\u89C8\u5668\uFF0C\u8BF7\u590D\u5236\u4E0A\u65B9\u5730\u5740\u6253\u5F00\u3002"));
        return;
      }
      try {
        await writeFile5(urlFile, service.url);
        saveConfig({ url: service.url });
      } catch (error) {
        await service.close();
        throw error;
      }
      const stop = () => {
        void service.close().catch(() => {
          console.error("\u505C\u6B62\u4FDD\u5B58\u65F6\u9047\u5230\u95EE\u9898\uFF0C\u8BF7\u4FDD\u7559\u6570\u636E\u76EE\u5F55\u540E\u91CD\u8BD5\u3002");
          process.exitCode = 1;
        }).finally(() => {
          if (desktop && process.connected) process.disconnect();
        });
      };
      process.once("SIGINT", stop);
      process.once("SIGTERM", stop);
      if (desktop) {
        process.once("disconnect", stop);
        if (!process.connected) {
          await service.close();
          return;
        }
        process.send({ type: "ready", url: service.url }, (error) => {
          if (error) stop();
        });
        return;
      }
      console.log(`\u65E0\u9650\u753B\u5E03
\u6253\u5F00\u5730\u5740\uFF1A${service.url}
\u6570\u636E\u76EE\u5F55\uFF1A${dataDirectory}
MCP \u5730\u5740\uFF1A${service.url}/mcp`);
      console.log(JSON.stringify({ mcpServers: { "infinite-canvas": mcp } }, null, 2));
      if (values.open) await open2(service.url).catch(() => console.error("\u672A\u80FD\u81EA\u52A8\u6253\u5F00\u6D4F\u89C8\u5668\uFF0C\u8BF7\u590D\u5236\u4E0A\u65B9\u5730\u5740\u6253\u5F00\u3002"));
    } else {
      throw new Error("INVALID_COMMAND");
    }
  } catch (error) {
    const code = error instanceof Error && "code" in error ? error.code : error instanceof Error ? error.message : "";
    const messages2 = {
      EADDRINUSE: "\u7AEF\u53E3\u5DF2\u88AB\u5360\u7528\uFF0C\u8BF7\u505C\u6B62\u5DF2\u6709\u7A0B\u5E8F\uFF0C\u6216\u4F7F\u7528 --port \u9009\u62E9\u5176\u4ED6\u7AEF\u53E3\u3002",
      ENOENT: "\u627E\u4E0D\u5230\u542F\u52A8\u6240\u9700\u6587\u4EF6\uFF0C\u8BF7\u68C0\u67E5\u5B89\u88C5\u662F\u5426\u5B8C\u6574\u3002",
      INVALID_PORT: "\u7AEF\u53E3\u5FC5\u987B\u662F 1 \u5230 65535 \u4E4B\u95F4\u7684\u6574\u6570\u3002",
      INVALID_COMMAND: "\u672A\u77E5\u547D\u4EE4\uFF0C\u8BF7\u8FD0\u884C infinite-canvas --help \u67E5\u770B\u7528\u6CD5\u3002"
    };
    const message2 = error instanceof StorageError ? error.message : messages2[String(code)] ?? "\u65E0\u6CD5\u542F\u52A8\u753B\u5E03\uFF0C\u8BF7\u68C0\u67E5\u547D\u4EE4\u53C2\u6570\u548C\u6570\u636E\u76EE\u5F55\u6743\u9650\u3002";
    console.error(message2);
    if (desktop && process.connected) process.send({ type: "failed", code: String(code) }, () => {
      if (process.connected) process.disconnect();
    });
    process.exitCode = 1;
  }
}

// src/index.ts
await runCli({ directory: fileURLToPath2(new URL("./ui/", import.meta.url)) }, import.meta.url);
/*! Bundled license information:

aws4fetch/dist/aws4fetch.esm.mjs:
  (**
   * @license MIT <https://opensource.org/licenses/MIT>
   * @copyright Michael Hart 2024
   *)
*/
