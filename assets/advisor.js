/* advisor.js ― HPチャット「不動産アドバイザー」
外部サービス・APIキーは使わず、/faq/ と /columns/ の公開データだけで回答する静的な仕組み。
データはこのファイルに直書きせず、開いたときに取得して自動で反映する。 */
(function () {
'use strict';
if (window.__spAdvisorLoaded) return;
window.__spAdvisorLoaded = true;

var LINE_URL = 'https://line.me/R/ti/p/%40xef5208i';
var FORM_URL = '/#contact';
var TEL_URL = 'tel:05071093701';
var TEL_TEXT = '050-7109-3701';
var NOTIFY_URL = 'https://formsubmit.co/ajax/info@speard.jp';
var AUTORESPONSE = 'お問い合わせいただき、ありがとうございます。株式会社スピアードです。\n\nお問い合わせを受け付けました。内容を確認のうえ、原則24時間以内に担当者よりご連絡いたします。\nお急ぎの場合は、お電話または公式LINEからご連絡ください。外出していることが多いため、お電話に出られない場合は折り返しご連絡いたします。\n\n株式会社スピアード\n〒107-0062 東京都港区南青山2-2-8 DFビル10F\nTEL 050-7109-3701（受付 9:30〜18:00／定休日 火曜・水曜）\n公式LINE https://line.me/R/ti/p/%40xef5208i\nhttps://speard.jp\n宅地建物取引業 東京都知事（1）第112752号\n\nこのメールは送信専用です。お心当たりのない場合は、お手数ですが破棄してください。';
var STORE_KEY = 'sp_advisor_chat_v1';
var MAX_NOTIFY = 5;

/* ---------- GA4（window.gtag があるときだけ。質問文そのものは送らない） ---------- */
function ga(name, params) {
try { if (typeof window.gtag === 'function') window.gtag('event', name, params || {});} catch (e) {}
}

/* ---------- 質問ログとメール通知 ---------- */
function isOptout() {
try { return localStorage.getItem('speard_optout') === '1' || /^(localhost|127\.)/.test(location.hostname);} catch (e) { return false;}
}
var log = []; // {time, type, question, outcome}
var unmatched = []; // 回答できなかった質問
var notifySent = 0;
var notifyTimer = null;
var flushing = false;

function nowText() { return new Date().toLocaleString('ja-JP');}
function deviceText() {
try { return window.matchMedia && matchMedia('(max-width: 640px)').matches? 'スマホ': 'PC';} catch (e) { return '';}
}
function record(type, question, outcome, isUnmatched) {
log.push({ time: nowText(), type: type, question: String(question || ''), outcome: String(outcome || '')});
if (isUnmatched) unmatched.push(String(question || ''));
scheduleNotify();
}
function scheduleNotify() {
if (isOptout()) return;
clearTimeout(notifyTimer);
notifyTimer = setTimeout(function () { flushNotify(false);}, 60000);
}
function buildNotifyPayload() {
var first = log.length? log[0].question: '質問';
var subject = '質問：' + first + (log.length > 1? 'ほか' + (log.length - 1) + '件': '');
var lines = log.map(function (e, i) {
return (i + 1) + '. 時刻：' + e.time + ' ／ 種別：' + e.type + ' ／ 質問：' + e.question + ' ／ どう答えたか：' + e.outcome;
});
var p = { _captcha: 'false', _template: 'table', _subject: subject};
p['質問一覧'] = lines.join('\n');
p['回答できなかった質問'] = unmatched.length? unmatched.join('\n'): 'なし';
p['閲覧ページ'] = location.pathname + location.search;
p['端末'] = deviceText();
p['流入経路'] = (typeof window.spFirstTouch === 'function')? window.spFirstTouch(): '';
p['日時'] = nowText();
return p;
}
function flushNotify(leaving) {
clearTimeout(notifyTimer);
if (!log.length || notifySent >= MAX_NOTIFY || isOptout() || flushing) return;
var p = buildNotifyPayload();
// 送信した分は二重に送らないよう先に消す
log = []; unmatched = [];
notifySent++;
try {
if (leaving && navigator.sendBeacon) {
navigator.sendBeacon(NOTIFY_URL, new Blob([new URLSearchParams(p).toString()], { type: 'application/x-www-form-urlencoded'}));
} else {
flushing = true;
fetch(NOTIFY_URL, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json'}, body: JSON.stringify(p), keepalive: true})
.catch(function () {})
.then(function () { flushing = false;});
}
} catch (e) { flushing = false;}
}
window.addEventListener('pagehide', function () { flushNotify(true);});
document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'hidden') flushNotify(true);});

/* ---------- データ取得（/faq/ の JSON-LD と /columns/ のカード） ---------- */
var faqs = []; // {q, a}
var columns = []; // {href, title, tag}
var dataReady = false;
var loadPromise = null;

