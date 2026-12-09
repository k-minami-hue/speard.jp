/**
 * おすすめ物件リスト ライブ表示（スタンドアロン Apps Script）
 *
 * スプレッドシートの「PC用」タブを読み、対象ランク（無指定時はA・B）の物件をカード表示します。
 * ページを開くたびにシートを読み直すため、シートを更新すれば次回表示から反映されます。
 *
 * 使い方:
 *   通常:        https://script.google.com/macros/s/…/exec
 *   顧客の切替:  https://script.google.com/macros/s/…/exec?id=<スプレッドシートID>
 *   （?id= が無い場合は下の DEFAULT_SPREADSHEET_ID のシートを表示します）
 *   表示ランク:  ?ranks=ABC のように表示対象ランクを指定できます（無指定時は A・B のみ）
 *   既定エリア名: ?area=<名前> で、エリア見出しが無いシートの先頭エリア名を指定できます
 *   （無指定時は「湾岸」）
 *   収益物件:    ?mode=invest で収益物件モードになります。「PC用（一棟）」と
 *   「PC用（区分）」の2タブを読み、エリア「一棟」「区分」として表示します
 *   戸建混在:    ?mode=house で戸建モードになります。「マンション（PC）」と
 *   「戸建（PC）」の2タブを読み、エリア「マンション」「戸建」として表示します
 */


// デフォルトで表示するシート（山口様リスト）
var DEFAULT_SPREADSHEET_ID = '1xbvaa2omO8R2wJSO1G3b53eSvlIQkUexZqXcsbioxQQ';


// 読み取るタブ名（通常モード）
var TARGET_SHEET_NAME = 'PC用';


// 読み取るタブ名（収益物件モード）
var INVEST_SHEET_BUILDING = 'PC用（一棟）';
var INVEST_SHEET_UNIT = 'PC用（区分）';


// 読み取るタブ名（戸建モード）
var HOUSE_SHEET_MANSION = 'マンション（PC）';
var HOUSE_SHEET_KODATE = '戸建（PC）';


// 「PC用」タブの列構成（0始まり。A列=0）
var COL = {
  NAME: 0,      // A: 物件名（2行目に 地図・SUUMO・アットホーム・図面 のリンク文字）
  RANK: 1,      // B: おすすめランク（A / B / C / －）
  PRICE: 2,     // C: 価格（万円）
  TSUBO: 3,     // D: 坪単価（万円/坪）
  LOAN: 4,      // E: ローン返済（円/月）
  KANRI: 5,     // F: 管理費（円/月）
  SHUZEN: 6,    // G: 修繕積立金（円/月）
  TOTAL: 7,     // H: 月額合計（円/月）
  FLOOR: 8,     // I: 所在階・向き
  STATION: 9,   // J: 最寄駅（路線・徒歩）
  AREA_SQM: 10, // K: 専有面積（㎡）
  LAYOUT: 11,   // L: 間取り
  BUILT: 12,    // M: 築年月
  STRONG: 13,   // N: 強み
  WEAK: 14      // O: 弱み
  // P: レインズ番号、Q: 洋室の使いやすさ（要約）はページでは使わない
};


// 「PC用（一棟）」タブの列構成（0始まり。A列=0）
var COL_INVEST_BUILDING = {
  NAME: 0,        // A: 物件名（2行目に 地図・図面・楽待 のリンク文字）
  RANK: 1,        // B: おすすめランク（A / B / C / －）
  PRICE: 2,       // C: 価格（万円）
  TSUBO: 3,       // D: 土地坪単価（万円/坪）
  STRUCTURE: 4,   // E: 構造
  BUILT: 5,       // F: 築年月
  LAND: 6,        // G: 土地面積
  FLOOR_AREA: 7,  // H: 延床面積
  UNITS: 8,       // I: 総戸数・間取り構成
  RENT_FULL: 9,   // J: 満室想定賃料
  YIELD: 10,      // K: 表面利回り
  LOAN: 11,       // L: ローン返済
  EXPENSE: 12,    // M: 運営経費
  CASHFLOW: 13,   // N: 月々の収支
  OWN_FUNDS: 14,  // O: 必要自己資金
  STATION: 15,    // P: 最寄駅
  RENT_UPSIDE: 16,// Q: 賃料上昇余地
  STRONG: 17,     // R: 強み
  WEAK: 18        // S: 弱み
  // T: レインズ番号はページでは使わない
};


