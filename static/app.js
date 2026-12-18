const $ = (id) => document.getElementById(id);
let rows = [];
const money = new Intl.NumberFormat('zh-TW', {
  style: 'currency',
  currency: 'TWD',
  maximumFractionDigits: 2,
});

function node(tag, text, cls) {
  const e = document.createElement(tag);
  e.textContent = text;
  if (cls) e.className = cls;
  return e;
}

function render() {
  const list = rows
    .filter((x) => !$('filter').value || x.platform === $('filter').value)
    .filter(
      (x) =>
        !['L', 'kg'].includes($('sort').value) ||
        (x.unit === $('sort').value && x.unit_price != null),
    )
    .sort((a, b) => {
      const m = $('sort').value;
      return m === 'similarity'
        ? b.similarity - a.similarity || a.price - b.price
        : m === 'price'
          ? a.price - b.price
          : m === 'desc'
            ? b.price - a.price
            : a.unit_price - b.unit_price;
    })
    .slice(0, Number($('limit').value));

  $('results').replaceChildren();
  if (!list.length) $('results').append(node('p', '沒有符合條件的商品。'));

  list.forEach((x, i) => {
    const item = node('div', '', 'item'),
      info = node('div', ''),
      cost = node('div', '', 'cost');

    info.append(
      node('strong', x.name),
      node('div', x.platform + ' · 相似度 ' + x.similarity.toFixed(3), 'meta'),
    );
    cost.append(node('div', money.format(x.price), 'price'));

    if (x.unit_price != null)
      cost.append(
        node('div', money.format(x.unit_price) + ' / ' + x.unit, 'meta'),
      );

    if (x.quantity != null)
      info.append(
        node('div', x.size + ' ' + x.unit + ' × ' + x.quantity, 'meta'),
      );

    if (x.url) {
      const a = node('a', '查看商品');
      a.href = x.url;
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      cost.append(a);
    }

    item.append(node('strong', String(i + 1).padStart(2, '0')), info, cost);
    $('results').append(item);
  });
}

$('limit').onchange = render;
$('filter').onchange = render;
$('sort').onchange = render;

$('form').onsubmit = async (e) => {
  e.preventDefault();

  const platforms = [
    ...document.querySelectorAll('input[type=checkbox][value]:checked'),
  ].map((x) => x.value);

  if (!platforms.length) {
    $('message').textContent = '請至少選擇一個平台';
    return;
  }

  rows = [];
  render();
  $('statuses').replaceChildren();
  $('submit').disabled = true;
  $('message').textContent = '正在搜尋各平台，首次載入模型可能需要較長時間…';
  const start = performance.now();

  try {
    const r = await fetch('/api/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        keyword: $('keyword').value,
        platforms,
        mode: $('mode').value,
        min_price: Number($('min_price').value),
        max_price:
          $('max_price').value === '' ? null : Number($('max_price').value),
        exclude_accessories: $('exclude').checked,
      }),
    });
    const data = await r.json();
    if (!r.ok)
      throw Error(typeof data.detail === 'string' ? data.detail : '搜尋失敗');

    rows = data.products;
    $('filter').value = '';
    render();

    data.statuses.forEach((s) =>
      $('statuses').append(
        node('div', s.platform + '｜' + s.count + ' 件｜' + s.status, 'status'),
      ),
    );

    $('message').textContent =
      `搜尋完成：${rows.length} 件相關商品，耗時 ${((performance.now() - start) / 1000).toFixed(1)} 秒`;
  } catch (err) {
    $('message').textContent = err.message;
  } finally {
    $('submit').disabled = false;
  }
};

const keywordInput = $('keyword');
const suggestionList = $('keyword-suggestions');