function loadData() {
if (loadPromise) return loadPromise;
faqs = [];
columns = [];
loadPromise = loadDataInner();
return loadPromise;
}
function loadDataInner() {
var p1 = fetch('/faq/', { credentials: 'same-origin'}).then(function (r) { return r.text();}).then(function (html) {
var doc = new DOMParser().parseFromString(html, 'text/html');
var scripts = doc.querySelectorAll('script[type="application/ld+json"]');
scripts.forEach(function (s) {
try {
var j = JSON.parse(s.textContent);
var items = Array.isArray(j)? j: [j];
items.forEach(function (it) {
if (it && it['@type'] === 'FAQPage' && Array.isArray(it.mainEntity)) {
it.mainEntity.forEach(function (q) {
if (q && q.name && q.acceptedAnswer && q.acceptedAnswer.text && !faqs.some(function (x) { return x.q === String(q.name);})) faqs.push({ q: String(q.name), a: String(q.acceptedAnswer.text)});
});
}
});
} catch (e) {}
});
}).catch(function () {});
var p2 = fetch('/columns/', { credentials: 'same-origin'}).then(function (r) { return r.text();}).then(function (html) {
var doc = new DOMParser().parseFromString(html, 'text/html');
doc.querySelectorAll('a.col-card').forEach(function (a) {
var t = a.querySelector('.col-card-title');
var g = a.querySelector('.col-card-tag');
if (a.getAttribute('href') && t && !columns.some(function (x) { return x.href === a.getAttribute('href');})) columns.push({ href: a.getAttribute('href'), title: t.textContent.trim(), tag: g? g.textContent.trim(): ''});
});
}).catch(function () {});
return Promise.all([p1, p2]).then(function () { dataReady = true;});
}

/* ---------- テーマ分類 ---------- */
var TOPICS = [
{ key: 'buy', label: '購入について', words: ['購入', '買', '物件', '内見', '未公開', '契約から']},
{ key: 'sell', label: '売却について', words: ['売却', '売', '査定', '媒介', '囲い込み', '相続', '住みながら', '知られず']},
{ key: 'loan', label: '住宅ローン', words: ['ローン', '借入', '金利', '銀行', '審査']},
{ key: 'fee', label: '費用・手数料', words: ['手数料', '費用', 'お金', '相談料', '無料', 'いくら', '価格以外']},
{ key: 'rent', label: '賃貸', words: ['賃貸', '家賃', '借家', '貸し']},
{ key: 'tax', label: '税金', words: ['税金', '譲渡所得', '控除', '確定申告', '取得税', '固定資産税', '登録免許税', '贈与税']},
{ key: 'inherit', label: '相続', words: ['相続', '遺産', '贈与']},
{ key: 'invest', label: '投資物件', words: ['投資', '利回り', '収益', '賃貸経営']}
];
function topicOfFaq(f) {
if (/相続/.test(f.q)) return 'inherit';
if (/賃貸/.test(f.q)) return 'rent';
if (/税/.test(f.q)) return 'tax';
var text = f.q + ' ' + f.a;
var best = '', score = 0;
TOPICS.forEach(function (t) {
var s = 0;
t.words.forEach(function (w) { if (text.indexOf(w) > -1) s++;});
// 質問文に含まれる語は重みを上げる
t.words.forEach(function (w) { if (f.q.indexOf(w) > -1) s += 2;});
if (s > score) { score = s; best = t.key;}
});
return score > 0 ? best : '';
}
function faqsForTopic(key) {
var list = faqs.filter(function (f) { return topicOfFaq(f) === key;});
return list.length? list: faqs.slice(0, 5);
}
function columnsFor(text, tagKey) {
var scored = columns.map(function (c) {
var s = 0;
if (tagKey === 'buy' && c.tag.indexOf('購入') > -1) s += 3;
if (tagKey === 'sell' && c.tag.indexOf('売却') > -1) s += 3;
var grams = bigrams(normalize(text));
grams.forEach(function (g) { if (c.title.indexOf(g) > -1) s += 1;});
return { c: c, s: s};
}).filter(function (x) { return x.s > 0;});
scored.sort(function (a, b) { return b.s - a.s;});
return scored.slice(0, 3).map(function (x) { return x.c;});
}

