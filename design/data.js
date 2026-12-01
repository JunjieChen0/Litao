/* 理淘（Litao）· 南理工校园二手交易平台种子数据（Demo 静态数据，字段对齐课程设计文档第 6 节） */
window.CAMPUSES = ['南京校区', '江阴校区', '盱眙基地'];

window.CATS = [
  { id:'教材', label:'教材书籍', icon:'cat-book',    bg:'linear-gradient(145deg,#F7EEFB,#ECDAF5)', fg:'#7A288A' },
  { id:'电子', label:'数码电子', icon:'cat-digital', bg:'linear-gradient(145deg,#EDF4FA,#DCE9F6)', fg:'#2B5E86' },
  { id:'生活', label:'生活日用', icon:'cat-life',    bg:'linear-gradient(145deg,#FBF3DF,#F4E3BC)', fg:'#966210' },
  { id:'服饰', label:'服饰鞋包', icon:'cat-fashion', bg:'linear-gradient(145deg,#FAECF3,#F1D6E4)', fg:'#963E6C' },
  { id:'运动', label:'运动户外', icon:'cat-sport',   bg:'linear-gradient(145deg,#EAF6EF,#D6EBDF)', fg:'#2A714E' },
  { id:'文具', label:'文具乐器', icon:'cat-pen',     bg:'linear-gradient(145deg,#EEF0FB,#DDE1F6)', fg:'#4C549A' },
  { id:'家具', label:'宿舍家具', icon:'cat-bed',     bg:'linear-gradient(145deg,#F8F0E6,#EDDDC8)', fg:'#845A2B' },
  { id:'全部', label:'全部分类', icon:'cat-all',     bg:'linear-gradient(145deg,#F5F1F8,#E9E1F0)', fg:'#5B4B6C' }
];

window.CONDITIONS = ['全新','几乎全新','九成新','八成新','七成新'];
window.TRADES = ['面交','自提','可邮寄','可小刀'];

/* 离线 SVG 兜底配色（图片加载失败或未传实拍图时自动降级展示） */
window.PH = {
  book:   { art:'ph-book',   bg:'#EFE6F4', a:'#8B529E', b:'#C9953B' },
  tablet: { art:'ph-tablet', bg:'#E2ECF2', a:'#577B94', b:'#324A5C' },
  lamp:   { art:'ph-lamp',   bg:'#F4ECD9', a:'#C99746', b:'#7A5E30' },
  box:    { art:'ph-box',    bg:'#EAE6F2', a:'#826CA3', b:'#533E73' },
  chair:  { art:'ph-chair',  bg:'#F2EAE0', a:'#A98557', b:'#6E5537' },
  bike:   { art:'ph-bike',   bg:'#E4EFEA', a:'#4E8770', b:'#2D5847' },
  cup:    { art:'ph-cup',    bg:'#F1E9D8', a:'#B0874B', b:'#6E5128' },
  shirt:  { art:'ph-shirt',  bg:'#F2E2EA', a:'#A66082', b:'#683B52' },
  ball:   { art:'ph-ball',   bg:'#E6EFE3', a:'#5E8D58', b:'#385E34' },
  pen:    { art:'ph-pen',    bg:'#E5E7F5', a:'#6A73AA', b:'#3F477A' },
  bed:    { art:'ph-bed',    bg:'#EFE8DC', a:'#9C825C', b:'#635034' }
};

/* 发布页快捷实拍图集（用于一键体验发布） */
window.PRESET_PHOTOS = [
  { src:'assets/items/001-1.jpg', label:'教材书籍', cat:'教材' },
  { src:'assets/items/002-1.jpg', label:'平板数码', cat:'电子' },
  { src:'assets/items/003-1.jpg', label:'护眼台灯', cat:'生活' },
  { src:'assets/items/004-1.jpg', label:'宿舍收纳', cat:'家具' },
  { src:'assets/items/005-1.jpg', label:'懒人沙发', cat:'家具' },
  { src:'assets/items/006-1.jpg', label:'通勤单车', cat:'运动' },
  { src:'assets/items/008-1.jpg', label:'降噪耳机', cat:'电子' },
  { src:'assets/items/009-1.jpg', label:'陶瓷水杯', cat:'生活' },
  { src:'assets/items/010-1.jpg', label:'休闲外套', cat:'服饰' },
  { src:'assets/items/012-1.jpg', label:'钢笔文具', cat:'文具' }
];