// 「PC用（区分）」タブの列構成（0始まり。A列=0）
var COL_INVEST_UNIT = {
  NAME: 0,         // A: 物件名（2行目に 地図・掲載ページ・図面・楽待・アットホーム のリンク文字）
  RANK: 1,         // B: おすすめランク（A / B / C / －）
  PRICE: 2,        // C: 価格（万円）
  TSUBO: 3,        // D: 坪単価（万円/坪）
  RENT_NOW: 4,     // E: 現行賃料
  RENT_EST: 5,     // F: 想定賃料
  YIELD_NOW: 6,    // G: 現行利回り
  YIELD_EST: 7,    // H: 想定賃料での利回り
  LOAN: 8,         // I: ローン返済
  KANRI: 9,        // J: 管理費
  SHUZEN: 10,      // K: 修繕積立金
  CASHFLOW_NOW: 11,// L: 月々の収支・現行賃料（ページでは使わない）
  CASHFLOW_EST: 12,// M: 月々の収支・想定賃料
  OWN_FUNDS: 13,   // N: 必要自己資金
  FLOOR: 14,       // O: 所在階・向き
  STATION: 15,     // P: 最寄駅
  AREA_SQM: 16,    // Q: 専有面積
  LAYOUT: 17,      // R: 間取り
  BUILT: 18,       // S: 築年月
  STRONG: 19,      // T: 強み
  WEAK: 20         // U: 弱み
  // V: レインズ番号はページでは使わない
};


// 「戸建（PC）」タブの列構成（0始まり。A列=0）
var COL_HOUSE = {
  NAME: 0,      // A: 物件名・所在地（2行目に 地図・SUUMO・図面 のリンク文字）
  RANK: 1,      // B: おすすめランク（A / B / C / －）
  PRICE: 2,     // C: 価格（万円）
  TSUBO: 3,     // D: 坪単価（万円/坪、建物面積ベース）
  LOAN: 4,      // E: ローン返済（円/月）
  PARKING: 5,   // F: 駐車場
  TOTAL: 6,     // G: 月額合計（円/月、ローン返済のみ）
  LAND: 7,      // H: 土地面積（㎡）
  STATION: 8,   // I: 最寄駅（路線・徒歩）
  BLDG_AREA: 9, // J: 建物面積（㎡）
  FLOORS: 10,   // K: 階建
  LAYOUT: 11,   // L: 間取り
  BUILT: 12,    // M: 築年月
  STRONG: 13,   // N: 強み
  WEAK: 14      // O: 弱み・要確認
  // P: レインズ番号はページでは使わない
};


function doGet(e) {
  var spreadsheetId = DEFAULT_SPREADSHEET_ID;
  if (e && e.parameter && e.parameter.id) {
    spreadsheetId = String(e.parameter.id);
  }


  // 表示対象ランク（?ranks=ABC のように指定。無指定・空なら従来どおり 'AB'）
  var ranks = 'AB';
  if (e && e.parameter && e.parameter.ranks) {
    var ranksParam = String(e.parameter.ranks).trim();
    if (ranksParam !== '') {
      ranks = ranksParam;
    }
  }


  // 既定エリア名（エリア見出し行が無いシートで最初に作られるエリアの名前。
  // ?area= で指定があればその値、なければ従来どおり「湾岸」）
  var defaultAreaName = '湾岸';
  if (e && e.parameter && e.parameter.area) {
    var areaParam = String(e.parameter.area).trim();
    if (areaParam !== '') {
      defaultAreaName = areaParam;
    }
  }


  // 表示モード（?mode=invest で収益物件モード、?mode=house で戸建モード。
  // それ以外は通常モード）
  var mode = 'normal';
  if (e && e.parameter && e.parameter.mode) {
    var modeParam = String(e.parameter.mode).trim();
    if (modeParam === 'invest' || modeParam === 'house') {
      mode = modeParam;
    }
  }


  var data;
  try {
    data = buildData_(spreadsheetId, ranks, defaultAreaName, mode);
  } catch (err) {
    data = {
      areas: [],
      areaLine: '',
      totalCount: 0,
      updatedLabel: '',
      errorMessage: '物件データの読み込みに失敗しました。時間をおいて再度開いてください。'
    };
  }


  var template = HtmlService.createTemplateFromFile('Index');
  template.areas = data.areas;
  template.areaLine = data.areaLine;
  template.totalCount = data.totalCount;
  template.updatedLabel = data.updatedLabel;
  template.errorMessage = data.errorMessage || '';
  // ヘッダーの「（おすすめランクA・B）」表記は ranks が 'AB' のときだけ出す
  template.rankNote = (ranks === 'AB') ? '（おすすめランクA・B）' : '';
  // 月額合計の注記文は通常モードのときだけ出す（収益物件・戸建モードでは出さない）
  template.showNote = (mode === 'normal');


  return template.evaluate()
    .setTitle('おすすめ物件リスト')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}