/* ---------- 自由入力の照合（日本語2文字単位の一致率＋同義語） ---------- */
var SYNONYMS = [
[/買い替え/g, '買換え'], [/買い換え/g, '買換え'],
[/手数料/g, '仲介手数料'],
[/残債/g, 'ローンが残って'], [/ローン残高/g, 'ローンが残って'], [/借金が残/g, 'ローンが残って'],
[/売りたい/g, '売却'], [/買いたい/g, '購入'],
[/値段/g, '価格'], [/料金/g, '費用'], [/コスト/g, '費用'],
[/ローンを組/g, '住宅ローン'], [/住宅ローン以外/g, '住宅ローン'],
[/査定額/g, '売却価格'], [/いくらで売/g, '売却価格'],
[/仲介/g, '仲介手数料'],
[/相続税/g, '相続 税金'], [/贈与税/g, '贈与 税金'],
[/家賃収入/g, '賃貸 投資'], [/インカム/g, '利回り']
];
function normalize(s) {
var t = String(s || '');
SYNONYMS.forEach(function (pair) { t = t.replace(pair[0], pair[1]);});
return t.replace(/[\s　、。・「」『』（）()？?！!：:；;／\/.,，]/g, '');
}
function bigrams(s) {
var out = [];
for (var i = 0; i < s.length - 1; i++) out.push(s.substr(i, 2));
return out;
}
function dice(a, b) {
var ga = bigrams(a), gb = bigrams(b);
if (!ga.length ||!gb.length) return 0;
var rest = gb.slice(), hit = 0;
ga.forEach(function (g) {
var idx = rest.indexOf(g);
if (idx > -1) { hit++; rest.splice(idx, 1);}
});
return (2 * hit) / (ga.length + gb.length);
}
function matchFaq(input) {
var n = normalize(input);
var best = null, bestScore = 0;
faqs.forEach(function (f) {
var s = Math.max(dice(n, normalize(f.q)), dice(n, normalize(f.q + f.a)) * 0.9);
if (s > bestScore) { bestScore = s; best = f;}
});
return bestScore >= 0.22? { faq: best, score: bestScore}: null;
}
function matchColumns(input) {
var n = normalize(input);
var scored = columns.map(function (c) { return { c: c, s: dice(n, normalize(c.title))};})
.filter(function (x) { return x.s >= 0.12;});
scored.sort(function (a, b) { return b.s - a.s;});
return scored.slice(0, 3).map(function (x) { return x.c;});
}

/* ---------- 計算 ---------- */
function yen(n) { return Math.round(n).toLocaleString('ja-JP') + '円';}
function brokerage(priceYen) {
var base;
if (priceYen <= 2000000) base = priceYen * 0.05;
else if (priceYen <= 4000000) base = priceYen * 0.04 + 20000;
else base = priceYen * 0.03 + 60000;
return Math.floor(base * 1.1);
}
function monthlyPayment(principalYen, years, ratePct) {
var n = years * 12, r = ratePct / 100 / 12;
if (r <= 0) return principalYen / n;
var f = Math.pow(1 + r, n);
return principalYen * r * f / (f - 1);
}