const suggestionCatalog = [
  // 3C 與通用商品名稱
  ['智慧型手機', '3c手機 Android手機 安卓手機 智慧手機 手機'],
  ['筆記型電腦', '3c筆電 筆電 手提電腦 laptop notebook'],
  ['平板電腦', '3c平板 平板 tablet'],
  ['電腦螢幕', '3c螢幕 顯示器 monitor 電競螢幕'],
  ['藍牙耳機', '3c耳機 無線耳機 真無線耳機 tws earbuds'],
  ['行動電源', '3c行動電源 充電寶 移動電源 powerbank'],
  ['無線滑鼠', '3c滑鼠 藍牙滑鼠 滑鼠 mouse 鼠標'],
  ['AirPods', 'Apple 蘋果耳機 藍牙耳機 真無線耳機'],
  ['AirPods Pro 3', 'Apple 蘋果耳機 降噪耳機 真無線耳機 第三代'],
  ['AirPods Pro 2', 'Apple 蘋果耳機 降噪耳機 真無線耳機 第二代'],
  ['AirPods 4', 'Apple 蘋果耳機 藍牙耳機 真無線耳機 第四代'],
  ['AirPods Max', 'Apple 蘋果耳機 頭戴式耳機 耳罩式耳機'],
  ['MacBook Air', 'Apple 蘋果 筆記型電腦 筆電'],
  ['Sony WH-1000XM5', '索尼 降噪耳機 頭戴式耳機 耳罩式耳機'],
  ['Sony WF-1000XM5', '索尼 降噪耳機 真無線耳機 藍牙耳機'],
  ['Samsung Galaxy Buds3 Pro', '三星 降噪耳機 真無線耳機 藍牙耳機'],
  ['Bose QuietComfort 45', 'Bose QC45 降噪耳機 頭戴式耳機 耳罩式耳機'],
  ['iPhone 16 Pro', 'Apple 蘋果手機 ipone 16 pro iphome 16 pro'],
  ['iPhone 16 Pro 256GB', 'Apple 蘋果手機'],
  ['iPhone 16 Pro Max', 'Apple 蘋果手機'],
  ['iPhone 16', 'Apple 蘋果手機'],
  ['Samsung Galaxy S24 Ultra', '三星手機'],
  ['Google Pixel 9 Pro', '谷歌手機 Google手機'],
  ['iPad Air', 'Apple平板 蘋果平板 iPad 平板電腦'],
  ['iPad Pro', 'Apple平板 蘋果平板 iPad 平板電腦'],
  ['MacBook Pro', 'Apple筆電 蘋果筆電 筆記型電腦 筆電'],
  ['ASUS Zenbook', '華碩筆電 輕薄筆電 筆記型電腦 筆電'],
  ['Lenovo ThinkPad', '聯想筆電 商務筆電 筆記型電腦 筆電'],
  ['Logitech MX Master 3S', '羅技滑鼠 羅技 無線滑鼠 藍牙滑鼠'],
  ['機械鍵盤', '電競鍵盤 mechanicalkeyboard 鍵盤'],
  ['USB-C 充電器', 'typec充電器 快充頭 充電頭 GaN充電器'],
  ['USB-C 傳輸線', 'typec線 充電線 typec充電線 usb線'],
  ['外接 SSD', '行動固態硬碟 可攜式SSD 外接固態硬碟 外接硬碟'],
  ['無線路由器', 'WiFi分享器 無線分享器 路由器 router Wifi路由器'],
  ['智慧手錶', '智能手錶 穿戴裝置 smartwatch'],
  ['Apple Watch', '蘋果手錶 Apple手錶 智慧手錶'],
  ['Nintendo Switch', '任天堂Switch NS 遊戲主機 掌上型遊戲機'],
  ['PlayStation 5', 'PS5 Sony遊戲主機 家用遊戲機'],
  ['電子書閱讀器', '電子閱讀器 電子紙閱讀器 ebookreader'],

  // 家電與常用別名
  ['分離式冷氣', '家電 冷氣機 空調 冷暖氣機 變頻冷氣'],
  ['雙門冰箱', '家電 電冰箱 冰箱 冷藏冰箱'],
  ['滾筒洗衣機', '家電 前開式洗衣機 洗衣機 洗衣設備'],
  ['變頻除濕機', '家電 除濕機 抽濕機 防潮機'],
  ['空氣清淨機', '家電 空氣淨化器 空氣清潔機 空清機'],
  ['無線吸塵器', '家電 吸塵機 吸塵器 手持吸塵器 直立式吸塵器'],
  ['掃拖機器人', '家電 掃地機器人 掃地機 掃拖一體機 掃地拖地機器人'],
  ['窗型冷氣', '冷氣機 窗機 空調 變頻窗型冷氣'],
  ['直立式洗衣機', '上掀式洗衣機 洗衣機 洗衣設備'],
  ['烘衣機', '乾衣機 乾衣設備 衣物烘乾機'],
  ['液晶電視', '智慧電視 智能電視 電視機 4K電視'],
  ['循環扇', '電風扇 空氣循環扇 循環電扇'],
  ['電暖器', '暖風機 電暖爐 電暖風機'],
  ['電子鍋', '電飯鍋 煮飯機 飯鍋 IH電子鍋'],
  ['大同電鍋', '電鍋 萬用電鍋 TATUNG電鍋'],
  ['氣炸鍋', '空氣炸鍋 無油炸鍋 airfryer'],
  ['微波爐', '微波加熱機 微波加熱爐 microwave'],
  ['電烤箱', '烤箱 桌上型烤箱 toasteroven'],
  ['快煮壺', '電熱水壺 熱水壺 快煮水壺 電水壺'],
  ['膠囊咖啡機', '咖啡機 膠囊機 咖啡膠囊機'],
  ['義式咖啡機', '半自動咖啡機 義式濃縮咖啡機 espresso機'],
  ['洗碗機', '洗碟機 自動洗碗機 dishwasher'],
  ['負離子吹風機', '吹風機 風筒 吹髮機 hairdryer'],
  ['電動牙刷', '聲波牙刷 音波牙刷 充電牙刷'],

  // 衛生紙品牌與其他日常消耗品
  ['抽取式衛生紙', '面紙 衛生紙 品牌衛生紙 紙巾 tissue'],
  ['舒潔抽取式衛生紙', '舒潔 Kleenex 衛生紙 衛生紙品牌 面紙 抽取式'],
  ['五月花抽取式衛生紙', '五月花 Mayflower 衛生紙 衛生紙品牌 面紙 抽取式'],
  ['春風抽取式衛生紙', '春風 衛生紙 衛生紙品牌 面紙 抽取式'],
  ['得意抽取式衛生紙', '得意 衛生紙 衛生紙品牌 面紙 抽取式'],
  ['倍潔雅抽取式衛生紙', '倍潔雅 衛生紙 衛生紙品牌 面紙 抽取式'],
  ['PASEO 抽取式衛生紙', 'PASEO 衛生紙 衛生紙品牌 面紙 抽取式'],
  ['可麗舒抽取式衛生紙', '可麗舒 衛生紙 衛生紙品牌 面紙 抽取式'],
  ['蒲公英抽取式衛生紙', '蒲公英 衛生紙 衛生紙品牌 再生衛生紙 環保衛生紙'],
  ['捲筒衛生紙', '卷筒衛生紙 捲紙 卷紙 廁紙 toiletpaper'],
  ['廚房紙巾', '廚房用紙 吸油紙廚房 廚房衛生紙 廚房紙捲'],
  ['擦手紙', '抽取式擦手紙 洗手間用紙 吸水紙巾'],
  ['牛奶', '鮮乳 鮮奶 牛乳 milk 全脂鮮乳 保久乳'],
  ['保久乳', '常溫牛奶 保久奶 uht'],
  ['奶粉', '全脂奶粉 沖泡奶粉 milk powder'],
  ['濕紙巾', '濕巾 wet wipes'],
  ['ARIEL 4D 洗衣膠囊', '洗衣球 洗衣凝珠 laundry pods'],
  ['洗衣精', '洗衣液 laundry detergent'],
  ['洗碗精', '洗潔精 洗碗液 dishsoap'],
  ['垃圾袋', '清潔袋 垃圾包'],
  ['牙膏', '潔牙膏 toothpaste'],
  ['嬰兒尿布', '紙尿褲 紙尿片 嬰兒尿片'],
  ['洗髮精', '洗髮乳 洗髮水 shampoo'],
  ['沐浴乳', '沐浴露 沐浴精 bodywash'],
  ['濾掛咖啡', '掛耳咖啡 耳掛咖啡 咖啡濾掛包'],
  ['瓶裝水', '包裝飲用水 礦泉水 飲用水'],
  ['來一客風味杯', '杯麵 泡麵 即食麵'],
  ['維力炸醬桶麵', '泡麵 桶麵 乾拌麵'],
];