/**
 * シートを読み、表示用データを作る。
 * 値はシートの表示文字列（getDisplayValues）をそのまま使い、加工しない。
 * mode が 'invest' のときは収益物件モード（「PC用（一棟）」「PC用（区分）」の2タブ）。
 */
function buildData_(spreadsheetId, ranks, defaultAreaName, mode) {
  var ss = SpreadsheetApp.openById(spreadsheetId);


  if (mode === 'invest') {
    return buildInvestData_(ss, spreadsheetId, ranks);
  }


  if (mode === 'house') {
    return buildHouseData_(ss, spreadsheetId, ranks);
  }


  var sheet = ss.getSheetByName(TARGET_SHEET_NAME);
  if (!sheet) {
    throw new Error('タブ「' + TARGET_SHEET_NAME + '」が見つかりません');
  }


  var lastRow = sheet.getLastRow();
  var areas = [];
  var totalCount = 0;


  if (lastRow >= 2) {
    // 2行目以降（1行目は見出し）
    var values = sheet.getRange(2, 1, lastRow - 1, COL.WEAK + 1).getDisplayValues();
    var richTexts = sheet.getRange(2, 1, lastRow - 1, 1).getRichTextValues();


    var current = null; // { name: '湾岸', props: [] }


    for (var i = 0; i < values.length; i++) {
      var row = values[i];
      var nameRaw = String(row[COL.NAME] || '');
      var rank = String(row[COL.RANK] || '').trim();


      // エリア見出し行（物件名に「エリア」を含み、ランクが空）
      if (nameRaw.indexOf('エリア') >= 0 && rank === '') {
        var label = nameRaw.replace(/\s+/g, ' ').trim();
        var areaName;
        if (label.indexOf('城南') >= 0) {
          areaName = '城南（大森・蒲田）';
        } else if (label.indexOf('川崎') >= 0) {
          areaName = '川崎・鶴見';
        } else {
          areaName = label;
        }
        current = { name: areaName, props: [] };
        areas.push(current);
        continue;
      }


      // エリア見出しより前の行は既定エリア（無指定時は「湾岸」）
      if (current === null) {
        current = { name: defaultAreaName, props: [] };
        areas.push(current);
      }


      // 空行は読み飛ばす
      if (nameRaw.trim() === '' && rank === '') {
        continue;
      }


      // 表示対象は ranks に含まれるランクのみ（無指定時はA・Bのみで、
      // Cと参考掲載「－」は出さない）
      if (rank === '' || ranks.indexOf(rank) < 0) {
        continue;
      }


      current.props.push(buildProperty_(row, richTexts[i][0], rank));
      totalCount++;
    }
  }


  return finishData_(ss, spreadsheetId, areas, totalCount);
}


/**
 * 収益物件モードの表示データを作る。
 * 「PC用（一棟）」をエリア「一棟」、「PC用（区分）」をエリア「区分」として読む。
 * タブが無い場合はそのエリアを読み飛ばす。
 */