/* ---------- 見た目 ---------- */
var CSS = [
'#sp-advisor-btn{position:fixed;right:24px;bottom:24px;z-index:200;width:auto;height:72px;border-radius:999px;border:0;background:#1B3A5C;color:#fff;cursor:pointer;box-shadow:0 8px 24px rgba(27,58,92,.4);display:flex;flex-direction:row;align-items:center;justify-content:center;gap:10px;font-family:"Noto Sans JP",sans-serif;padding:0 28px;margin:0}',
'#sp-advisor-btn svg{width:30px;height:30px;flex:none}',
'#sp-advisor-btn span{font-size:17px;font-weight:700;letter-spacing:.04em;line-height:1.1;white-space:nowrap}',
'#sp-advisor-btn:hover{background:#24486e}',
'#sp-advisor-panel{position:fixed;right:24px;bottom:108px;z-index:201;width:400px;max-width:calc(100vw - 24px);height:620px;max-height:calc(100vh - 120px);background:#fff;border-radius:16px;box-shadow:0 12px 40px rgba(27,58,92,.3);display:none;flex-direction:column;overflow:hidden;font-family:"Noto Sans JP",sans-serif;padding:0;margin:0;border:1px solid #d9dee6;color:#1f2633;text-align:left}',
'#sp-advisor-panel.open{display:flex}',
'#sp-advisor-panel *{box-sizing:border-box}',
'.spa-head{background:#1B3A5C;color:#fff;padding:14px 16px 12px;margin:0;flex:none}',
'.spa-head-row{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin:0;padding:0}',
'.spa-title{font-size:18px;font-weight:700;line-height:1.4;margin:0;padding:0;color:#fff}',
'.spa-sub{font-size:13px;line-height:1.6;opacity:.88;margin:3px 0 0;padding:0;color:#fff}',
'.spa-close{background:transparent;border:0;color:#fff;font-size:24px;line-height:1;cursor:pointer;padding:0;margin:0;flex:none;width:40px;height:40px}',
'.spa-body{flex:1;overflow-y:auto;padding:14px 12px;background:#f4f6f9;margin:0}',
'.spa-msg{max-width:90%;padding:11px 13px;border-radius:12px;font-size:15px;line-height:1.8;margin:0 0 10px;white-space:pre-wrap;word-break:break-word}',
'.spa-msg.bot{background:#fff;border:1px solid #e1e6ee;border-bottom-left-radius:4px}',
'.spa-msg.user{background:#1B3A5C;color:#fff;margin-left:auto;border-bottom-right-radius:4px}',
'.spa-msg a{color:#1B3A5C;font-weight:700}',
'.spa-msg.user a{color:#fff}',
'.spa-choices{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px;padding:0}',
'.spa-chip{border:1.5px solid #1B3A5C;background:#fff;color:#1B3A5C;border-radius:999px;padding:9px 14px;font-size:14.5px;font-weight:700;cursor:pointer;font-family:inherit;line-height:1.4;margin:0;min-height:44px}',
'.spa-chip:hover{background:#1B3A5C;color:#fff}',
'.spa-chip.gold{border-color:#C49A30;color:#8a6d1d}',
'.spa-chip.gold:hover{background:#C49A30;color:#fff}',
'.spa-cols{margin:0 0 12px;padding:0}',
'.spa-cols p{font-size:11px;font-weight:700;color:#8a94a3;margin:0 0 4px;padding:0}',
'.spa-col{display:block;background:#fbfcfe;border:1px solid #e7ebf1;border-radius:8px;padding:6px 9px;margin:0 0 4px;text-decoration:none}',
'.spa-col .t{font-size:12px;font-weight:400;color:#42506a;line-height:1.5;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}',
'.spa-col .g{font-size:10px;color:#C49A30;font-weight:700;display:block;margin:0 0 1px}',
'.spa-ctas{display:flex;gap:6px;margin:0 0 12px;padding:0}',
'.spa-ctas a{flex:1;display:flex;align-items:center;justify-content:center;text-align:center;text-decoration:none;font-size:13.5px;font-weight:700;border-radius:9px;padding:9px 4px;line-height:1.4;min-height:44px}',
'.spa-cta-line{background:#06C755;color:#fff}',
'.spa-cta-form{background:#C49A30;color:#fff}',
'.spa-cta-tel{background:#1B3A5C;color:#fff}',
'.spa-form{background:#fff;border:1px solid #e1e6ee;border-radius:12px;padding:12px;margin:0 0 12px}',
'.spa-form label{display:block;font-size:13.5px;font-weight:700;color:#1B3A5C;margin:0 0 4px;padding:0}',
'.spa-form input,.spa-form textarea{width:100%;border:1px solid #c9d1dd;border-radius:8px;padding:10px 11px;font-size:15px;font-family:inherit;margin:0 0 10px;background:#fff;color:#1f2633}',
'.spa-form .spa-send{width:100%;background:#1B3A5C;color:#fff;border:0;border-radius:9px;padding:12px;font-size:15px;font-weight:700;cursor:pointer;font-family:inherit;margin:0}',
'.spa-form .spa-send:disabled{opacity:.55;cursor:default}',
'.spa-note{font-size:12px;color:#6b7484;line-height:1.7;margin:8px 0 0;padding:0}',
'.spa-err{font-size:13px;color:#b3261e;line-height:1.6;margin:0 0 8px;padding:0;display:none}',
'.spa-input-row{flex:none;display:flex;gap:6px;padding:10px 12px;background:#fff;border-top:1px solid #e1e6ee;margin:0}',
'.spa-input-row input{flex:1;border:1px solid #c9d1dd;border-radius:999px;padding:11px 15px;font-size:15px;font-family:inherit;margin:0;min-width:0}',
'.spa-input-row button{flex:none;background:#C49A30;color:#fff;border:0;border-radius:999px;padding:11px 18px;font-size:15px;font-weight:700;cursor:pointer;font-family:inherit;margin:0;min-height:44px}',
'.spa-disclaimer{flex:none;font-size:12px;color:#6b7484;line-height:1.6;padding:7px 12px 10px;background:#fff;margin:0;border-top:1px solid #eef1f5}',
'@media(min-width:641px) and (max-width:1024px){',
' #sp-advisor-panel{width:440px;height:min(680px,calc(100vh - 130px));max-height:calc(100vh - 130px)}',
'}',
'@media(max-width:640px){',
' #sp-advisor-btn{right:12px;bottom:calc(var(--sp-cta-h,64px) + env(safe-area-inset-bottom,0px) + 12px);width:62px;height:62px;border-radius:50%;flex-direction:column;gap:2px;padding:0}',
' #sp-advisor-btn svg{width:24px;height:24px}',
' #sp-advisor-btn span{font-size:9px;letter-spacing:.02em}',
' #sp-advisor-panel{right:0;left:0;bottom:0;width:auto;max-width:none;height:88vh;height:88dvh;max-height:88vh;max-height:88dvh;border-radius:16px 16px 0 0}',
' .spa-chip{font-size:14px}',
' .spa-msg{font-size:14.5px}',
'}'
].join('\n');

