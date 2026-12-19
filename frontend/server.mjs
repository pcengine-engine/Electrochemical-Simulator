import { createServer } from 'node:http';
import { Readable } from 'node:stream';
import { pipeline } from 'node:stream/promises';
import { createReadStream, statSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join, extname, resolve, sep } from 'node:path';

const job = '[a-zA-Z0-9_-]{1,128}';
const role = '(?:baseline|optimized)';
const routes = {
  GET: new RegExp('^(?:/openapi\\.json|/v1/(?:storage(?:/archive/'+job+')?|status|history|reference|beta/contract|integration/(?:formulation/examples|heldout/example)|generalized/(?:policy|jobs/'+job+'(?:/(?:result|evidence|report/(?:json|pdf)))?)|jobs/'+job+'(?:/(?:comparison|result|diagnostics/'+role+'|export/'+role+'/csv|report/'+role+'/(?:json|pdf)))?|uncertainty/(?:execution-policy|jobs/'+job+'(?:/(?:result|evidence))?)))$'),
  POST: new RegExp('^/v1/(?:storage/(?:purge-failed|archive/'+job+')|integration/(?:formulation/(?:recognize|properties|review|freeze|replay)|heldout/validate)|jobs|generalized/(?:authorize|property-screening|jobs|jobs/'+job+'/(?:cancel|report/(?:json|pdf)))|jobs/'+job+'/experimental-comparison/'+role+'|uncertainty/jobs(?:/'+job+'/(?:cancel|resume))?)$')
};
const quiet = () => {};
const json = (res, status, detail) => {
  res.writeHead(status, {'Content-Type':'application/json', 'Cache-Control':'no-store'});
  res.end(JSON.stringify({detail}));
};

export function gateway(env = process.env) {
  const token = env.PHYSIMESH_API_TOKEN;
  const port = Number(env.PHYSIMESH_API_PORT || '8710');
  return async (req, res, next) => {
    if (!req.url?.startsWith('/api/')) return next();
    if (!/^127\.0\.0\.1(?::\d+)?$/.test(req.headers.host ?? '') ||
        (req.headers.origin && req.headers.origin !== 'http://' + req.headers.host) ||
        ['cross-site','same-site'].includes(req.headers['sec-fetch-site'])) {
      return json(res, 403, 'Local same-origin access required');
    }
    if (req.headers['x-physimesh-client'] !== 'workbench') return json(res,403,'Workbench request header required');
    const target = new URL('http://127.0.0.1:' + (Number.isInteger(port) && port > 0 && port <= 65535 ? port : 8710));
    const path = req.url.slice(4).split('?')[0];
    if (!routes[req.method]?.test(path)) return json(res, 404, 'API route unavailable in workbench');
    const url = new URL(target.origin + req.url.slice(4));
    if (!token || !/^[!-~]{32,}$/.test(token)) return json(res, 503, 'Configure PHYSIMESH_API_TOKEN on the workbench server');
    const controller = new AbortController();
    res.on('close', () => controller.abort());
    try {
      const headers = {Authorization:'Bearer '+token};
      const options = {method:req.method, headers, signal:controller.signal, redirect:'manual'};
      if (req.method === 'POST') {
        headers['Content-Type'] = req.headers['content-type'] ?? 'application/json';
        options.body = Readable.toWeb(req);
        options.duplex = 'half';
      }
      const response = await fetch(url, options);
      const output = {'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'};
      for (const key of ['content-type','content-disposition','x-result-sha256','x-report-sha256','x-evidence-sha256','retry-after']) {
        const value = response.headers.get(key);
        if (value) output[key] = value;
      }
      res.writeHead(response.status, output);
      if (response.body) await pipeline(Readable.fromWeb(response.body), res);
      else res.end();
    } catch {
      if (!res.headersSent && !res.destroyed) json(res, 502, 'Unable to reach the local Beta API');
      else if (!res.destroyed) res.destroy();
    }
  };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const root = fileURLToPath(new URL('./dist', import.meta.url));
  const types = {'.html':'text/html','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml','.woff2':'font/woff2'};
  const proxy = gateway();
  const port = Number(process.env.PHYSIMESH_WEB_PORT || 5173);
  createServer((req,res) => proxy(req,res,() => {
    if (!/^127\.0\.0\.1(?::\d+)?$/.test(req.headers.host ?? '')) return json(res,403,'Local host required');
    try {
      const pathname = decodeURIComponent(new URL(req.url,'http://127.0.0.1').pathname);
      let path = resolve(root,'.'+pathname);
      if (path !== root && !path.startsWith(root + sep)) return json(res,404,'File unavailable');
      if (!extname(path)) path = join(root,'index.html');
      if (!statSync(path).isFile()) return json(res,404,'File unavailable');
      res.writeHead(200, {'Content-Type':types[extname(path)] ?? 'application/octet-stream','X-Content-Type-Options':'nosniff'});
      createReadStream(path).on('error', quiet).pipe(res);
    } catch {
      json(res,404,'File unavailable. Run npm run build first.');
    }
  })).listen(port,'127.0.0.1', () => console.log('PHYSIMESH at http://127.0.0.1:'+port));
}