function buildInvestData_(ss, spreadsheetId, ranks) {
  var areas = [];
  var totalCount = 0;


  var tabs = [
    { sheetName: INVEST_SHEET_BUILDING, areaName: '一棟', kind: 'building' },
    { sheetName: INVEST_SHEET_UNIT, areaName: '区分', kind: 'unit' }
  ];


  for (var t = 0; t < tabs.length; t++) {
    var sheet = ss.getSheetByName(tabs[t].sheetName);
    if (!sheet) {
      continue;
    }
    var lastRow = sheet.getLastRow();
    if (lastRow < 2) {
      continue;
    }


    var colMap = (tabs[t].kind === 'building') ? COL_INVEST_BUILDING : COL_INVEST_UNIT;
    var numCols = colMap.WEAK + 1;
    var values = sheet.getRange(2, 1, lastRow - 1, numCols).getDisplayValues();
    var richTexts = sheet.getRange(2, 1, lastRow - 1, 1).getRichTextValues();


    var area = { name: tabs[t].areaName, props: [] };
    for (var i = 0; i < values.length; i++) {
      var row = values[i];
      var nameRaw = String(row[colMap.NAME] || '');
      var rank = String(row[colMap.RANK] || '').trim();


      // 空行は読み飛ばす
      if (nameRaw.trim() === '' && rank === '') {
        continue;
      }


      // 表示対象は ranks に含まれるランクのみ（通常モードと同じ扱い）
      if (rank === '' || ranks.indexOf(rank) < 0) {
        continue;
      }


      if (tabs[t].kind === 'building') {
        area.props.push(buildInvestBuilding_(row, richTexts[i][0], rank));
      } else {
        area.props.push(buildInvestUnit_(row, richTexts[i][0], rank));
      }
      totalCount++;
    }
    areas.push(area);
  }


  if (areas.length === 0) {
    throw new Error('収益物件のタブが見つかりません');
  }


  return finishData_(ss, spreadsheetId, areas, totalCount);
}


/**
 * 戸建モードの表示データを作る。
 * 「マンション（PC）」をエリア「マンション」、「戸建（PC）」をエリア「戸建」として読む。
 * タブが無い場合はそのエリアを読み飛ばす。
 * マンション側の列構成は通常モードの「PC用」と同じため、物件の組み立ては
 * 通常モードの buildProperty_ をそのまま使う。戸建側は列構成が違うため
 * 専用の buildHouse_ で組み立てる。
 */
function buildHouseData_(ss, spreadsheetId, ranks) {
  var areas = [];
  var totalCount = 0;


  var tabs = [
    { sheetName: HOUSE_SHEET_MANSION, areaName: 'マンション', kind: 'mansion' },
    { sheetName: HOUSE_SHEET_KODATE, areaName: '戸建', kind: 'house' }
  ];


  for (var t = 0; t < tabs.length; t++) {
    var sheet = ss.getSheetByName(tabs[t].sheetName);
    if (!sheet) {
      continue;
    }
    var lastRow = sheet.getLastRow();
    if (lastRow < 2) {
      continue;
    }


    var colMap = (tabs[t].kind === 'house') ? COL_HOUSE : COL;
    var numCols = (tabs[t].kind === 'house') ? 16 : colMap.WEAK + 1;
    var values = sheet.getRange(2, 1, lastRow - 1, numCols).getDisplayValues();
    var richTexts = sheet.getRange(2, 1, lastRow - 1, 1).getRichTextValues();


    var area = { name: tabs[t].areaName, props: [] };
    for (var i = 0; i < values.length; i++) {
      var row = values[i];
      var nameRaw = String(row[colMap.NAME] || '');
      var rank = String(row[colMap.RANK] || '').trim();


      // 空行は読み飛ばす
      if (nameRaw.trim() === '' && rank === '') {
        continue;
      }


      // 表示対象は ranks に含まれるランクのみ（通常モードと同じ扱い。
      // シート末尾の検索条件などのメモ行は、ランク欄が A・B・C でないため
      // ここで自然に除外される）
      if (rank === '' || ranks.indexOf(rank) < 0) {
        continue;
      }


      // 戸建はレインズ番号（P列）がある物件だけ表示する
      if (tabs[t].kind === 'house' && String(row[15] || '').trim() === '') {
        continue;
      }


      if (tabs[t].kind === 'house') {
        area.props.push(buildHouse_(row, richTexts[i][0], rank));
      } else {
        area.props.push(buildProperty_(row, richTexts[i][0], rank));
      }
      totalCount++;
    }
    areas.push(area);
  }


  if (areas.length === 0) {
    throw new Error('戸建モードのタブが見つかりません');
  }


  return finishData_(ss, spreadsheetId, areas, totalCount);
}