var btn, panel, bodyEl, inputEl;
var started = false;

function esc(s) {
return String(s == null? '': s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];});
}
function scrollBottom() { try { bodyEl.scrollTop = bodyEl.scrollHeight;} catch (e) {}}
function saveChat() {
try { sessionStorage.setItem(STORE_KEY, JSON.stringify({ html: bodyEl.innerHTML, started: started}));} catch (e) {}
}
function restoreChat() {
try {
var d = JSON.parse(sessionStorage.getItem(STORE_KEY) || 'null');
if (d && d.html) { bodyEl.innerHTML = d.html; started =!!d.started; rebind(); return true;}
} catch (e) {}
return false;
}

function addBot(html) {
var d = document.createElement('div');
d.className = 'spa-msg bot'; d.innerHTML = html;
bodyEl.appendChild(d); scrollBottom(); saveChat();
return d;
}
function addUser(text) {
var d = document.createElement('div');
d.className = 'spa-msg user'; d.textContent = text;
bodyEl.appendChild(d); scrollBottom(); saveChat();
}
function addChoices(items) {
// items: {label, act, arg, gold}
var wrap = document.createElement('div');
wrap.className = 'spa-choices';
items.forEach(function (it) {
var b = document.createElement('button');
b.type = 'button'; b.className = 'spa-chip' + (it.gold? ' gold': '');
b.textContent = it.label;
b.setAttribute('data-act', it.act);
if (it.arg!= null) b.setAttribute('data-arg', it.arg);
wrap.appendChild(b);
});
bodyEl.appendChild(wrap); scrollBottom(); saveChat();
return wrap;
}
function addColumns(cols, heading) {
if (!cols.length) return;
var wrap = document.createElement('div');
wrap.className = 'spa-cols';
var h = '';
if (heading) h += '<p>' + esc(heading) + '</p>';
cols.forEach(function (c) {
h += '<a class="spa-col" href="' + esc(c.href) + '"><span class="g">' + esc(c.tag) + '</span><span class="t">' + esc(c.title) + '</span></a>';
});
wrap.innerHTML = h;
bodyEl.appendChild(wrap); scrollBottom(); saveChat();
}
function addCtas() {
var wrap = document.createElement('div');
wrap.className = 'spa-ctas';
wrap.innerHTML =
'<a class="spa-cta-line" href="' + LINE_URL + '" target="_blank" rel="noopener">LINEで相談</a>' +
'<a class="spa-cta-form" href="' + FORM_URL + '">フォームで相談</a>' +
'<a class="spa-cta-tel" href="' + TEL_URL + '">電話 ' + TEL_TEXT + '</a>';
bodyEl.appendChild(wrap); scrollBottom(); saveChat();
}
function addAfterAnswer() {
addChoices([
{ label: '解決した', act: 'solved'},
{ label: 'スタッフに詳しく聞く', act: 'staff', gold: true},
{ label: 'メニューに戻る', act: 'menu'}
]);
}

function showMenu(withHello) {
if (withHello) addBot('こんにちは。不動産アドバイザーです。購入・売却・住宅ローン・費用・賃貸・税金・相続・投資物件について、よくあるご質問にお答えします。気になる項目を選ぶか、下の欄にご質問を入力してください。');
addChoices([
{ label: '購入について', act: 'topic', arg: 'buy'},
{ label: '売却について', act: 'topic', arg: 'sell'},
{ label: '住宅ローン', act: 'topic', arg: 'loan'},
{ label: '費用・手数料', act: 'topic', arg: 'fee'},
{ label: '賃貸', act: 'topic', arg: 'rent'},
{ label: '税金', act: 'topic', arg: 'tax'},
{ label: '相続', act: 'topic', arg: 'inherit'},
{ label: '投資物件', act: 'topic', arg: 'invest'},
{ label: '計算する', act: 'calcmenu'},
{ label: 'スタッフに質問', act: 'staff', gold: true}
]);
}
var TAX_NOTE = '税金については一般的な情報です。実際の税額や特例が使えるかどうかは個別の事情で変わりますので、最後は必ず税理士にご確認ください。';

function showTopic(key) {
var topic = null;
TOPICS.forEach(function (t) { if (t.key === key) topic = t;});
if (!topic) return;
ga('advisor_topic', { topic: key});
record('テーマ選択', topic.label, 'テーマ「' + topic.label + '」の質問一覧を表示');
var list = faqs.filter(function (f) { return topicOfFaq(f) === key;});
if (!dataReady) {
addBot('データを読み込んでいます。少し待ってからもう一度お試しください。');
return;
}
if (list.length) {
addBot('「' + esc(topic.label) + '」でよくあるご質問です。知りたいものを選んでください。');
addChoices(list.map(function (f, i) { return { label: f.q, act: 'faq', arg: key + ':' + faqs.indexOf(f)};}));
} else {
addBot('「' + esc(topic.label) + '」については、関連コラムで解説しています。個別のご相談はスタッフがお答えします。');
}
addColumns(columnsFor(topic.label, key), '関連コラム');
if (key === 'tax') addBot(TAX_NOTE);
addChoices([{ label: 'メニューに戻る', act: 'menu'}, { label: 'スタッフに質問', act: 'staff', gold: true}]);
}