/* 商品：id 001–015；images 使用本地实拍图，ph 为 SVG 兜底；owner=me 表示「我发布的」*/
window.SEED_ITEMS = [
  { id:'001', title:'高等数学 第七版 上下册 + 课后答案', price:25, category:'教材', condition:'九成新',
    description:'几乎没怎么翻过，笔记只在第一章写了几行。考研复习用完，留给下一届学弟妹，南京校区图书馆可面交。',
    images:['assets/items/001-1.jpg','assets/items/001-2.jpg'], ph:'book', seller:{id:'u001',name:'张同学',campus:'南京校区'}, status:'在售', createTime:'2026-11-11', badge:'毕业甩卖', trade:'面交', owner:'other' },
  { id:'002', title:'iPad Air 5 64G 深空灰 + 二代 pencil', price:2280, category:'电子', condition:'几乎全新',
    description:'大一买的，上课记笔记用，贴了膜一直带壳，屏幕无划痕。电池健康 97%，附原装充电头和保护壳，江阴校区当面验机。',
    images:['assets/items/002-1.jpg','assets/items/002-2.jpg','assets/items/002-3.jpg'], ph:'tablet', seller:{id:'u002',name:'李同学',campus:'江阴校区'}, status:'在售', createTime:'2026-11-11', trade:'可小刀', owner:'other' },
  { id:'003', title:'小米台灯 1S 护眼暖光，宿舍神器', price:59, category:'生活', condition:'九成新',
    description:'断电后再没用过，暖光不刺眼，能调三档亮度。宿舍限电也能用，底座带 USB 口可以给手机充电。',
    images:['assets/items/003-1.jpg','assets/items/003-2.jpg'], ph:'lamp', seller:{id:'u003',name:'王同学',campus:'南京校区'}, status:'在售', createTime:'2026-11-10', trade:'面交', owner:'other' },
  { id:'004', title:'宿舍收纳箱 3 个一起出，搬宿舍用不上了', price:20, category:'家具', condition:'八成新',
    description:'三个叠起来刚好塞进衣柜，盖子都在。毕业清宿舍，不单卖，南京校区六号楼自提。',
    images:['assets/items/004-1.jpg','assets/items/004-2.jpg'], ph:'box', seller:{id:'u004',name:'陈同学',campus:'南京校区'}, status:'在售', createTime:'2026-11-10', badge:'打包价', trade:'自提', owner:'other' },
  { id:'005', title:'懒人沙发，可自提', price:45, category:'家具', condition:'八成新',
    description:'坐了半年，外套洗过一次没起球。体积有点大，只支持江阴校区自提，不寄快递。',
    images:['assets/items/005-1.jpg'], ph:'chair', seller:{id:'u005',name:'周同学',campus:'江阴校区'}, status:'在售', createTime:'2026-11-09', trade:'自提', owner:'other' },
  { id:'006', title:'捷安特通勤单车，链条刚换，可小刀', price:380, category:'运动', condition:'七成新',
    description:'骑了两年，上月刚换链条和刹车皮，胎还好。校内代步够用，诚心要可以小刀，不接受大砍。',
    images:['assets/items/006-1.jpg','assets/items/006-2.jpg'], ph:'bike', seller:{id:'u006',name:'赵同学',campus:'南京校区'}, status:'在售', createTime:'2026-11-09', trade:'可小刀', owner:'other' },
  { id:'007', title:'线性代数 第六版', price:18, category:'教材', condition:'八成新',
    description:'课本加一本讲义，重点章节有荧光笔标注，介意的同学慎拍。期末复习够用。',
    images:['assets/items/007-1.jpg'], ph:'book', seller:{id:'u007',name:'孙同学',campus:'南京校区'}, status:'在售', createTime:'2026-11-08', trade:'面交', owner:'other' },
  { id:'008', title:'索尼 WH-1000XM4 头戴降噪耳机', price:890, category:'电子', condition:'九成新',
    description:'降噪很强，图书馆自习神器。耳罩有点使用痕迹，功能一切正常，原装收纳盒和线都在。',
    images:['assets/items/008-1.jpg','assets/items/008-2.jpg'], ph:'tablet', seller:{id:'u008',name:'吴同学',campus:'江阴校区'}, status:'在售', createTime:'2026-11-08', trade:'可邮寄', owner:'other' },
  { id:'009', title:'陶瓷马克杯 2 个，星巴克城市系列', price:30, category:'生活', condition:'九成新',
    description:'收藏的杯子，没泡过咖啡只摆着。搬回校本部带不走，两个一起出，盱眙基地可面交或校内邮寄。',
    images:['assets/items/009-1.jpg'], ph:'cup', seller:{id:'u009',name:'郑同学',campus:'盱眙基地'}, status:'在售', createTime:'2026-11-07', trade:'可邮寄', owner:'other' },
  { id:'010', title:'优衣库牛仔外套 M 码，穿过两次', price:75, category:'服饰', condition:'几乎全新',
    description:'买大了，M 码偏宽松，水洗过一次没变形。适合春秋，南京校区可当面看货。',
    images:['assets/items/010-1.jpg','assets/items/010-2.jpg'], ph:'shirt', seller:{id:'u010',name:'钱同学',campus:'南京校区'}, status:'在售', createTime:'2026-11-07', trade:'面交', owner:'other' },
  { id:'011', title:'斯伯丁篮球', price:55, category:'运动', condition:'八成新',
    description:'打了半学期，气密性没问题，表皮有点磨。体育课和约球都够用，附带打气筒。',
    images:['assets/items/011-1.jpg'], ph:'ball', seller:{id:'u011',name:'冯同学',campus:'江阴校区'}, status:'在售', createTime:'2026-11-06', trade:'面交', owner:'other' },
  { id:'012', title:'百乐钢笔 + 一盒墨囊，考研刷题用', price:28, category:'文具', condition:'九成新',
    description:'写起来很顺，出墨稳定，附半盒墨囊。买来练字没坚持，转给需要的同学。',
    images:['assets/items/012-1.jpg'], ph:'pen', seller:{id:'u012',name:'蒋同学',campus:'南京校区'}, status:'在售', createTime:'2026-11-06', trade:'可邮寄', owner:'other' },
  { id:'013', title:'宿舍床帘 3 片 + 支撑杆，遮光款', price:35, category:'家具', condition:'九成新',
    description:'遮光效果不错，杆子可拆卸。搬宿舍换了新的，这套洗干净了，南京校区自提。',
    images:['assets/items/013-1.jpg'], ph:'bed', seller:{id:'u013',name:'韩同学',campus:'南京校区'}, status:'在售', createTime:'2026-11-05', trade:'自提', owner:'other' },
  /* —— 以下两条是「我发布的」，用于我的发布管理演示 —— */
  { id:'014', title:'考研英语真题卷', price:32, category:'教材', condition:'八成新',
    description:'自己做了一遍，答案册单独装订了，卷面有铅笔痕迹但都擦干净了。附赠一本词汇小册子。',
    images:['assets/items/014-1.jpg','assets/items/014-2.jpg'], ph:'book', seller:{id:'me',name:'我',campus:'南京校区'}, status:'在售', createTime:'2026-11-10', trade:'面交', owner:'me' },
  { id:'015', title:'罗技 M330 无线鼠标，静音款', price:40, category:'电子', condition:'九成新',
    description:'图书馆用不吵人，接收器还在。换了新鼠标所以出掉，电池还能用很久。',
    images:['assets/items/015-1.jpg'], ph:'tablet', seller:{id:'me',name:'我',campus:'南京校区'}, status:'已下架', createTime:'2026-11-04', trade:'面交', owner:'me' }
];