/**
* 1物件分の表示データを作る（戸建モード・戸建）。
* テキストはHTMLエスケープ済み（改行は<br>化）で返す。
*/
function buildHouse_(row, richText, rank) {
function get(col) {
return String(row[col] == null? '': row[col]).trim();
}
var C = COL_HOUSE;


var nameTags = parseNameTags_(get(C.NAME));
var links = extractLinks_(richText);
var plan = buildPlan_(links);


var specs = [
spec_('最寄駅', get(C.STATION)),
spec_('建物面積', withUnit_(get(C.BLDG_AREA), '㎡')),
spec_('土地面積', withUnit_(get(C.LAND), '㎡')),
spec_('階建', get(C.FLOORS)),
spec_('間取り', get(C.LAYOUT)),
spec_('築年月', get(C.BUILT)),
spec_('駐車場', get(C.PARKING)),
spec_('ローン返済', withUnit_(get(C.LOAN), '円/月'))
];


return {
rank: rank,
name: escHtml_(nameTags.name),
tags: nameTags.tags,
price: escHtml_(get(C.PRICE)),
tsubo: escHtml_(get(C.TSUBO)),
tsuboLabel: '坪単価',
subLine: '',
specs: specs,
totalLabel: '月額合計',
totalNote: '（ローン返済のみ）',
total: escHtml_(get(C.TOTAL)),
strong: escHtml_(get(C.STRONG)),
weak: escHtml_(get(C.WEAK)),
buttons: buildButtons_(links),
planUrl: plan.planUrl,
planImg: plan.planImg
};
}


/**
 * エリア一覧の後処理（0件エリアの除外、更新日の付与）を共通化したもの。
 */
function finishData_(ss, spreadsheetId, areas, totalCount) {
  // 物件が0件のエリアは見出しごと出さない
  var visibleAreas = [];
  var areaNames = [];
  for (var a = 0; a < areas.length; a++) {
    if (areas[a].props.length > 0) {
      visibleAreas.push({
        name: escHtml_(areas[a].name),
        props: areas[a].props
      });
      areaNames.push(areas[a].name);
    }
  }


  // 更新日 = シートファイルの最終更新日
  var updated = DriveApp.getFileById(spreadsheetId).getLastUpdated();
  var updatedLabel = Utilities.formatDate(updated, 'Asia/Tokyo', 'yyyy年M月d日');


  return {
    areas: visibleAreas,
    areaLine: escHtml_(areaNames.join(' ／ ')),
    totalCount: totalCount,
    updatedLabel: updatedLabel,
    errorMessage: ''
  };
}


/**
* 物件名セル（1行目）から表示名とタグを取り出す共通処理。
* 新着・値下げのタグは抜き出し、物件名からは外す。
*/
function parseNameTags_(nameCell) {
  var name = String(nameCell == null ? '' : nameCell).trim().split('\n')[0].trim();


  var tags = [];
  var tagShinchaku = '\u3010\u65b0\u7740\u3011';
  var tagNesage = '\u3010\u5024\u4e0b\u3052\u3011';
  if (name.indexOf(tagShinchaku) >= 0) {
    tags.push({ label: '\u65b0\u7740', cls: 'tag-x1' });
    name = name.split(tagShinchaku).join('');
  }
  if (name.indexOf(tagNesage) >= 0) {
    tags.push({ label: '\u5024\u4e0b\u3052', cls: 'tag-x2' });
    name = name.split(tagNesage).join('');
  }
  var tagKakaku = '\u3010\u4fa1\u683c\u8a02\u6b63\u3011';
  if (name.indexOf(tagKakaku) >= 0) {
    tags.push({ label: '\u4fa1\u683c\u8a02\u6b63', cls: 'tag-x2' });
    name = name.split(tagKakaku).join('');
  }


  return { name: name.trim(), tags: tags };
}


