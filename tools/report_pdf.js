// Print docs/report/REPORT.md to PDF. Needs pandoc, Playwright (Chromium), mermaid and katex:
//   npm i playwright mermaid katex      then      node tools/report_pdf.js <node_modules folder> <output.pdf>
const {execFileSync} = require('child_process'), fs = require('fs'), path = require('path'), url = require('url');
const root = path.resolve(__dirname, '..'), mods = path.resolve(process.argv[2]), out = path.resolve(process.argv[3]);
const dir = path.join(root, 'docs', 'report'), page = path.join(dir, '.print.html'), f = p => url.pathToFileURL(path.join(mods, p)).href;
const body = execFileSync('pandoc', ['-f', 'gfm+tex_math_dollars', '-t', 'html', '--katex', path.join(dir, 'REPORT.md')], {encoding: 'utf8', maxBuffer: 1e8})
  // Links to files of the repository would point into this computer's disk. Send them to GitHub instead.
  .replace(/href="((?:\.\.\/)+)([^"]+)"/g, (_, up, rest) => `href="https://github.com/kethanareddytukiakula/roguetrace/blob/main/${path.posix.join('docs/report', up, rest)}"`);
const css = `body{font:10.5pt/1.5 "Liberation Sans",Arial,sans-serif;color:#191919;max-width:none}h1{font-size:22pt;line-height:1.2}h2{font-size:15pt;margin-top:1.6em;border-bottom:1px solid #ddd;padding-bottom:3px}
h3{font-size:12pt}h1,h2,h3{break-after:avoid}table{border-collapse:collapse;width:100%;font-size:8.6pt;margin:10px 0;break-inside:avoid}tr{break-inside:avoid}td,th{border-bottom:1px solid #ddd;padding:4px 6px;text-align:left;vertical-align:top}
th{border-bottom:1.5px solid #999}img{max-width:100%}img,.mermaid,pre{break-inside:avoid}.mermaid{text-align:center;margin:12px 0}.mermaid svg{max-width:100%;max-height:680px}.katex-display{font-size:.86em}code{font-size:.9em;background:#f4f4f4;padding:1px 3px}pre code{display:block;padding:8px}blockquote{border-left:3px solid #999;margin-left:0;padding-left:12px;color:#444}a{color:#1b64be;text-decoration:none}`;
fs.writeFileSync(page, `<!doctype html><meta charset=utf8><link rel=stylesheet href="${f('katex/dist/katex.min.css')}"><style>${css}</style><script src="${f('katex/dist/katex.min.js')}"></script><script src="${f('mermaid/dist/mermaid.min.js')}"></script>${body}
<script>document.querySelectorAll('.math').forEach(e=>katex.render(e.textContent,e,{displayMode:e.classList.contains('display'),throwOnError:true}));
document.querySelectorAll('pre.mermaid').forEach(e=>{const d=document.createElement('div');d.className='mermaid';d.textContent=e.textContent;e.replaceWith(d)});
mermaid.initialize({startOnLoad:false,theme:'neutral'});mermaid.run().then(()=>document.title='ready').catch(e=>document.title='failed '+e.message)</script>`);
(async () => {
  const b = await require('playwright').chromium.launch(), p = await b.newPage();
  p.on('pageerror', e => { console.error(e.message); process.exitCode = 1; });
  await p.goto(url.pathToFileURL(page).href);
  await p.waitForFunction(() => document.title === 'ready' || document.title.startsWith('failed'), null, {timeout: 60000});
  if ((await p.title()) !== 'ready') throw new Error(await p.title());
  await p.evaluate(() => { document.title = 'RogueTrace V1.2: Final Technical Report'; });
  await p.pdf({path: out, format: 'A4', margin: {top: '18mm', bottom: '18mm', left: '17mm', right: '17mm'}, displayHeaderFooter: true, headerTemplate: '<span></span>',
    footerTemplate: '<div style="font-size:8px;width:100%;text-align:center;color:#666">RogueTrace technical report, simulated results only. Page <span class="pageNumber"></span> of <span class="totalPages"></span></div>'});
  await b.close(); fs.unlinkSync(page);
})();