// 台灣通路曾核對到單品報價達 NT$3,000 以上的型號；結帳價以搜尋結果為準。
const mouseSuggestions = [
  ['Logitech G Pro X Superlight 2', '羅技 gpro gprox gpx gpx2 superlight2 電競滑鼠'],
  ['Logitech G Pro X Superlight 2 DEX', '羅技 gpro gprox gpx2dex superlight2dex dex 電競滑鼠'],
  ['Logitech G Pro X Superlight 2C', '羅技 gpro gprox gpx2c superlight2c 小手 電競滑鼠'],
  ['Logitech G Pro X Superlight 2C SE', '羅技 gpro gprox gpx2cse superlight2cse 小手 電競滑鼠'],
  ['Logitech G Pro X Superlight 2 SE', '羅技 gpro gprox gpx2se superlight2se 電競滑鼠'],
  ['Logitech G Pro 2 Lightspeed', '羅技 gpro gpro2 gpw2 lightspeed 電競滑鼠'],
  ['Logitech G Pro X 2 Superstrike', '羅技 gpro gprox gprox2 superstrike superstrike2 電競滑鼠'],
  ['Logitech G Pro X 3 Superstrike', '羅技 gpro gprox gprox3 superstrike superstrike3 電競滑鼠'],
  ['Logitech G502 X Lightspeed', '羅技 g502x g502xl g502xlightspeed 電競滑鼠'],
  ['Logitech G502 X Plus', '羅技 g502x g502xplus 電競滑鼠'],
  ['Logitech G903 Lightspeed', '羅技 g903 電競滑鼠'],
  ['Logitech MX Master 4', '羅技 mxmaster mxmaster4 mx4 文書滑鼠 無線滑鼠'],
  ['Logitech MX Master 4 for Mac', '羅技 mxmaster mxmaster4 mxmaster4mac mx4mac 文書滑鼠 無線滑鼠'],
  ['Logitech MX Master 4 企業版', '羅技 mxmaster mxmaster4 mxmaster4business 商務滑鼠 無線滑鼠'],

  ['Razer Viper V4 Pro', '雷蛇 毒蝰 毒奎 viperv viperv4 viperv4pro v4pro 電競滑鼠'],
  ['Razer Viper V4 Pro Faker', '雷蛇 毒蝰 viperv viperv4 viperv4pro viperv4faker faker 電競滑鼠'],
  ['Razer Viper V3 Pro', '雷蛇 毒蝰 毒奎 viperv viperv3 viperv3pro v3pro 電競滑鼠'],
  ['Razer Viper V3 Pro Sentinels Edition', '雷蛇 毒蝰 viperv viperv3 viperv3pro sentinels 電競滑鼠'],
  ['Razer Viper V3 Pro CS2', '雷蛇 毒蝰 viperv viperv3 viperv3pro viperv3cs2 絕對武力 電競滑鼠'],
  ['Razer Viper V3 Pro EVA-02', '雷蛇 毒蝰 viperv viperv3 viperv3pro viperv3eva 福音戰士 貳號機 電競滑鼠'],
  ['Razer Viper V3 Pro 電競綠限量版', '雷蛇 毒蝰 viperv viperv3 viperv3pro 電競綠 電競滑鼠'],
  ['Razer Viper V3 Pro SE 鳴潮聯名', '雷蛇 毒蝰 viperv viperv3 viperv3pro viperv3prose 達妮婭 電競滑鼠'],
  ['Razer Viper V3 Pro SE 星穹鐵道聯名', '雷蛇 毒蝰 viperv viperv3 viperv3pro viperv3prose 銀狼 電競滑鼠'],
  ['Razer DeathAdder V4 Pro', '雷蛇 煉獄蝰蛇 煉獄奎蛇 deathadderv4 dav4pro 電競滑鼠'],
  ['Razer DeathAdder V4 Pro EVA-01', '雷蛇 煉獄蝰蛇 煉獄奎蛇 deathadderv4 dav4pro 福音戰士 初號機 電競滑鼠'],
  ['Razer DeathAdder V4 Pro NiKo', '雷蛇 煉獄蝰蛇 煉獄奎蛇 deathadderv4 dav4pro niko 電競滑鼠'],
  ['Razer DeathAdder V3 Pro', '雷蛇 煉獄蝰蛇 煉獄奎蛇 deathadderv3 dav3pro 電競滑鼠'],
  ['Razer Basilisk V4 Pro', '雷蛇 巴塞利斯蛇 basiliskv4 電競滑鼠'],
  ['Razer Basilisk V4 HyperSpeed', '雷蛇 巴塞利斯蛇 basiliskv4 hyperspeed 電競滑鼠'],
  ['Razer Basilisk V3 Pro', '雷蛇 巴塞利斯蛇 basiliskv3 basiliskv3pro 電競滑鼠'],
  ['Razer Basilisk V3 Pro 35K', '雷蛇 巴塞利斯蛇 basiliskv3 basiliskv3pro 35k 電競滑鼠'],
  ['Razer Naga V3 Pro', '雷蛇 那伽梵蛇 nagav3 mmo滑鼠 多鍵滑鼠'],
  ['Razer Naga V2 Pro', '雷蛇 那伽梵蛇 nagav2 mmo滑鼠 多鍵滑鼠'],
  ['Razer Naga V2 HyperSpeed', '雷蛇 那伽梵蛇 nagav2 hyperspeed mmo滑鼠 多鍵滑鼠'],
  ['Razer Pro Click V2 Vertical Edition', '雷蛇 proclick proclickv2 垂直滑鼠 直立式滑鼠 人體工學滑鼠'],

  ['ASUS ROG Harpe II Ace', '華碩 rog harpe harpeii harpe2 harpe2ace 電競滑鼠'],
  ['ASUS ROG Harpe II Ace 影之刃零聯名', '華碩 rog harpe harpeii harpe2 影之刃 電競滑鼠'],
  ['ASUS ROG Harpe Ace Extreme', '華碩 rog harpe harpeace extreme 碳纖維滑鼠 電競滑鼠'],
  ['ASUS ROG Harpe Ace Mini', '華碩 rog harpe harpeace harpemini 小手 電競滑鼠'],
  ['ASUS ROG Keris II Ace', '華碩 rog keris keris2 kerisii 影刃 電競滑鼠'],
  ['ASUS ROG Keris II Origin', '華碩 rog keris keris2 kerisii 影刃 電競滑鼠'],
  ['ASUS ROG Keris II Origin KJP', '華碩 rog keris keris2 kerisii 小島製作 電競滑鼠'],
  ['ASUS ROG Gladius IV Ace', '華碩 rog gladius gladius4 gladiusiv 電競滑鼠'],
  ['ASUS ROG Gladius III Wireless AimPoint', '華碩 rog gladius gladius3 gladiusiii 電競滑鼠'],
  ['ASUS ROG Spatha X', '華碩 rog spatha spathax 電競滑鼠'],
  ['ASUS ROG Spatha X 65K', '華碩 rog spatha spathax spathax65k 電競滑鼠'],
  ['MSI Versa Pro Wireless', '微星 versapro versaprow versaprowireless 無線滑鼠 電競滑鼠'],

  ['ZOWIE EC2-DW', 'BenQ 明基 zowieec2 ec2dw 人體工學滑鼠 電競滑鼠'],
  ['ZOWIE EC3-DW', 'BenQ 明基 zowieec3 ec3dw 人體工學滑鼠 電競滑鼠'],
  ['ZOWIE FK1-DW', 'BenQ 明基 zowiefk1 fk1dw 電競滑鼠'],
  ['ZOWIE FK2-DW', 'BenQ 明基 zowiefk2 fk2dw 電競滑鼠'],
  ['ZOWIE S2-DW', 'BenQ 明基 zowies2 s2dw 電競滑鼠'],
  ['ZOWIE ZA12-DW', 'BenQ 明基 zowieza12 za12dw 電競滑鼠'],
  ['ZOWIE ZA13-DW', 'BenQ 明基 zowieza13 za13dw 電競滑鼠'],
  ['ZOWIE EC1-EW', 'BenQ 明基 zowieec1 ec1ew 人體工學滑鼠 電競滑鼠'],
  ['ZOWIE EC2-EW', 'BenQ 明基 zowieec2 ec2ew 人體工學滑鼠 電競滑鼠'],
  ['ZOWIE EC3-EW', 'BenQ 明基 zowieec3 ec3ew 人體工學滑鼠 電競滑鼠'],
  ['ZOWIE U2-EW', 'BenQ 明基 zowieU2 u2ew 電競滑鼠'],
  ['ZOWIE FK2-EW', 'BenQ 明基 zowiefk2 fk2ew 電競滑鼠'],
  ['ZOWIE ZA13-EW', 'BenQ 明基 zowieza13 za13ew 電競滑鼠'],

  ['Pulsar X2 Crazylight', 'pulsarx2 x2cl x2crazylight 輕量滑鼠 電競滑鼠'],
  ['Pulsar X2 Crazylight 2', 'pulsarx2 x2cl2 x2crazylight 輕量滑鼠 電競滑鼠'],
  ['Pulsar X2 Crazylight 2 PRX', 'pulsarx2 x2cl2 x2crazylight PRX PaperRex 電競滑鼠'],
  ['Pulsar X2 Crazylight Boardzy', 'pulsarx2 x2cl x2crazylight boardzy 電競滑鼠'],
  ['Pulsar X2 Crazylight PRX', 'pulsarx2 x2cl x2crazylight PRX PaperRex 電競滑鼠'],
  ['Pulsar X2 Crazylight T1', 'pulsarx2 x2cl x2crazylight t1 電競滑鼠'],
  ['Pulsar X2 Crazylight Bruce Lee 85th', 'pulsarx2 x2cl x2crazylight 李小龍 電競滑鼠'],
  ['Pulsar X2H Crazylight', 'pulsarx2h x2hcl x2hcrazylight 電競滑鼠'],
  ['Pulsar X2N Crazylight', 'pulsarx2n x2ncl x2ncrazylight 電競滑鼠'],
  ['Pulsar X2N Crazylight 2', 'pulsarx2n x2ncl2 x2ncrazylight 電競滑鼠'],
  ['Pulsar X3 Crazylight', 'pulsarx3 x3cl x3crazylight 電競滑鼠'],
  ['Pulsar X5', 'pulsarx5 x5 電競滑鼠'],
  ['Pulsar Xlite Crazylight', 'xlite xlitecl xlitecrazylight 電競滑鼠'],
  ['Pulsar eS Xlite', 'pulsarxlite esxlite xlite 電競滑鼠'],
  ['Pulsar eS X2', 'pulsarx2 esx2 pulsarblue 電競滑鼠'],
  ['Pulsar eS FS1', 'esfs1 fs1 pulsarblue 電競滑鼠'],
  ['Pulsar TenZ', 'pulsartenz tenz 電競滑鼠'],
  ['Pulsar TenZ 2.0', 'pulsartenz tenz tenz2 電競滑鼠'],
  ['Pulsar ZywOo', 'pulsarzywoo zywoo 電競滑鼠'],
  ['Pulsar ZywOo Gen.2', 'pulsarzywoo zywoo zywoo2 電競滑鼠'],
  ['Pulsar ZywOo Gen.3', 'pulsarzywoo zywoo zywoo3 電競滑鼠'],
  ['Pulsar Feinmann F01', 'feinmann f01 散熱滑鼠 電競滑鼠'],
  ['Pulsar Feinmann F01 Noctua Edition', 'feinmann f01 noctua 貓頭鷹 散熱滑鼠 電競滑鼠'],
  ['Pulsar Susanto-X', 'susantox susanto 電競滑鼠'],
  ['Pulsar Susanto-X 2.0', 'susantox susanto susanto2 電競滑鼠'],
  ['Pulsar JV-X', 'jvx JV 電競滑鼠'],
  ['Pulsar CARPE-X', 'carpex carpe 電競滑鼠'],
  ['Pulsar Buzz-X', 'buzzx buzz 電競滑鼠'],
  ['Pulsar STA-X', 'stax sta 電競滑鼠'],

  ['SteelSeries Rival Pro', '賽睿 競爭者 rivalpro 電競滑鼠'],
  ['SteelSeries Rival Pro Mini', '賽睿 競爭者 rivalpro rivalpromini 小手 電競滑鼠'],
  ['SteelSeries Sensei Pro', '賽睿 senseipro 對稱滑鼠 電競滑鼠'],
  ['SteelSeries Sensei Pro Mini', '賽睿 senseipro senseipromini 小手 電競滑鼠'],
  ['SteelSeries Aerox 3 Gen 2 Wireless', '賽睿 aerox aerox3 aerox3gen2 電競滑鼠'],
  ['SteelSeries Aerox 5 Wireless', '賽睿 aerox aerox5 電競滑鼠'],
  ['Corsair SABRE V2 Pro 8K', '海盜船 聖劍 sabrev2 sabrev2pro 碳纖維滑鼠 電競滑鼠'],
  ['Corsair SABRE V2 Pro MG 8K', '海盜船 聖劍 sabrev2 sabrev2pro sabrev2mg 鎂合金滑鼠 電競滑鼠'],
  ['Corsair SABRE V3 Pro PureVector', '海盜船 聖劍 sabrev3 sabrev3pro purevector 電競滑鼠'],
  ['Corsair SABRE V3 Pro PureVector Ergo', '海盜船 聖劍 sabrev3 sabrev3pro purevector ergo 人體工學滑鼠'],
  ['Corsair Nightsword V2', '海盜船 nightsword nightswordv2 電競滑鼠'],
  ['Corsair M75 AIR', '海盜船 m75 m75air 輕量滑鼠 電競滑鼠'],
  ['Endgame Gear XM2w 4K V2', 'endgame xm2w xm2w4k xm2w4kv2 電競滑鼠'],
  ['Endgame Gear OP1w 4K V2', 'endgame op1w op1w4k op1w4kv2 電競滑鼠'],
  ['Endgame Gear OP1we 4K V2', 'endgame op1we op1we4k op1we4kv2 電競滑鼠'],
];