/**
* リンク文字からボタンの配列を作る共通処理。
* 通常モードのシートに無いリンク文字（楽待・掲載ページ）はボタンにならない。
*/
function buildButtons_(links) {
var buttons = [];
if (links['SUUMO']) {
buttons.push({ label: 'SUUMOで見る', cls: 'btn-suumo', url: escAttr_(links['SUUMO'])});
}
if (links['楽待']) {
buttons.push({ label: '楽待で見る', cls: 'btn-rakumachi', url: escAttr_(links['楽待'])});
}
if (links['掲載ページ']) {
buttons.push({ label: '掲載ページ', cls: 'btn-page', url: escAttr_(links['掲載ページ'])});
}
if (links['アットホーム']) {
buttons.push({ label: 'アットホームで見る', cls: 'btn-athome', url: escAttr_(links['アットホーム'])});
}
if (links['図面']) {
buttons.push({ label: '図面を見る', cls: 'btn-plan', url: escAttr_(links['図面'])});
}
if (links['地図']) {
buttons.push({ label: '地図', cls: 'btn-map', url: escAttr_(links['地図'])});
}
return buttons;
}


/**
* 図面リンクから、カード内表示用の画像URL（planImg）を作る共通処理。
* ドライブのファイルならサムネイルURLを使う。それ以外の http(s) URL
* （SUUMOの画像URLなど）なら、そのURLをそのまま画像として使う。
*/
function buildPlan_(links) {
var planUrl = '';
var planImg = '';
if (links['図面']) {
planUrl = escAttr_(links['図面']);
var planFileId = driveFileId_(links['図面']);
if (planFileId) {
planImg = escAttr_('https://drive.google.com/thumbnail?id=' + planFileId + '&sz=w1200');
} else {
var imgUrl = planImageUrl_(links['図面']);
if (imgUrl) {
planImg = escAttr_(imgUrl);
}
}
}
return { planUrl: planUrl, planImg: planImg};
}


/** 明細1項目（ラベルと値のペア）。値はエスケープ済みで返す。 */
function spec_(label, value) {
return { label: escHtml_(label), value: escHtml_(value)};
}


/**
* 値に単位が付いていない場合だけ単位を足す（シート側の表示に単位が
* 含まれている場合は二重に付けない）。空文字はそのまま返す。
*/
function withUnit_(value, unit) {
var v = String(value == null? '': value).trim();
if (v === '') {
return '';
}
if (unit === '円/月' || unit === '円') {
return (v.indexOf('円') >= 0)? v: v + unit;
}
if (unit === '㎡') {
return (v.indexOf('㎡') >= 0)? v: v + unit;
}
return v + unit;
}


/** 利回りの値に「％」が付いていない場合だけ足す。空文字はそのまま返す。 */
function withPct_(value) {
var v = String(value == null? '': value).trim();
if (v === '') {
return '';
}
if (v.indexOf('%') >= 0 || v.indexOf('％') >= 0) {
return v;
}
return v + '％';
}