function showFaqAnswer(f, sourceLabel) {
addBot(esc(f.a).replace(/\n/g, '<br>'));
if (topicOfFaq(f) === 'tax' || /税金|税額|控除|確定申告/.test(f.q + f.a)) addBot(TAX_NOTE);
ga('advisor_question', { question: f.q});
ga('advisor_answer', { question: f.q});
record(sourceLabel || '選択した質問', f.q, 'よくある質問「' + f.q + '」で回答');
addAfterAnswer();
}

function handleFreeInput(text) {
var m = dataReady? matchFaq(text): null;
if (m) { showFaqAnswer(m.faq, '自由入力'); return;}
ga('advisor_question', { question: 'no_match'});
var cols = dataReady? matchColumns(text): [];
if (cols.length) {
addBot('近いご質問は見つかりませんでしたが、参考になりそうなコラムがあります。');
if (/税/.test(text)) addBot(TAX_NOTE);
record('自由入力', text, 'コラムを案内', true);
ga('advisor_answer', { question: 'column'});
addColumns(cols, '関連コラム');
addAfterAnswer();
return;
}
addBot('申し訳ありません。そのご質問にはここではお答えできませんでした。スタッフが直接お答えしますので、「スタッフに質問を送る」からお送りください。LINEやお電話でもご相談いただけます。');
if (/税/.test(text)) addBot(TAX_NOTE);
record('自由入力', text, '回答できず', true);
addChoices([{ label: 'スタッフに質問を送る', act: 'staff', gold: true}, { label: 'メニューに戻る', act: 'menu'}]);
addCtas();
}

function showCalcMenu() {
addBot('計算したいものを選んでください。購入の諸費用と売却の手取りは、資金計画シミュレーターで詳しく計算できます。');
addChoices([
{ label: '仲介手数料の上限額', act: 'calc-fee'},
{ label: '住宅ローンの月々返済', act: 'calc-loan'},
{ label: '購入の諸費用・売却の手取り', act: 'calc-sim'},
{ label: 'メニューに戻る', act: 'menu'}
]);
}

function addCalcFeeForm() {
var wrap = document.createElement('div');
wrap.className = 'spa-form';
wrap.innerHTML =
'<label for="spa-fee-price">売買価格（万円）</label>' +
'<input id="spa-fee-price" type="number" inputmode="numeric" min="1" placeholder="例：6000">' +
'<button type="button" class="spa-send" data-act="do-fee">計算する</button>';
bodyEl.appendChild(wrap); scrollBottom(); saveChat();
var inp = wrap.querySelector('#spa-fee-price'); if (inp) inp.focus();
}
function doCalcFee(formEl) {
var v = parseFloat(formEl.querySelector('#spa-fee-price').value);
if (!v || v <= 0) { addBot('売買価格を万円で入力してください。'); return;}
var price = v * 10000;
var fee = brokerage(price);
var formula = price <= 2000000? '価格×5％': (price <= 4000000? '価格×4％＋2万円': '価格×3％＋6万円');
addBot('売買価格 ' + esc(v.toLocaleString('ja-JP')) + '万円の場合、仲介手数料の上限額は ' + esc(yen(fee)) + '（税込）です。\n計算式：(' + formula + ') に消費税10％を加えた額です。\n当社ではご契約前に金額を書面でご説明します。実際の手数料は媒介契約の内容で決まります。\nなお、800万円以下の空き家等については、特例で上限額が異なる場合があります。詳しくはスタッフにご確認ください。');
ga('advisor_calc', { calc_type: 'brokerage_fee'});
record('計算', '仲介手数料：売買価格' + v + '万円', '仲介手数料の上限額 ' + yen(fee) + ' を回答');
addAfterAnswer();
}
function addCalcLoanForm() {
var wrap = document.createElement('div');
wrap.className = 'spa-form';
wrap.innerHTML =
'<label for="spa-loan-amount">借入額（万円）</label>' +
'<input id="spa-loan-amount" type="number" inputmode="numeric" min="1" placeholder="例：5000">' +
'<label for="spa-loan-years">返済期間（年）</label>' +
'<input id="spa-loan-years" type="number" inputmode="numeric" min="1" max="50" placeholder="例：35">' +
'<label for="spa-loan-rate">金利（％・年）</label>' +
'<input id="spa-loan-rate" type="number" inputmode="decimal" step="0.01" min="0" placeholder="例：0.8">' +
'<button type="button" class="spa-send" data-act="do-loan">計算する</button>';
bodyEl.appendChild(wrap); scrollBottom(); saveChat();
var inp = wrap.querySelector('#spa-loan-amount'); if (inp) inp.focus();
}
function doCalcLoan(formEl) {
var amount = parseFloat(formEl.querySelector('#spa-loan-amount').value);
var years = parseFloat(formEl.querySelector('#spa-loan-years').value);
var rate = parseFloat(formEl.querySelector('#spa-loan-rate').value);
if (!amount || amount <= 0 ||!years || years <= 0 || isNaN(rate) || rate < 0) { addBot('借入額・返済期間・金利をすべて入力してください。'); return;}
var principal = amount * 10000;
var m = monthlyPayment(principal, years, rate);
var total = m * years * 12;
var mUp = monthlyPayment(principal, years, rate + 0.5);
addBot('借入額 ' + esc(amount.toLocaleString('ja-JP')) + '万円・期間 ' + esc(String(years)) + '年・金利 ' + esc(String(rate)) + '％（元利均等返済）の場合、月々の返済額は約 ' + esc(yen(m)) + '、総返済額は約 ' + esc(yen(total)) + ' です。\n金利が0.5％上がると、月々は約 ' + esc(yen(mUp)) + '（約 ' + esc(yen(mUp - m)) + ' 増）になります。\n実際の金利・返済額は金融機関の審査で決まります。ボーナス返済や手数料は含んでいません。');
ga('advisor_calc', { calc_type: 'loan'});
record('計算', '住宅ローン：借入' + amount + '万円・' + years + '年・金利' + rate + '%', '月々約' + yen(m) + '・総返済額約' + yen(total) + ' を回答');
addAfterAnswer();
}

