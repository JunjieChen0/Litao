/* 理淘（Litao）· 全栈 API 存储层（对接 FastAPI + SQLite，搜索历史存 localStorage） */
window.Store = (function(){
  var HIST_KEY = 'litao.v1.history';
  var isOfflineFile = (typeof location !== 'undefined' && location.protocol === 'file:');
  var _user = null;
  var _smtpEnabled = false;
  var _favIds = [];
  var _bootPromise = null;

  function readHist(){
    try {
      var v = localStorage.getItem(HIST_KEY);
      return v === null ? (window.DEFAULT_HISTORY || []).slice() : JSON.parse(v);
    } catch(e){ return []; }
  }
  function writeHist(arr){
    try { localStorage.setItem(HIST_KEY, JSON.stringify(arr)); } catch(e){}
  }

  function makeErr(status, data){
    var err = new Error((data && data.message) || ('请求失败 (' + status + ')'));
    err.status = status;
    err.code = (data && data.code) || 'REQUEST_ERROR';
    err.data = data || null;
    return err;
  }

  async function req(method, url, body){
    if (isOfflineFile){
      throw makeErr(0, { code:'OFFLINE_FILE', message:'当前为本地文件打开，请通过 uvicorn 后端地址访问以启用真实账号与交易功能' });
    }
    var opts = { method: method, credentials: 'same-origin', headers: {} };
    if (body instanceof FormData){
      opts.body = body;
    } else if (body !== undefined){
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    var res;
    try { res = await fetch(url, opts); }
    catch(e){ throw makeErr(0, { code:'NETWORK_ERROR', message:'网络异常，请检查网络后重试' }); }
    var data = null;
    try { data = await res.json(); } catch(e){ data = null; }
    if (!res.ok){
      throw makeErr(res.status, data);
    }
    return data;
  }

  async function bootstrap(force){
    if (isOfflineFile) return null;
    if (_bootPromise && !force) return _bootPromise;
    _bootPromise = (async function(){
      try {
        var meRes = await req('GET', '/api/me');
        _user = meRes.user || null;
        _smtpEnabled = !!meRes.smtpEnabled;
        if (_user){
          try {
            var favRes = await req('GET', '/api/favorites');
            _favIds = favRes.ids || [];
          } catch(e){ _favIds = []; }
        } else {
          _favIds = [];
        }
      } catch(e){
        _user = null;
        _favIds = [];
      }
      if (window.LT_REFRESH_BADGE){
        window.LT_REFRESH_BADGE(_user ? _user.unreadTotal : 0);
      }
      return _user;
    })();
    return _bootPromise;
  }

  function me(){
    if (_user) return _user;
    return {
      id:null, name:'未登录', avatar:'理', campus:'南京校区', notify:true,
      eduEmail:null, eduEmailMasked:null, eduVerified:false,
      postCount:0, favCount:0, orderCount:0, msgCount:0, unreadTotal:0
    };
  }
  function isLoggedIn(){ return !!_user; }
  function isEduVerified(){ return !!(_user && _user.eduVerified); }
  function smtpEnabled(){ return _smtpEnabled; }
  function unreadTotal(){ return _user ? (_user.unreadTotal || 0) : 0; }
  function isFav(id){ return _favIds.indexOf(id) >= 0; }

  async function sendRegisterCode(email){
    return req('POST', '/api/auth/send-register-code', { email: email });
  }
  async function register(payload){
    var res = await req('POST', '/api/auth/register', payload);
    _user = res.user;
    await bootstrap(true);
    return _user;
  }
  async function login(email, password){
    var res = await req('POST', '/api/auth/login', { email: email, password: password });
    _user = res.user;
    await bootstrap(true);
    return _user;
  }
  async function sendResetCode(email){
    return req('POST', '/api/auth/send-reset-code', { email: email });
  }
  async function resetPassword(payload){
    return req('POST', '/api/auth/reset-password', payload);
  }
  async function changePassword(oldPassword, newPassword){
    return req('POST', '/api/auth/change-password', { oldPassword: oldPassword, newPassword: newPassword });
  }
  async function logout(){
    await req('POST', '/api/auth/logout');
    _user = null;
    _favIds = [];
    if (window.LT_REFRESH_BADGE) window.LT_REFRESH_BADGE(0);
  }
  async function updateMe(patch){
    var res = await req('PATCH', '/api/me', patch);
    _user = res.user;
    return _user;
  }
  async function uploadAvatar(fileOrDataUrl){
    if (typeof fileOrDataUrl === 'string'){
      var res = await req('POST', '/api/upload-avatar', { dataUrl: fileOrDataUrl });
      return res.url;
    }
    var fd = new FormData();
    fd.append('file', fileOrDataUrl);
    var up = await req('POST', '/api/upload-avatar', fd);
    return up.url;
  }
  async function sendEduCode(eduEmail){
    return req('POST', '/api/auth/edu/send-code', { eduEmail: eduEmail });
  }
  async function verifyEdu(eduEmail, code){
    var res = await req('POST', '/api/auth/edu/verify', { eduEmail: eduEmail, code: code });
    _user = res.user;
    await bootstrap(true);
    return _user;
  }

  async function listItemsPage(params){
    if (isOfflineFile){
      var arr = (window.SEED_ITEMS || []).filter(function(i){ return i.status === '在售'; });
      if (params && params.cat && params.cat !== '全部') arr = arr.filter(function(i){ return i.category === params.cat; });
      if (params && params.campus && params.campus !== '全部') arr = arr.filter(function(i){ return i.seller && i.seller.campus === params.campus; });
      if (params && params.maxPrice) arr = arr.filter(function(i){ return i.price <= params.maxPrice; });
      if (params && params.q){
        var k = params.q.trim().toLowerCase();
        arr = arr.filter(function(i){ return (i.title + ' ' + i.description + ' ' + i.category).toLowerCase().indexOf(k) >= 0; });
      }
      if (params && params.sort === '价格') arr.sort(function(a,b){ return a.price - b.price; });
      return { items: arr, total: arr.length, page: 1, hasMore: false };
    }
    var qs = [];
    if (params){
      if (params.cat) qs.push('cat=' + encodeURIComponent(params.cat));
      if (params.campus) qs.push('campus=' + encodeURIComponent(params.campus));
      if (params.sort) qs.push('sort=' + encodeURIComponent(params.sort));
      if (params.maxPrice) qs.push('maxPrice=' + encodeURIComponent(params.maxPrice));
      if (params.q) qs.push('q=' + encodeURIComponent(params.q));
      if (params.page) qs.push('page=' + encodeURIComponent(params.page));
      if (params.limit) qs.push('limit=' + encodeURIComponent(params.limit));
    }
    var res = await req('GET', '/api/items' + (qs.length ? '?' + qs.join('&') : ''));
    return {
      items: res.items || [],
      total: typeof res.total === 'number' ? res.total : (res.items || []).length,
      page: res.page || 1,
      hasMore: !!res.hasMore
    };
  }

  async function listItems(params){
    var res = await listItemsPage(params);
    return res.items || [];
  }

  async function byId(id){
    if (isOfflineFile){
      return (window.SEED_ITEMS || []).filter(function(i){ return i.id === id; })[0] || (window.SEED_ITEMS || [])[0] || null;
    }
    var res = await req('GET', '/api/items/' + encodeURIComponent(id));
    return res.item;
  }
  async function myPosts(){
    var res = await req('GET', '/api/me/items');
    return res.items || [];
  }
  async function uploadImage(fileOrDataUrl){
    if (typeof fileOrDataUrl === 'string'){
      var res = await req('POST', '/api/upload', { dataUrl: fileOrDataUrl });
      return res.url;
    }
    var fd = new FormData();
    fd.append('file', fileOrDataUrl);
    var up = await req('POST', '/api/upload', fd);
    return up.url;
  }
  async function publish(data){
    var res = await req('POST', '/api/items', data);
    await bootstrap(true);
    return res.item;
  }
  async function updateItem(id, data){
    var res = await req('PATCH', '/api/items/' + encodeURIComponent(id), data);
    await bootstrap(true);
    return res.item;
  }
  async function setStatus(id, status){
    return req('PATCH', '/api/items/' + encodeURIComponent(id) + '/status', { status: status });
  }
  async function remove(id){
    var res = await req('DELETE', '/api/items/' + encodeURIComponent(id));
    await bootstrap(true);
    return res;
  }
  async function getComments(itemId){
    var res = await req('GET', '/api/items/' + encodeURIComponent(itemId) + '/comments');
    return res.comments || [];
  }
  async function addComment(itemId, text){
    var res = await req('POST', '/api/items/' + encodeURIComponent(itemId) + '/comments', { text: text });
    return res.comment;
  }
  async function getSeller(userId){
    return req('GET', '/api/users/' + encodeURIComponent(userId));
  }

  async function favItems(){
    var res = await req('GET', '/api/favorites');
    _favIds = res.ids || [];
    return res.items || [];
  }
  async function toggleFav(id){
    var res = await req('POST', '/api/favorites/' + encodeURIComponent(id) + '/toggle');
    if (res.favorited){
      if (_favIds.indexOf(id) < 0) _favIds.push(id);
    } else {
      _favIds = _favIds.filter(function(x){ return x !== id; });
    }
    if (_user) _user.favCount = res.count;
    return !!res.favorited;
  }

  async function pollUnread(){
    if (isOfflineFile || !_user) return 0;
    try {
      var res = await req('GET', '/api/unread');
      var n = typeof res.unreadTotal === 'number' ? res.unreadTotal : 0;
      _user.unreadTotal = n;
      if (window.LT_REFRESH_BADGE) window.LT_REFRESH_BADGE(n);
      return n;
    } catch(e){ return _user ? (_user.unreadTotal || 0) : 0; }
  }
  async function messages(){
    var res = await req('GET', '/api/threads');
    return res.threads || [];
  }
  async function threadById(id){
    var res = await req('GET', '/api/threads/' + encodeURIComponent(id));
    if (window.LT_REFRESH_BADGE && typeof res.unreadTotal === 'number'){
      window.LT_REFRESH_BADGE(res.unreadTotal);
    }
    return res.thread;
  }
  async function threadPoll(id, afterId){
    var url = '/api/threads/' + encodeURIComponent(id) + (afterId ? ('?afterId=' + encodeURIComponent(afterId)) : '');
    var res = await req('GET', url);
    if (window.LT_REFRESH_BADGE && typeof res.unreadTotal === 'number'){
      window.LT_REFRESH_BADGE(res.unreadTotal);
    }
    return res.thread;
  }
  async function startInquiry(itemId, text){
    var res = await req('POST', '/api/threads/inquiry', { itemId: itemId, text: text });
    return res.thread;
  }
  async function sendChat(threadId, text, imageUrl){
    var res = await req('POST', '/api/threads/' + encodeURIComponent(threadId) + '/messages', {
      text: text || '',
      imageUrl: imageUrl || ''
    });
    return res;
  }

  async function orders(){
    var res = await req('GET', '/api/orders');
    return res.orders || [];
  }
  async function createOrder(itemId, campus, meetupNote){
    var res = await req('POST', '/api/orders', { itemId: itemId, campus: campus, meetupNote: meetupNote });
    await bootstrap(true);
    return res;
  }
  async function updateOrder(orderId, action){
    var res = await req('PATCH', '/api/orders/' + encodeURIComponent(orderId), { action: action });
    await bootstrap(true);
    return res;
  }
  async function submitReview(orderId, rating, comment){
    return req('POST', '/api/orders/' + encodeURIComponent(orderId) + '/review', { rating: rating, comment: comment || '' });
  }
  async function submitReport(targetType, targetId, reason, detail){
    return req('POST', '/api/reports', { targetType: targetType, targetId: targetId, reason: reason, detail: detail || '' });
  }
  async function getBlocks(){
    var res = await req('GET', '/api/blocks');
    return res.blocks || [];
  }
  async function toggleBlock(targetId){
    return req('POST', '/api/blocks/' + encodeURIComponent(targetId) + '/toggle');
  }

  async function deleteAccount(password){
    var res = await req('POST', '/api/me/delete', { password: password });
    _user = null;
    _favIds = [];
    if (window.LT_REFRESH_BADGE) window.LT_REFRESH_BADGE(0);
    return res;
  }
  async function appVersion(){
    return req('GET', '/api/app/version');
  }
  async function adminOverview(){
    return req('GET', '/api/admin/overview');
  }
  async function adminReports(status){
    var q = status ? ('?status=' + encodeURIComponent(status)) : '';
    var res = await req('GET', '/api/admin/reports' + q);
    return res.reports || [];
  }
  async function adminHandleReport(id, action, note){
    return req('POST', '/api/admin/reports/' + encodeURIComponent(id) + '/handle', { action: action, note: note || '' });
  }
  async function adminUsers(q){
    var res = await req('GET', '/api/admin/users' + (q ? '?q=' + encodeURIComponent(q) : ''));
    return res.users || [];
  }
  async function adminBanUser(id, banned, reason){
    return req('POST', '/api/admin/users/' + encodeURIComponent(id) + '/ban', { banned: !!banned, reason: reason || '' });
  }
  async function adminItems(q, status){
    var qs = [];
    if (q) qs.push('q=' + encodeURIComponent(q));
    if (status) qs.push('status=' + encodeURIComponent(status));
    var res = await req('GET', '/api/admin/items' + (qs.length ? '?' + qs.join('&') : ''));
    return res.items || [];
  }
  async function adminTakedownItem(id, status){
    return req('POST', '/api/admin/items/' + encodeURIComponent(id) + '/takedown', { status: status });
  }
  async function adminPurgeSeed(){
    return req('POST', '/api/admin/purge-seed');
  }

  async function resetSeed(){
    var res = await req('POST', '/api/dev/reset-seed');
    await bootstrap(true);
    return res;
  }

  function history(){ return readHist(); }
  function addHistory(kw){
    if (!kw) return;
    var h = readHist().filter(function(x){ return x !== kw; });
    h.unshift(kw);
    writeHist(h.slice(0, 8));
  }
  function clearHistory(){ writeHist([]); }

  return {
    isOfflineFile: isOfflineFile,
    bootstrap: bootstrap,
    me: me,
    isLoggedIn: isLoggedIn,
    isEduVerified: isEduVerified,
    smtpEnabled: smtpEnabled,
    unreadTotal: unreadTotal,
    isFav: isFav,
    sendRegisterCode: sendRegisterCode,
    register: register,
    login: login,
    sendResetCode: sendResetCode,
    resetPassword: resetPassword,
    changePassword: changePassword,
    logout: logout,
    deleteAccount: deleteAccount,
    updateMe: updateMe,
    uploadAvatar: uploadAvatar,
    sendEduCode: sendEduCode,
    verifyEdu: verifyEdu,
    listItems: listItems,
    listItemsPage: listItemsPage,
    byId: byId,
    myPosts: myPosts,
    uploadImage: uploadImage,
    publish: publish,
    updateItem: updateItem,
    setStatus: setStatus,
    remove: remove,
    getComments: getComments,
    addComment: addComment,
    getSeller: getSeller,
    favItems: favItems,
    toggleFav: toggleFav,
    pollUnread: pollUnread,
    messages: messages,
    threadById: threadById,
    threadPoll: threadPoll,
    startInquiry: startInquiry,
    sendChat: sendChat,
    orders: orders,
    createOrder: createOrder,
    updateOrder: updateOrder,
    submitReview: submitReview,
    submitReport: submitReport,
    getBlocks: getBlocks,
    toggleBlock: toggleBlock,
    appVersion: appVersion,
    adminOverview: adminOverview,
    adminReports: adminReports,
    adminHandleReport: adminHandleReport,
    adminUsers: adminUsers,
    adminBanUser: adminBanUser,
    adminItems: adminItems,
    adminTakedownItem: adminTakedownItem,
    adminPurgeSeed: adminPurgeSeed,
    resetSeed: resetSeed,
    history: history,
    addHistory: addHistory,
    clearHistory: clearHistory
  };
})();