/**
* 1物件分の表示データを作る（通常モード）。
* テキストはHTMLエスケープ済み（改行は<br>化）で返す。
*/
function buildProperty_(row, richText, rank) {
function get(col) {
return String(row[col] == null? '': row[col]).trim();
}


var nameTags = parseNameTags_(get(COL.NAME));
var links = extractLinks_(richText);
var plan = buildPlan_(links);


var floor = get(COL.FLOOR);
var station = get(COL.STATION);
var areaSqm = get(COL.AREA_SQM);
var layout = get(COL.LAYOUT);
var built = get(COL.BUILT);
var loan = get(COL.LOAN);
var kanri = get(COL.KANRI);
var shuzen = get(COL.SHUZEN);


// 明細は従来の表示（項目・順番・単位）どおりに組み立てる
var specs = [
spec_('所在階・向き', floor),
spec_('最寄駅', station),
spec_('専有面積', areaSqm + '㎡'),
spec_('間取り', layout),
spec_('築年月', built),
spec_('管理費', kanri + '円/月'),
spec_('修繕積立金', shuzen + '円/月'),
spec_('ローン返済', loan + '円/月')
];


return {
rank: rank,
name: escHtml_(nameTags.name),
tags: nameTags.tags,
price: escHtml_(get(COL.PRICE)),
tsubo: escHtml_(get(COL.TSUBO)),
tsuboLabel: '坪単価',
subLine: '',
specs: specs,
totalLabel: '月額合計',
totalNote: '（ローン返済＋管理費＋修繕積立金）',
loan: escHtml_(loan),
kanri: escHtml_(kanri),
shuzen: escHtml_(shuzen),
total: escHtml_(get(COL.TOTAL)),
floor: escHtml_(floor),
station: escHtml_(station),
areaSqm: escHtml_(areaSqm),
layout: escHtml_(layout),
built: escHtml_(built),
strong: escHtml_(get(COL.STRONG)),
weak: escHtml_(get(COL.WEAK)),
buttons: buildButtons_(links),
planUrl: plan.planUrl,
planImg: plan.planImg
};
}


/**
* 1物件分の表示データを作る（収益物件モード・一棟）。
* テキストはHTMLエスケープ済み（改行は<br>化）で返す。
*/
function buildInvestBuilding_(row, richText, rank) {
function get(col) {
return String(row[col] == null? '': row[col]).trim();
}
var C = COL_INVEST_BUILDING;


var nameTags = parseNameTags_(get(C.NAME));
var links = extractLinks_(richText);
var plan = buildPlan_(links);


var specs = [
spec_('構造', get(C.STRUCTURE)),
spec_('築年月', get(C.BUILT)),
spec_('土地面積', withUnit_(get(C.LAND), '㎡')),
spec_('延床面積', withUnit_(get(C.FLOOR_AREA), '㎡')),
spec_('総戸数・間取り構成', get(C.UNITS)),
spec_('最寄駅', get(C.STATION)),
spec_('満室想定賃料', withUnit_(get(C.RENT_FULL), '円/月')),
spec_('ローン返済', withUnit_(get(C.LOAN), '円/月')),
spec_('運営経費', withUnit_(get(C.EXPENSE), '円/月')),
spec_('必要自己資金', withUnit_(get(C.OWN_FUNDS), '円')),
spec_('賃料上昇余地', get(C.RENT_UPSIDE))
];


var yieldText = withPct_(get(C.YIELD));


return {
rank: rank,
name: escHtml_(nameTags.name),
tags: nameTags.tags,
price: escHtml_(get(C.PRICE)),
tsubo: escHtml_(get(C.TSUBO)),
tsuboLabel: '土地坪単価',
subLine: yieldText? escHtml_('表面利回り ' + yieldText): '',
specs: specs,
totalLabel: '月々の収支',
totalNote: '',
total: escHtml_(get(C.CASHFLOW)),
strong: escHtml_(get(C.STRONG)),
weak: escHtml_(get(C.WEAK)),
buttons: buildButtons_(links),
planUrl: plan.planUrl,
planImg: plan.planImg
};
}