function suggestionKey(text) {
  return text
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, '');
}

const suggestionIndex = [...suggestionCatalog, ...mouseSuggestions].map(
  ([label, aliases]) => ({
    label,
    name: suggestionKey(label),
    aliases: aliases.split(/\s+/).map(suggestionKey),
    keywords: (label + ' ' + aliases)
      .normalize('NFKC')
      .toLowerCase()
      .split(/[^\p{L}\p{N}]+/u),
  }),
);

let activeSuggestion = -1;
let composingKeyword = false;
let keywordSelected = false;

function closeSuggestions() {
  suggestionList.hidden = true;
  suggestionList.replaceChildren();
  activeSuggestion = -1;
  keywordInput.setAttribute('aria-expanded', 'false');
  keywordInput.removeAttribute('aria-activedescendant');
}

function showSuggestions() {
  closeSuggestions();
  const raw = keywordInput.value.normalize('NFKC');
  const query = suggestionKey(raw);
  if (keywordSelected || (!/\p{Script=Han}/u.test(query) && query.length < 2))
    return;

  const words = raw
    .split(/[^\p{L}\p{N}]+/u)
    .map(suggestionKey)
    .filter(Boolean);
  const matches = [];

  for (const entry of suggestionIndex) {
    if (entry.name === query) continue;

    let rank;
    if (entry.name.startsWith(query)) rank = 0;
    else if (entry.aliases.some((alias) => alias.startsWith(query))) rank = 1;
    else if (entry.name.includes(query)) rank = 2;
    else if (
      words.length > 1 &&
      words.every((word) =>
        entry.keywords.some((term) =>
          /^[a-z0-9]$/u.test(word) ? term === word : term.includes(word),
        ),
      )
    )
      rank = 3;
    else continue;

    matches.push({ label: entry.label, rank });
  }

  matches.sort((a, b) => a.rank - b.rank);
  for (const [index, match] of matches.entries()) {
    const option = node('li', match.label);
    option.id = 'keyword-option-' + index;
    option.setAttribute('role', 'option');
    option.setAttribute('aria-selected', 'false');
    suggestionList.append(option);
  }

  if (suggestionList.childElementCount > 0) {
    suggestionList.hidden = false;
    keywordInput.setAttribute('aria-expanded', 'true');
  }
}