window.HOT_WORDS = ['考研数学','iPad','台灯','收纳箱','单车','教材','耳机','毕业甩卖'];
window.DEFAULT_HISTORY = ['高等数学','台灯','蓝牙耳机'];

window.SEED_MESSAGES = [
  { id:'m1', itemId:'001', sellerId:'u001', name:'张同学', avatar:'张', bg:'#7A288A',
    item:'高等数学 第七版 上下册 + 课后答案',
    text:'在的～ 南京校区图书馆一楼大厅都可以面交', time:'09:24', unread:2,
    logs:[
      { dir:'out', text:'同学你好，教材还在吗？可以南京校区图书馆面交吗', time:'09:20' },
      { dir:'in',  text:'在的～ 南京校区图书馆一楼大厅都可以面交', time:'09:24' }
    ] },
  { id:'m2', itemId:'002', sellerId:'u002', name:'李同学', avatar:'李', bg:'#4C5F8C',
    item:'iPad Air 5 64G 深空灰 + 二代 pencil',
    text:'壳和充电器都在的，方便的话今天下午在江阴校区看一下机器', time:'昨天', unread:0,
    logs:[
      { dir:'out', text:'你好，请问配件和原装充电器还在吗？', time:'昨天' },
      { dir:'in',  text:'壳和充电器都在的，方便的话今天下午在江阴校区看一下机器', time:'昨天' }
    ] },
  { id:'m3', itemId:'003', sellerId:'u003', name:'王同学', avatar:'王', bg:'#9A6B22',
    item:'小米台灯 1S 护眼暖光，宿舍神器',
    text:'已给你留着啦，晚上七点二食堂门口见～', time:'周一', unread:0,
    logs:[
      { dir:'out', text:'台灯能帮我留到晚上吗？晚自习下课去拿', time:'周一' },
      { dir:'in',  text:'已给你留着啦，晚上七点二食堂门口见～', time:'周一' }
    ] },
  { id:'m4', itemId:'', sellerId:'sys', system:true, name:'理淘小助手', avatar:'理', avatarImg:'assets/njust-logo.svg', bg:'#FFFFFF',
    item:'平台通知',
    text:'欢迎来到南理工理淘（Litao）！发布闲置前记得看看《校园交易小贴士》哦', time:'11-02', unread:0,
    logs:[
      { dir:'in', text:'欢迎来到南理工理淘（Litao）！本平台为课程设计 Demo，不涉及真实支付与物流，建议校内当面验货交接。', time:'11-02' }
    ] }
];