/**
* 1物件分の表示データを作る（収益物件モード・区分）。
* テキストはHTMLエスケープ済み（改行は<br>化）で返す。
*/
function buildInvestUnit_(row, richText, rank) {
function get(col) {
return String(row[col] == null? '': row[col]).trim();
}
var C = COL_INVEST_UNIT;


var nameTags = parseNameTags_(get(C.NAME));
var links = extractLinks_(richText);
var plan = buildPlan_(links);


var specs = [
spec_('所在階・向き', get(C.FLOOR)),
spec_('最寄駅', get(C.STATION)),
spec_('専有面積', withUnit_(get(C.AREA_SQM), '㎡')),
spec_('間取り', get(C.LAYOUT)),
spec_('築年月', get(C.BUILT)),
spec_('現行賃料', withUnit_(get(C.RENT_NOW), '円/月')),
spec_('想定賃料', withUnit_(get(C.RENT_EST), '円/月')),
spec_('ローン返済', withUnit_(get(C.LOAN), '円/月')),
spec_('管理費', withUnit_(get(C.KANRI), '円/月')),
spec_('修繕積立金', withUnit_(get(C.SHUZEN), '円/月')),
spec_('必要自己資金', withUnit_(get(C.OWN_FUNDS), '円'))
];


var yieldNow = withPct_(get(C.YIELD_NOW));
var yieldEst = withPct_(get(C.YIELD_EST));
var subLine = '';
if (yieldNow || yieldEst) {
subLine = '現行利回り ' + yieldNow + '／想定 ' + yieldEst;
}


return {
rank: rank,
name: escHtml_(nameTags.name),
tags: nameTags.tags,
price: escHtml_(get(C.PRICE)),
tsubo: escHtml_(get(C.TSUBO)),
tsuboLabel: '坪単価',
subLine: subLine? escHtml_(subLine): '',
specs: specs,
totalLabel: '月々の収支（想定賃料）',
totalNote: '',
total: escHtml_(get(C.CASHFLOW_EST)),
strong: escHtml_(get(C.STRONG)),
weak: escHtml_(get(C.WEAK)),
buttons: buildButtons_(links),
planUrl: plan.planUrl,
planImg: plan.planImg
};
}


/**
 * Googleドライブの共有URLからファイルIDを取り出す。
 * 対応形式: drive.google.com/file/d/<ID>/...、drive.google.com/open?id=<ID>、
 * drive.google.com/uc?id=<ID>、docs.google.com/.../d/<ID>/...
 * ドライブのURLでない場合やIDが取れない場合は空文字を返す。
 */
function driveFileId_(url) {
  if (!url) {
    return '';
  }
  var s = String(url);
  if (s.indexOf('drive.google.com') < 0 && s.indexOf('docs.google.com') < 0) {
    return '';
  }
  var m = s.match(/\/d\/([-\w]{10,})/);
  if (m) {
    return m[1];
  }
  m = s.match(/[?&]id=([-\w]{10,})/);
  if (m) {
    return m[1];
  }
  return '';
}


/**
 * ドライブ以外の図面リンクから、カード内表示用の画像URLを作る。
 * http:// または https:// で始まるURLでなければ空文字を返す。
 * SUUMOの resizeImage 形式（URLに「resizeImage」と「w=」を含む）の場合は、
 * 小さいサムネイル指定のままでは粗いため、w を 1000 に置き換えて
 * h パラメータを取り除き、大きい画像で表示する。
 */
function planImageUrl_(url) {
  if (!url) {
    return '';
  }
  var s = String(url);
  if (s.indexOf('http://') !== 0 && s.indexOf('https://') !== 0) {
    return '';
  }
  if (s.indexOf('resizeImage') >= 0 && /[?&]w=/.test(s)) {
    s = s.replace(/([?&])w=[0-9]+/, '$1w=1000');
    // h パラメータを取り除く（末尾・中間・先頭の各位置に対応）
    s = s.replace(/&h=[0-9]+/, '');
    s = s.replace(/\?h=[0-9]+&/, '?');
    s = s.replace(/\?h=[0-9]+$/, '');
  }
  return s;
}


/**
 * リッチテキストの各ラン（文字列の区切り）から、リンク文字に対応するURLを取り出す。
 * 1つのランに複数のリンク文字が含まれる場合は、そのランのURLを各文字に割り当てる。
 */
function extractLinks_(richText) {
  var out = {};
  if (!richText) {
    return out;
  }
  var labels = ['地図', 'SUUMO', 'アットホーム', '図面', '楽待', '掲載ページ'];
  var runs = richText.getRuns();
  for (var i = 0; i < runs.length; i++) {
    var url = runs[i].getLinkUrl();
    if (!url) {
      continue;
    }
    var seg = runs[i].getText() || '';
    for (var j = 0; j < labels.length; j++) {
      if (seg.indexOf(labels[j]) >= 0 && !out[labels[j]]) {
        out[labels[j]] = url;
      }
    }
  }
  return out;
}


/** HTML本文用エスケープ（改行は <br> に変換） */
function escHtml_(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
    .replace(/\n/g, '<br>');
}


/** href属性用エスケープ */
function escAttr_(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}