function selectSuggestion(option) {
  keywordInput.value = option.textContent;
  keywordSelected = true;
  closeSuggestions();
  keywordInput.focus();
}

keywordInput.addEventListener('input', (event) => {
  keywordSelected = false;
  if (!composingKeyword && !event.isComposing) showSuggestions();
});
keywordInput.addEventListener('compositionstart', () => {
  composingKeyword = true;
  closeSuggestions();
});
keywordInput.addEventListener('compositionend', () => {
  composingKeyword = false;
  keywordSelected = false;
  if (document.activeElement === keywordInput) showSuggestions();
});
keywordInput.addEventListener('focus', showSuggestions);
keywordInput.addEventListener('blur', closeSuggestions);

keywordInput.addEventListener('keydown', (event) => {
  if (composingKeyword || event.isComposing || event.keyCode === 229) return;

  if (event.key === 'Escape' && !suggestionList.hidden) {
    event.preventDefault();
    closeSuggestions();
    return;
  }

  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    if (suggestionList.hidden) showSuggestions();
    const options = suggestionList.children;
    if (!options.length) return;

    event.preventDefault();
    const step = event.key === 'ArrowDown' ? 1 : -1;
    options[activeSuggestion]?.setAttribute('aria-selected', 'false');
    const start = activeSuggestion === -1 && step === -1 ? 0 : activeSuggestion;
    activeSuggestion = (start + step + options.length) % options.length;
    const chosen = options[activeSuggestion];
    chosen.setAttribute('aria-selected', 'true');
    keywordInput.setAttribute('aria-activedescendant', chosen.id);
    chosen.scrollIntoView({ block: 'nearest' });
  } else if (event.key === 'Enter' && activeSuggestion >= 0) {
    event.preventDefault();
    selectSuggestion(suggestionList.children[activeSuggestion]);
  }
});

suggestionList.addEventListener('pointerdown', (event) => {
  if (event.target.closest('[role="option"]')) event.preventDefault();
});
suggestionList.addEventListener('click', (event) => {
  const option = event.target.closest('[role="option"]');
  if (option) selectSuggestion(option);
});
$('form').addEventListener('submit', closeSuggestions, true);