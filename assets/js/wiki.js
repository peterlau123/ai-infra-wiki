/*
 * Obsidian 双链 -> 站点链接
 *
 * 静态站点无法像 Obsidian 那样按文件名解析双链，因此由 layout 生成
 * 「文件名 -> URL」映射表，在浏览器端把以下写法替换为真实链接/图片：
 *
 *   [[笔记]]            -> 站内链接
 *   [[笔记\|别名]]       -> 站内链接（带别名）
 *   [[#标题]]           -> 当前页标题锚点
 *   ![[图片.png]]       -> <img>
 *   ![[图片.png\|300]]   -> <img width="300">
 *
 * 目标不存在时渲染为带虚线的 span，不产生 404。
 */
(function () {
  'use strict';

  var SKIP = {
    SCRIPT: 1, STYLE: 1, CODE: 1, PRE: 1, A: 1, TEXTAREA: 1,
    H1: 1, H2: 1, H3: 1, H4: 1, H5: 1, H6: 1
  };
  var IMAGE_EXT = /\.(png|jpe?g|gif|webp|bmp|svg|avif)$/i;
  var LINK_RE = /(!?)\[\[([^\[\]]+?)\]\]/g;

  var pageMap = new Map();     // 笔记名(小写) -> url
  var assetMap = new Map();    // 附件名(小写) -> 相对 url
  var headings = new Map();    // 标题文本(小写) -> 锚点 id

  function readJson(id, fallback) {
    var el = document.getElementById(id);
    if (!el) return fallback;
    try {
      var data = JSON.parse(el.textContent.trim());
      return data || fallback;
    } catch (err) {
      return fallback;
    }
  }

  /* ---------- 初始化映射 ---------- */

  function initMaps() {
    readJson('wiki-page-map', []).forEach(function (e) {
      if (e && e.n) pageMap.set(String(e.n).toLowerCase(), e.u);
    });
    readJson('wiki-asset-map', []).forEach(function (e) {
      if (e && e.n) assetMap.set(String(e.n).toLowerCase(), e.u);
    });
  }

  function indexHeadings(root) {
    var list = root.querySelectorAll('h1, h2, h3, h4, h5, h6');
    for (var i = 0; i < list.length; i++) {
      var h = list[i];
      if (!h.id) continue;
      var text = (h.textContent || '').trim().toLowerCase();
      if (text && !headings.has(text)) headings.set(text, h.id);
    }
  }

  /* ---------- 解析 ---------- */

  function resolvePage(target) {
    var raw = target.trim();
    if (!raw) return null;

    if (raw.charAt(0) === '#') {
      var id = headings.get(raw.slice(1).trim().toLowerCase());
      return id ? '#' + id : null;
    }

    if (pageMap.has(raw.toLowerCase())) return pageMap.get(raw.toLowerCase());
    var base = raw.split('/').pop().replace(/\.md$/i, '');
    if (pageMap.has(base.toLowerCase())) return pageMap.get(base.toLowerCase());
    return null;
  }

  function resolveAsset(target) {
    var raw = target.trim();
    if (!raw) return null;
    var name = raw.split('/').pop();
    if (assetMap.has(raw.toLowerCase())) return assetMap.get(raw.toLowerCase());
    if (assetMap.has(name.toLowerCase())) return assetMap.get(name.toLowerCase());
    return null;
  }

  /* 解析 [[目标]] / [[目标|别名]] 的内部内容 */
  function splitCell(inner) {
    var out = [];
    var buf = '';
    for (var i = 0; i < inner.length; i++) {
      var ch = inner.charAt(i);
      if (ch === '\\' && inner.charAt(i + 1) === '|') {
        buf += '|';
        i++;
      } else if (ch === '|') {
        out.push(buf);
        buf = '';
      } else {
        buf += ch;
      }
    }
    out.push(buf);
    return out;
  }

  /* ---------- 文本节点处理 ---------- */

  function processText(node) {
    var text = node.nodeValue;
    if (!text || text.indexOf('[[') === -1) return;

    LINK_RE.lastIndex = 0;
    if (!LINK_RE.test(text)) return;
    LINK_RE.lastIndex = 0;

    var frag = document.createDocumentFragment();
    var last = 0;
    var m;

    while ((m = LINK_RE.exec(text)) !== null) {
      if (m.index > last) {
        frag.appendChild(document.createTextNode(text.slice(last, m.index)));
      }

      var isEmbed = m[1] === '!';
      var cells = splitCell(m[2]);
      var target = (cells[0] || '').trim();
      var alias = (cells[1] || '').trim();
      var label = alias || target;

      if (isEmbed && IMAGE_EXT.test(target)) {
        var src = resolveAsset(target);
        var img = document.createElement('img');
        img.className = 'wikilink-embed';
        img.alt = target.split('/').pop();
        img.loading = 'lazy';
        if (/^\d+$/.test(alias)) {
          img.setAttribute('width', alias);        // Obsidian 的 ![[img|300]]
        }
        if (src) {
          img.src = src;
        } else {
          img.alt = '缺失图片：' + target;
          img.className += ' wikilink-embed--missing';
        }
        frag.appendChild(img);
      } else {
        var url = resolvePage(target) || resolveAsset(target);
        if (url) {
          var a = document.createElement('a');
          a.href = url;
          a.className = 'wikilink';
          a.textContent = label;
          frag.appendChild(a);
        } else {
          var span = document.createElement('span');
          span.className = 'wikilink wikilink--missing';
          span.title = '未找到页面：' + target;
          span.textContent = label;
          frag.appendChild(span);
        }
      }

      last = m.index + m[0].length;
    }

    if (last < text.length) {
      frag.appendChild(document.createTextNode(text.slice(last)));
    }
    node.parentNode.replaceChild(frag, node);
  }

  function run() {
    var root = document.querySelector('main') || document.body;
    initMaps();
    indexHeadings(root);

    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        if (!n.nodeValue || n.nodeValue.indexOf('[[') === -1) return NodeFilter.FILTER_REJECT;
        var p = n.parentNode;
        while (p && p !== root) {
          if (SKIP[p.nodeName]) return NodeFilter.FILTER_REJECT;
          p = p.parentNode;
        }
        return NodeFilter.FILTER_ACCEPT;
      }
    });

    var nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(processText);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', run);
  } else {
    run();
  }
})();