function showStaffForm() {
addBot('スタッフが直接お答えします。ご質問と、返信先のお名前・メールアドレスを入力してください。');
var wrap = document.createElement('div');
wrap.className = 'spa-form';
wrap.innerHTML =
'<p class="spa-err"></p>' +
'<label for="spa-staff-q">ご質問</label>' +
'<textarea id="spa-staff-q" rows="4" placeholder="聞きたいことを入力してください"></textarea>' +
'<label for="spa-staff-name">お名前</label>' +
'<input id="spa-staff-name" type="text" autocomplete="name" placeholder="例：山田 太郎">' +
'<label for="spa-staff-email">メールアドレス</label>' +
'<input id="spa-staff-email" type="email" autocomplete="email" placeholder="例：example@mail.jp">' +
'<button type="button" class="spa-send" data-act="do-staff">スタッフに送信する</button>' +
'<p class="spa-note">ご入力の情報は、ご質問への回答とご連絡の目的にのみ使用します。</p>';
bodyEl.appendChild(wrap); scrollBottom(); saveChat();
var q = wrap.querySelector('#spa-staff-q'); if (q) q.focus();
}
function doStaffSend(formEl, btnEl) {
var q = formEl.querySelector('#spa-staff-q').value.trim();
var name = formEl.querySelector('#spa-staff-name').value.trim();
var email = formEl.querySelector('#spa-staff-email').value.trim();
var err = formEl.querySelector('.spa-err');
function fail(msg) { if (err) { err.textContent = msg; err.style.display = 'block';}}
if (!q ||!name ||!email) { fail('ご質問・お名前・メールアドレスはすべて必須です。'); return;}
if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { fail('メールアドレスの形式が正しくありません。'); return;}
if (err) err.style.display = 'none';
btnEl.disabled = true; btnEl.textContent = '送信中...';
var payload = {
_subject: 'ご質問：' + name + ' 様',
_captcha: 'false',
_template: 'table',
_autoresponse: AUTORESPONSE,
'お名前': name,
'メールアドレス': email,
email: email,
'ご質問': q,
'閲覧ページ': location.pathname,
'流入経路': (typeof window.spFirstTouch === 'function')? window.spFirstTouch(): ''
};
var done = function (ok) {
btnEl.disabled = false; btnEl.textContent = 'スタッフに送信する';
if (ok) {
addBot('送信しました。内容を確認のうえ、原則24時間以内に担当者よりご連絡いたします。お急ぎの場合はお電話または公式LINEからご連絡ください。');
ga('generate_lead', { method: 'advisor'});
record('スタッフへの質問', q, 'スタッフへ送信済み（' + name + ' 様）');
addChoices([{ label: 'メニューに戻る', act: 'menu'}]);
addCtas();
} else {
fail('送信に失敗しました。お手数ですが、LINE・フォーム・お電話のいずれかでご連絡ください。');
addCtas();
}
};
if (typeof window.spSend === 'function') {
window.spSend(payload).then(function (r) { done(!!(r && r.ok));}).catch(function () { done(false);});
} else {
fetch(NOTIFY_URL, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Accept': 'application/json'}, body: JSON.stringify(payload)})
.then(function (r) { done(r.ok);}).catch(function () { done(false);});
}
}

/* ---------- 操作の振り分け（復元した会話にも効くよう委任で受ける） ---------- */
function rebind() { /* クリックは bodyEl への委任で処理するため、個別の付け直しは不要 */}
function onAction(act, arg, el) {
if (act === 'menu') { showMenu(false);}
else if (act === 'topic') { addUser(el.textContent); showTopic(arg);}
else if (act === 'faq') {
addUser(el.textContent);
var idx = parseInt(String(arg).split(':')[1], 10);
if (faqs[idx]) showFaqAnswer(faqs[idx], '選択した質問');
}
else if (act === 'calcmenu') { addUser('計算する'); showCalcMenu();}
else if (act === 'calc-fee') { addUser('仲介手数料の上限額'); addCalcFeeForm();}
else if (act === 'calc-loan') { addUser('住宅ローンの月々返済'); addCalcLoanForm();}
else if (act === 'calc-sim') {
addUser('購入の諸費用・売却の手取り');
addBot('購入の諸費用と売却の手取りは、資金計画シミュレーターで物件価格から詳しく計算できます。');
var wrap = document.createElement('div');
wrap.className = 'spa-cols';
wrap.innerHTML = '<a class="spa-col" href="/simulator/"><span class="g">シミュレーター</span><span class="t">資金計画シミュレーターを開く</span></a>';
bodyEl.appendChild(wrap); scrollBottom(); saveChat();
record('計算', '購入の諸費用・売却の手取り', 'シミュレーターを案内');
addAfterAnswer();
}
else if (act === 'do-fee') { doCalcFee(el.closest('.spa-form'));}
else if (act === 'do-loan') { doCalcLoan(el.closest('.spa-form'));}
else if (act === 'staff') { showStaffForm();}
else if (act === 'do-staff') { doStaffSend(el.closest('.spa-form'), el);}
else if (act === 'solved') {
ga('advisor_solved', {});
addBot('解決してよかったです。ほかに気になることがあれば、いつでもご相談ください。');
addCtas();
addChoices([{ label: 'メニューに戻る', act: 'menu'}]);
}
}

function build() {
var style = document.createElement('style');
style.id = 'sp-advisor-style';
style.textContent = CSS;
document.head.appendChild(style);

btn = document.createElement('button');
btn.type = 'button';
btn.id = 'sp-advisor-btn';
btn.setAttribute('aria-label', 'チャットで相談');
btn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/></svg><span>チャットで相談</span>';
document.body.appendChild(btn);

panel = document.createElement('div');
panel.id = 'sp-advisor-panel';
panel.setAttribute('role', 'dialog');
panel.setAttribute('aria-label', '不動産アドバイザー');
panel.innerHTML =
'<div class="spa-head"><div class="spa-head-row"><div><p class="spa-title">不動産アドバイザー</p><p class="spa-sub">購入・売却・ローン・税金・相続の疑問にお答えします</p></div>' +
'<button type="button" class="spa-close" aria-label="閉じる">×</button></div></div>' +
'<div class="spa-body"></div>' +
'<div class="spa-input-row"><input type="text" placeholder="質問を入力してください" aria-label="質問を入力"><button type="button">送信</button></div>' +
'<p class="spa-disclaimer">回答は一般的な情報です。個別のご判断はスタッフにご相談ください。</p>';
document.body.appendChild(panel);

bodyEl = panel.querySelector('.spa-body');
inputEl = panel.querySelector('.spa-input-row input');
var sendBtn = panel.querySelector('.spa-input-row button');
var closeBtn = panel.querySelector('.spa-close');

function openPanel() {
panel.classList.add('open');
ga('advisor_open', {});
if (!restoreChat() &&!started) {
started = true;
showMenu(true);
}
scrollBottom();
loadData();
}
function closePanel() { panel.classList.remove('open'); flushNotify(false);}
btn.addEventListener('click', function () {
if (panel.classList.contains('open')) closePanel(); else openPanel();
});
closeBtn.addEventListener('click', closePanel);

function submitInput() {
var text = inputEl.value.trim();
if (!text) return;
inputEl.value = '';
if (!panel.classList.contains('open')) openPanel();
if (!started) { started = true;}
addUser(text);
if (!dataReady) {
loadData().then(function () { handleFreeInput(text);});
} else {
handleFreeInput(text);
}
}
sendBtn.addEventListener('click', submitInput);
inputEl.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); submitInput();}});

bodyEl.addEventListener('click', function (e) {
var el = e.target.closest && e.target.closest('[data-act]');
if (!el ||!bodyEl.contains(el)) return;
onAction(el.getAttribute('data-act'), el.getAttribute('data-arg'), el);
});
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build);
else build();
})();
