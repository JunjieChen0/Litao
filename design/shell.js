/* 理淘（Litao）· 页面骨架（解析期生成，保证 11 屏 head/状态栏/Tab 完全一致）
   用法：每屏 <head> 里写 <script src="shell.js"></script>，
   并在 <body data-page="..." data-active="..."> 上标注；
   骨架会补上 favicon、tokens.css/app.css 的 <link>、状态栏、底部标签栏。 */
(function(){
  var d = document;
  var headHtml =
    '<link rel="icon" type="image/svg+xml" href="assets/njust-logo.svg">' +
    '<link rel="stylesheet" href="tokens.css">' +
    '<link rel="stylesheet" href="app.css">';
  d.write(headHtml);

  function refreshBadge(count){
    var el = d.getElementById('nav-unread');
    if (!el) return;
    var n = typeof count === 'number' ? count : (window.Store ? window.Store.unreadTotal() : 0);
    if (window.Store && window.Store.isLoggedIn && window.Store.isLoggedIn() && window.Store.me && !window.Store.me().notify){
      n = 0;
    }
    if (n > 0){
      el.textContent = n > 99 ? '99+' : String(n);
      el.style.display = 'inline-block';
    } else {
      el.textContent = '';
      el.style.display = 'none';
    }
  }
  window.LT_REFRESH_BADGE = refreshBadge;

  var isNative = !!(window.LitaoNative || /LitaoAndroidApp/i.test(navigator.userAgent));
  if (isNative) d.documentElement.classList.add('is-native-app');

  // DOMContentLoaded 后补结构：Web 端注入状态栏与横条；Android App 壳下交由真机系统栏接管
  function build(){
    var body = d.body;
    if (!body) return;
    if (!isNative){
      var isHome = body.getAttribute('data-page') === 'home';
      var sb = '<div class="statusbar'+(isHome?' on-hero':'')+'"><span class="sb-time">9:41</span>' +
        '<svg class="sb-icons" viewBox="0 0 78 14" aria-hidden="true">' +
        '<rect x="0" y="8" width="3" height="6" rx="1"/><rect x="5" y="6" width="3" height="8" rx="1"/>' +
        '<rect x="10" y="3" width="3" height="11" rx="1"/><rect x="15" y="0" width="3" height="14" rx="1"/>' +
        '<path d="M27 4.5a10 10 0 0 1 12 0M29.5 7.5a6.5 6.5 0 0 1 7 0M32.5 10.5a2.6 2.6 0 0 1 1 0" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>' +
        '<rect x="50" y="1.5" width="22" height="11" rx="3" fill="none" stroke="currentColor" stroke-width="1.2"/>' +
        '<rect x="52" y="3.5" width="16" height="7" rx="1.5"/><rect x="73" y="5" width="2" height="4" rx="1"/></svg></div>';
      body.insertAdjacentHTML('afterbegin', sb);
    }

    if (body.getAttribute('data-tabbar') === 'none') return;

    var active = body.getAttribute('data-active') || '';
    var unread = window.Store ? window.Store.unreadTotal() : 0;
    var TABS = [
      { id:'home',      label:'首页', icon:'i-home', href:'home.html' },
      { id:'category',  label:'分类', icon:'i-grid', href:'category.html' },
      { id:'publish',   label:'发布', icon:'i-plus', href:'publish.html' },
      { id:'messages',  label:'消息', icon:'i-chat', href:'messages.html' },
      { id:'profile',   label:'我的', icon:'i-user', href:'profile.html' }
    ];
    var tabs = TABS.map(function(t){
      if (t.id === 'publish')
        return '<a class="tab tab-pub" href="'+t.href+'"><span class="pub"><svg><use href="#i-plus"/></svg></span><span>发布</span></a>';
      var badge = '';
      if (t.id === 'messages'){
        badge = '<span class="tab-badge" id="nav-unread" style="display:'+(unread>0?'inline-block':'none')+'">'+(unread>99?'99+':unread)+'</span>';
      }
      return '<a class="tab'+(active===t.id?' active':'')+'" href="'+t.href+'">' +
        '<svg class="ti"><use href="#'+t.icon+'"/></svg>'+badge+'<span>'+t.label+'</span></a>';
    }).join('');
    body.insertAdjacentHTML('beforeend',
      '<nav class="tabbar" aria-label="底部导航">'+tabs+'</nav>' + (isNative ? '' : '<div class="home-indicator"></div>'));

    if (!window._LT_UNREAD_POLL){
      window._LT_UNREAD_POLL = setInterval(function(){
        if (d.visibilityState === 'visible' && window.Store && window.Store.isLoggedIn()){
          window.Store.pollUnread();
        }
      }, 15000);
      d.addEventListener('visibilitychange', function(){
        if (d.visibilityState === 'visible' && window.Store && window.Store.isLoggedIn()){
          window.Store.pollUnread();
        }
      });
    }
  }
  if (d.readyState === 'loading') d.addEventListener('DOMContentLoaded', build);
  else build();
})();
