// Generates the web→miniapp entry assets (URL Link + mini program code).
// Usage: WX_APPSECRET=... node tools/miniapp-link.mjs
// Output: ../miniapp-entry.json (read by build_app.py) and ../assets/miniapp-code.png
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const APPID = process.env.WX_APPID || 'wxa807094f903040fc';
const SECRET = process.env.WX_APPSECRET;
const PAGE = 'pages/implant-quiz/implant-quiz';

if (!SECRET) {
  console.error('缺少 WX_APPSECRET。示例：WX_APPSECRET=xxxx node tools/miniapp-link.mjs');
  process.exit(1);
}

async function callJson(url, body) {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  let data;
  try {
    data = await res.json();
  } catch {
    throw new Error(`接口返回非 JSON（HTTP ${res.status}）`);
  }
  if (data.errcode) throw new Error(`errcode ${data.errcode}: ${data.errmsg}`);
  return data;
}

const token = (
  await callJson('https://api.weixin.qq.com/cgi-bin/stable_token', {
    grant_type: 'client_credential',
    appid: APPID,
    secret: SECRET,
    force_refresh: false,
  })
).access_token;

const cfgPath = path.join(ROOT, 'miniapp-entry.json');
const entry = { name: 'P英语', path: PAGE };
if (fs.existsSync(cfgPath)) {
  try {
    const prev = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
    if (prev.name) entry.name = prev.name;
    if (prev.token) entry.token = prev.token;
  } catch {}
}
entry.generatedAt = new Date().toISOString();

try {
  const link = await callJson(
    `https://api.weixin.qq.com/wxa/generate_urllink?access_token=${token}`,
    { path: PAGE, expire_type: 1, expire_interval: 30, env_version: 'release' },
  );
  entry.url = link.url_link;
  console.log('URL Link:', entry.url);
  console.log('注意：URL Link 30 天后失效，且被访问一次后仅首个用户可再次打开。');
} catch (err) {
  console.warn('URL Link 生成失败：', err.message);
  if (String(err.message).includes('85407')) {
    console.warn('85407 = 该小程序没有 URL Link 权限（个人主体不支持），请使用小程序码。');
  }
}

const qrRes = await fetch(`https://api.weixin.qq.com/wxa/getwxacodeunlimit?access_token=${token}`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    scene: 'src=web',
    page: PAGE,
    check_path: false,
    env_version: 'release',
    width: 430,
    auto_color: false,
    line_color: { r: 46, g: 75, b: 65 },
  }),
});
const buf = Buffer.from(await qrRes.arrayBuffer());
if ((qrRes.headers.get('content-type') || '').includes('json')) {
  console.warn('小程序码生成失败：', JSON.parse(buf.toString('utf8')).errmsg || buf.toString('utf8'));
} else {
  const png = path.join(ROOT, 'assets', 'miniapp-code.png');
  fs.mkdirSync(path.dirname(png), { recursive: true });
  fs.writeFileSync(png, buf);
  entry.qr = 'data:image/png;base64,' + buf.toString('base64');
  console.log('小程序码:', png, `(${Math.round(buf.length / 1024)} KB)`);
}

if (!entry.url && !entry.qr) {
  console.error('没有生成任何入口素材，未写入配置。');
  process.exit(2);
}

fs.writeFileSync(cfgPath, JSON.stringify(entry, null, 2) + '\n');
console.log('已写入 miniapp-entry.json，重新构建即可生效：python build_app.py');
