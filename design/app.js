/* 理淘（Litao）· 共用渲染与交互（对接 FastAPI 真实业务接口）
   每屏 body 上写 data-page="home|detail|..."，DOMContentLoaded 后自动初始化。 */
(function(){
  'use strict';
  var $  = function(s, r){ return (r||document).querySelector(s); };
  var $$ = function(s, r){ return Array.prototype.slice.call((r||document).querySelectorAll(s)); };

  function esc(s){
    return String(s == null ? '' : s).replace(/[&<>"']/g, function(c){
      return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
    });
  }
  function qs(name){
    var m = new RegExp('[?&]' + name + '=([^&]*)').exec(location.search);
    return m ? decodeURIComponent(m[1]) : '';
  }
  function safeNext(fallback){
    var n = qs('next');
    if (n && /^[a-zA-Z0-9_\-\/.?=&%]+$/.test(n) && n.indexOf('//') < 0) return n;
    return fallback || 'home.html';
  }
  function currentRelUrl(){
    var file = location.pathname.split('/').pop() || 'home.html';
    return file + (location.search || '');
  }

  function isImgSrc(src){
    return typeof src === 'string' && /^(assets\/|uploads\/|data:image\/|https?:\/\/|\/|\.\/)/.test(src);
  }

  function avatarInner(ch, avatarUrl, alt){
    if (avatarUrl && isImgSrc(avatarUrl)){
      return '<img class="av-img" src="'+esc(avatarUrl)+'" alt="'+esc(alt||'头像')+'" onerror="this.remove()">';
    }
    return esc(ch || '友');
  }
  function whoAvatarHtml(ch, avatarUrl){
    if (avatarUrl && isImgSrc(avatarUrl)){
      return '<span class="who-av"><img class="av-img" src="'+esc(avatarUrl)+'" alt=""></span>';
    }
    return '<span class="who-av">'+esc(ch || '友')+'</span>';
  }

  /* —— 媒体占位（优先实拍图，失败或未传图时平滑降级到 SVG 插画）—— */
  function mediaHtml(src, fallbackKey, opts){
    opts = opts || {};
    var p = window.PH[fallbackKey] || window.PH[src] || window.PH.box;
    var isImg = isImgSrc(src);
    var cls = 'ph' + (isImg ? ' ph-img' : '') + (opts.cls ? ' ' + opts.cls : '');
    var style = '--ph-bg:'+p.bg+';--ph-a:'+p.a+';--ph-b:'+p.b+';' + (opts.style || '');
    var img = isImg
      ? '<img class="ph-photo" src="'+esc(src)+'" alt="'+esc(opts.alt || '商品图片')+'" loading="'+(opts.eager?'eager':'lazy')+'" onerror="this.parentNode.classList.add(\'ph-fallback\');this.parentNode.classList.remove(\'ph-img\')">'
      : '';
    return '<div class="'+cls+'" style="'+style+'">' +
      img +
      '<svg class="ph-art ph-fb" viewBox="0 0 64 64"><use href="#'+p.art+'"/></svg>' +
      (opts.overlay || '') +
    '</div>';
  }
  function ph(item, cls, style, overlay){
    var src = (item && item.images && item.images.length) ? item.images[0] : (item && (item.cover || item.ph));
    return mediaHtml(src, item && item.ph, { cls:cls, style:style, overlay:overlay, alt:item && item.title });
  }

  /* —— 商品卡（双列等高 Grid / 单列大图）—— */
  function card(item){
    var imgs = (item.images && item.images.length) ? item.images : [item.ph];
    var cover = imgs[0];
    var overlay =
      (item.badge ? '<span class="badge">'+esc(item.badge)+'</span>' : '') +
      (imgs.length > 1 ? '<span class="pic-count">'+imgs.length+'图</span>' : '');
    return '<a class="card" href="detail.html?id='+encodeURIComponent(item.id)+'">' +
      mediaHtml(cover, item.ph, { overlay:overlay, alt:item.title }) +
      '<div class="body"><div class="ttl">'+esc(item.title)+'</div>' +
      '<div class="row"><span class="price"><small>¥</small>'+item.price+'</span>' +
      '<span class="cond">'+esc(item.condition)+'</span></div>' +
      '<div class="who">' + whoAvatarHtml(item.seller.name.charAt(0), item.seller.avatarUrl) +
      '<span class="who-tx">'+esc(item.seller.name)+' · '+esc(item.seller.campus)+'</span></div></div></a>';
  }
  function flow(items){
    return items.length ? items.map(card).join('') : emptyState();
  }
  function emptyState(title, desc, href, btn){
    return '<div class="empty"><div class="art"><svg viewBox="0 0 64 64"><use href="#i-empty"/></svg></div>' +
      '<h3>'+esc(title||'这里还空着')+'</h3><p>'+esc(desc||'去首页逛逛，或者发布第一件闲置吧')+'</p>' +
      (href ? '<a class="btn btn-primary" href="'+href+'" style="width:auto;padding:0 24px">'+esc(btn||'去逛逛')+'</a>' : '') + '</div>';
  }
  function gateCard(title, desc, btnText, href){
    return '<div class="gate-card">' +
      '<div class="crest"><img src="assets/njust-logo.svg" alt="南理工校徽"></div>' +
      '<h3>'+esc(title)+'</h3><p>'+esc(desc)+'</p>' +
      '<a class="btn btn-primary" href="'+esc(href)+'">'+esc(btnText)+'</a></div>';
  }

  /* —— 横排卡（我的发布 / 收藏）—— */
  function rowcard(item, extra, opts){
    var showStatus = opts && opts.showStatus;
    var off = item.status !== '在售';
    var overlay = (showStatus && off) ? '<span class="sold-out">'+esc(item.status)+'</span>' : '';
    var statusCls = item.status === '在售' ? 'on' : (item.status === '已预订' ? 'warn' : 'off');
    var statusTag = showStatus
      ? '<span class="stat '+statusCls+'">'+esc(item.status)+'</span>'
      : '';
    return '<div class="rowcard">' +
      '<a href="detail.html?id='+encodeURIComponent(item.id)+'">'+ph(item,'','width:88px;height:88px;border-radius:10px', overlay)+'</a>' +
      '<div class="info"><a href="detail.html?id='+encodeURIComponent(item.id)+'"><div class="ttl">'+esc(item.title)+'</div></a>' +
      '<div class="metaline">'+statusTag+'<span class="meta">'+esc(item.condition)+' · '+esc(item.category)+'</span></div>' +
      '<span class="price"><small>¥</small>'+item.price+'</span></div>' +
      (extra || '') + '</div>';
  }

  /* —— 轻提示 —— */
  var toastTimer;
  function toast(msg){
    var t = $('#toast');
    if (!t){ t = document.createElement('div'); t.className='toast'; t.id='toast'; document.body.appendChild(t); }
    t.textContent = msg;
    requestAnimationFrame(function(){ t.classList.add('show'); });
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function(){ t.classList.remove('show'); }, 2200);
  }

  /* —— 轻量确认弹窗 —— */
  var confirmCallback = null;
  function ensureModal(){
    var mask = $('#lt-modal');
    if (mask) return mask;
    mask = document.createElement('div');
    mask.className = 'modal-mask';
    mask.id = 'lt-modal';
    mask.setAttribute('role', 'dialog');
    mask.setAttribute('aria-modal', 'true');
    mask.innerHTML =
      '<div class="modal">' +
        '<h3 id="lt-modal-title">确认操作</h3>' +
        '<p id="lt-modal-desc"></p>' +
        '<div id="lt-modal-extra"></div>' +
        '<div class="modal-acts">' +
          '<button type="button" class="btn btn-ghost" id="lt-modal-cancel">取消</button>' +
          '<button type="button" class="btn btn-primary" id="lt-modal-ok">确认</button>' +
        '</div>' +
      '</div>';
    document.body.appendChild(mask);
    function close(){ mask.classList.remove('open'); confirmCallback = null; }
    mask.addEventListener('click', function(e){ if (e.target === mask) close(); });
    $('#lt-modal-cancel', mask).addEventListener('click', close);
    $('#lt-modal-ok', mask).addEventListener('click', function(){
      var cb = confirmCallback;
      close();
      if (cb) cb(mask);
    });
    document.addEventListener('keydown', function(e){
      if (e.key === 'Escape' && mask.classList.contains('open')) close();
    });
    return mask;
  }
  function confirmDialog(opts){
    var mask = ensureModal();
    $('#lt-modal-title', mask).textContent = opts.title || '确认操作';
    $('#lt-modal-desc', mask).textContent = opts.desc || '';
    var extra = $('#lt-modal-extra', mask);
    extra.innerHTML = opts.extraHtml || '';
    var okBtn = $('#lt-modal-ok', mask);
    okBtn.textContent = opts.confirmText || '确认';
    okBtn.className = 'btn ' + (opts.danger ? 'btn-danger' : 'btn-primary');
    $('#lt-modal-cancel', mask).textContent = opts.cancelText || '取消';
    confirmCallback = opts.onConfirm || null;
    mask.classList.add('open');
    okBtn.focus();
  }

  /* —— 全屏图片灯箱 —— */
  var _lbState = { list: [], idx: 0 };
  function ensureLightbox(){
    var el = $('#lt-lightbox');
    if (el) return el;
    el = document.createElement('div');
    el.className = 'lightbox-mask';
    el.id = 'lt-lightbox';
    el.innerHTML =
      '<button type="button" class="lightbox-close" id="lb-close" aria-label="关闭大图"><svg class="ti" viewBox="0 0 24 24"><use href="#i-close"/></svg></button>' +
      '<button type="button" class="lightbox-nav prev" id="lb-prev" aria-label="上一张"><svg class="ti" viewBox="0 0 24 24"><use href="#i-back"/></svg></button>' +
      '<img class="lightbox-img" id="lb-img" alt="查看大图">' +
      '<button type="button" class="lightbox-nav next" id="lb-next" aria-label="下一张"><svg class="ti" viewBox="0 0 24 24"><use href="#i-chev"/></svg></button>' +
      '<div class="lightbox-count" id="lb-count">1 / 1</div>';
    document.body.appendChild(el);
    function close(){ el.classList.remove('open'); }
    function step(d){
      if (!_lbState.list.length) return;
      _lbState.idx = (_lbState.idx + d + _lbState.list.length) % _lbState.list.length;
      renderLb();
    }
    function renderLb(){
      $('#lb-img', el).src = _lbState.list[_lbState.idx];
      var multi = _lbState.list.length > 1;
      $('#lb-prev', el).style.display = multi ? 'grid' : 'none';
      $('#lb-next', el).style.display = multi ? 'grid' : 'none';
      $('#lb-count', el).style.display = multi ? 'block' : 'none';
      $('#lb-count', el).textContent = (_lbState.idx + 1) + ' / ' + _lbState.list.length;
    }
    el._renderLb = renderLb;
    $('#lb-close', el).addEventListener('click', close);
    el.addEventListener('click', function(e){ if (e.target === el) close(); });
    $('#lb-prev', el).addEventListener('click', function(){ step(-1); });
    $('#lb-next', el).addEventListener('click', function(){ step(1); });
    document.addEventListener('keydown', function(e){ if (e.key === 'Escape' && el.classList.contains('open')) close(); });
    return el;
  }
  function openLightbox(list, startIdx){
    var valid = (list || []).filter(isImgSrc);
    if (!valid.length) return;
    var el = ensureLightbox();
    _lbState.list = valid;
    _lbState.idx = Math.max(0, Math.min(startIdx || 0, valid.length - 1));
    el._renderLb();
    el.classList.add('open');
  }

  /* —— 举报弹窗 —— */
  function openReportDialog(targetType, targetId, label){
    if (!window.Store.isLoggedIn()){ requireLoginGate('提交举报'); return; }
    var reasons = ['虚假描述/图货不符', '疑似欺诈/私下引流', '违禁品或广告灌水', '恶意骚扰或爽约', '其他违规行为'];
    confirmDialog({
      title: '举报' + (targetType === 'user' ? '用户' : '商品'),
      desc: '正在反馈：' + (label || targetId) + '（平台核实后将依规处理）',
      extraHtml:
        '<div class="report-reasons" id="rp-reasons">' +
          reasons.map(function(r, idx){
            return '<button type="button" class="pill'+(idx===0?' on':'')+'" data-reason="'+esc(r)+'">'+esc(r)+'</button>';
          }).join('') +
        '</div>' +
        '<textarea class="textarea" id="rp-detail" style="height:78px;margin-top:10px;font-size:13px" maxlength="200" placeholder="补充说明具体情况（选填）"></textarea>',
      confirmText: '提交举报',
      danger: true,
      onConfirm: async function(mask){
        var active = $('#rp-reasons .pill.on', mask);
        var reason = active ? active.getAttribute('data-reason') : reasons[0];
        var detail = ($('#rp-detail', mask) && $('#rp-detail', mask).value.trim()) || '';
        try {
          await window.Store.submitReport(targetType, targetId, reason, detail);
          toast('已提交举报，感谢共同维护校园交易环境');
        } catch(err){ toast(err.message || '举报提交失败'); }
      }
    });
    var mask = ensureModal();
    $$('#rp-reasons .pill', mask).forEach(function(p){
      p.addEventListener('click', function(){
        $$('#rp-reasons .pill', mask).forEach(function(x){ x.classList.remove('on'); });
        p.classList.add('on');
      });
    });
  }

  /* —— App 版本检测自更新 —— */
  async function checkAppUpdate(manual){
    // 1.3.0 起 App 启动时会自行从 CNB 检查更新，这里只转发手动检查；以下逻辑供旧版 App 使用
    if (window.LitaoNative && window.LitaoNative.checkUpdate){
      if (manual) window.LitaoNative.checkUpdate();
      return;
    }
    try {
      var info = await window.Store.appVersion();
      var localCode = (window.LitaoNative && window.LitaoNative.getVersionCode) ? Number(window.LitaoNative.getVersionCode()) : 9;
      var localName = (window.LitaoNative && window.LitaoNative.getVersionName) ? window.LitaoNative.getVersionName() : '1.3.3';
      if (Number(info.versionCode || 0) > localCode){
        var mustForce = localCode < Number(info.minVersionCode || 1);
        var dlgOpts = {
          title: '发现新版本 v' + (info.versionName || ''),
          desc: '当前版本 v' + localName + '。建议更新到最新版以体验完整功能：',
          extraHtml: '<div style="margin-top:8px;padding:10px 12px;border-radius:10px;background:var(--surface-2);font-size:12px;color:var(--muted);line-height:1.6;white-space:pre-line">' + esc(info.releaseNotes || '') + '</div>',
          confirmText: info.apkAvailable === false ? '去网页查看' : '立即下载更新',
          cancelText: mustForce ? '暂不' : '稍后再说',
          onConfirm: function(){
            var target = info.downloadUrl || '/downloads/litao-njust.apk';
            if (window.LitaoNative && window.LitaoNative.openExternalUrl){
              window.LitaoNative.openExternalUrl(target);
            } else {
              window.open(target, '_blank');
            }
          }
        };
        confirmDialog(dlgOpts);
      } else if (manual){
        toast('当前已是最新版本（v' + localName + '）');
      }
    } catch(err){
      if (manual) toast('检查更新失败，请稍后再试');
    }
  }
  window._ltCheckUpdate = checkAppUpdate;

  /* —— 账号与教育邮箱门禁 —— */
  function requireLoginGate(actionName){
    confirmDialog({
      title:'请先登录理淘账号',
      desc:'登录后即可' + (actionName || '继续操作') + '（支持常用邮箱注册）。',
      confirmText:'去登录 / 注册',
      onConfirm:function(){
        location.href = 'auth.html?next=' + encodeURIComponent(currentRelUrl());
      }
    });
  }
  function showEduGateModal(actionName){
    confirmDialog({
      title:'需关联南理工教育邮箱',
      desc:'为保障校内交易安全，须关联 @njust.edu.cn 教育邮箱并完成验证后才可' + (actionName || '进行交易') + '。',
      confirmText:'去关联教育邮箱',
      onConfirm:function(){
        location.href = 'verify-edu.html?next=' + encodeURIComponent(currentRelUrl());
      }
    });
  }
  function handleActionError(err, actionName){
    if (err && (err.status === 401 || err.code === 'AUTH_REQUIRED')){
      requireLoginGate(actionName);
      return;
    }
    if (err && err.status === 403 && err.code === 'EDU_EMAIL_REQUIRED'){
      showEduGateModal(actionName);
      return;
    }
    toast((err && err.message) || '操作失败，请稍后重试');
  }

  function startCountdown(btn, seconds){
    var left = seconds || 60;
    btn.disabled = true;
    btn.textContent = left + 's 后重发';
    var timer = setInterval(function(){
      left--;
      if (left <= 0){
        clearInterval(timer);
        btn.disabled = false;
        btn.textContent = '获取验证码';
      } else {
        btn.textContent = left + 's 后重发';
      }
    }, 1000);
    return timer;
  }

  /* —— 各页初始化 —— */
  var pages = {};

  /* 登录 / 邮箱注册 / 忘记密码重置 */
  pages.auth = function(){
    var nextUrl = safeNext('home.html');
    if (window.Store.isLoggedIn()){
      location.href = nextUrl;
      return;
    }
    var tabLogin = $('#tab-login'), tabReg = $('#tab-reg');
    var loginForm = $('#login-form'), regForm = $('#reg-form'), resetForm = $('#reset-form');
    function switchMode(mode){
      var isReg = mode === 'register';
      var isReset = mode === 'reset';
      tabLogin.classList.toggle('on', !isReg && !isReset);
      tabReg.classList.toggle('on', isReg);
      loginForm.style.display = (!isReg && !isReset) ? 'block' : 'none';
      regForm.style.display = isReg ? 'block' : 'none';
      if (resetForm) resetForm.style.display = isReset ? 'block' : 'none';
    }
    tabLogin.addEventListener('click', function(){ switchMode('login'); });
    tabReg.addEventListener('click', function(){ switchMode('register'); });
    if ($('#to-reset')) $('#to-reset').addEventListener('click', function(){
      if ($('#rp-email') && $('#l-email') && $('#l-email').value) $('#rp-email').value = $('#l-email').value;
      switchMode('reset');
    });
    if ($('#back-login')) $('#back-login').addEventListener('click', function(){ switchMode('login'); });
    if (qs('mode') === 'register') switchMode('register');
    if (qs('mode') === 'reset') switchMode('reset');

    var campus = '南京校区';
    $$('#r-campus .pill').forEach(function(p){
      p.addEventListener('click', function(){
        $$('#r-campus .pill').forEach(function(x){ x.classList.remove('on'); });
        p.classList.add('on');
        campus = p.getAttribute('data-v');
      });
    });

    var sendBtn = $('#r-send'), devTip = $('#r-devtip');
    sendBtn.addEventListener('click', async function(){
      var email = ($('#r-email').value || '').trim();
      if (!email){ toast('请先输入邮箱地址'); return; }
      sendBtn.disabled = true;
      try {
        var res = await window.Store.sendRegisterCode(email);
        startCountdown(sendBtn, 60);
        if (res.devMode && res.devCode){
          devTip.style.display = 'block';
          devTip.innerHTML = '当前未填写 <code>.env</code> 发信授权码（演示验证码：<b>' + esc(res.devCode) + '</b>）；在项目根目录 <code>.env</code> 填入 QQ/163 邮箱授权码保存后即可真实验证码直达收件箱，无需重启服务。';
        } else {
          devTip.style.display = 'none';
          toast('验证码已发送至 ' + email + '，请注意查收');
        }
      } catch(err){
        sendBtn.disabled = false;
        toast(err.message || '验证码发送失败');
      }
    });

    if (resetForm){
      var rpSend = $('#rp-send'), rpTip = $('#rp-devtip');
      rpSend.addEventListener('click', async function(){
        var email = ($('#rp-email').value || '').trim();
        if (!email){ toast('请先输入注册邮箱或已绑定的校园邮箱'); return; }
        rpSend.disabled = true;
        try {
          var res = await window.Store.sendResetCode(email);
          startCountdown(rpSend, 60);
          if (res.devMode && res.devCode){
            rpTip.style.display = 'block';
            rpTip.innerHTML = '当前未配置 SMTP（演示重置验证码：<b>' + esc(res.devCode) + '</b>）。';
          } else {
            rpTip.style.display = 'none';
            toast('重置验证码已发送至 ' + email);
          }
        } catch(err){
          rpSend.disabled = false;
          toast(err.message || '发送失败');
        }
      });
      resetForm.addEventListener('submit', async function(e){
        e.preventDefault();
        var email = ($('#rp-email').value || '').trim();
        var code = ($('#rp-code').value || '').trim();
        var newPw = $('#rp-pw').value || '';
        if (!email || !code || newPw.length < 6){
          toast('请填写邮箱、验证码和至少 6 位新密码');
          return;
        }
        var btn = $('#rp-submit');
        btn.disabled = true;
        try {
          await window.Store.resetPassword({ email: email, code: code, newPassword: newPw });
          toast('密码已重置，请使用新密码登录');
          $('#l-email').value = email;
          $('#l-pw').value = '';
          switchMode('login');
        } catch(err){
          toast(err.message || '重置失败');
        } finally {
          btn.disabled = false;
        }
      });
    }

    loginForm.addEventListener('submit', async function(e){
      e.preventDefault();
      var email = ($('#l-email').value || '').trim();
      var pw = $('#l-pw').value || '';
      if (!email || !pw){ toast('请输入邮箱和密码'); return; }
      var btn = $('#l-submit');
      btn.disabled = true;
      try {
        await window.Store.login(email, pw);
        toast('登录成功');
        location.href = nextUrl;
      } catch(err){
        btn.disabled = false;
        toast(err.message || '登录失败');
      }
    });

    regForm.addEventListener('submit', async function(e){
      e.preventDefault();
      var agreeEl = $('#r-agree');
      if (agreeEl && !agreeEl.checked){
        toast('请先阅读并同意《理淘用户服务协议与隐私政策》');
        return;
      }
      var email = ($('#r-email').value || '').trim();
      var code = ($('#r-code').value || '').trim();
      var name = ($('#r-name').value || '').trim();
      var pw = $('#r-pw').value || '';
      if (!email || !code || !name || pw.length < 6){
        toast('请填写完整邮箱、验证码、昵称和至少 6 位密码');
        return;
      }
      var btn = $('#r-submit');
      btn.disabled = true;
      try {
        var u = await window.Store.register({ email:email, code:code, name:name, password:pw, campus:campus });
        if (u.eduVerified){
          toast('注册并完成南理工教育邮箱认证！');
          setTimeout(function(){ location.href = nextUrl; }, 500);
        } else {
          toast('注册成功！请继续关联 @njust.edu.cn');
          setTimeout(function(){
            location.href = 'verify-edu.html?welcome=1&next=' + encodeURIComponent(nextUrl);
          }, 500);
        }
      } catch(err){
        btn.disabled = false;
        toast(err.message || '注册失败');
      }
    });
  };

  /* 教育邮箱认证（@njust.edu.cn） */
  pages['verify-edu'] = function(){
    var wrap = $('#edu-body');
    var nextUrl = safeNext('profile.html');
    if (!window.Store.isLoggedIn()){
      wrap.innerHTML = gateCard(
        '请先登录理淘账号',
        '使用常用邮箱注册并登录后，即可在此页面关联您的 @njust.edu.cn 教育邮箱。',
        '去登录 / 注册',
        'auth.html?next=' + encodeURIComponent(currentRelUrl())
      );
      return;
    }
    var u = window.Store.me();
    if (u.eduVerified){
      wrap.innerHTML =
        '<div class="edu-done">' +
          '<span class="stat on"><img class="njust-mini" src="assets/njust-logo.svg" alt="南理工校徽">已完成教育邮箱认证</span>' +
          '<b>' + esc(u.eduEmailMasked || u.eduEmail) + '</b>' +
          '<p>您已解锁发布闲置、联系卖家及发起校内面交交易全部权限，后续也可直接使用该校园邮箱登录与找回密码。</p>' +
          '<a class="btn btn-primary" href="' + esc(nextUrl) + '">返回继续</a>' +
        '</div>';
      return;
    }

    wrap.innerHTML =
      '<form id="edu-form" class="form" novalidate>' +
        '<div class="field">' +
          '<label class="lb" for="edu-email">南理工教育邮箱 <span class="req">*</span></label>' +
          '<input class="input" id="edu-email" type="email" placeholder="例如：20231024@njust.edu.cn" autocomplete="email">' +
          '<p class="hint">仅支持以 <b>@njust.edu.cn</b> 结尾的南京理工大学官方教育邮箱，每个邮箱仅可绑定一个账号；认证后可直接用校园邮箱或原注册邮箱登录。</p>' +
        '</div>' +
        '<div class="field">' +
          '<label class="lb" for="edu-code">邮箱验证码 <span class="req">*</span></label>' +
          '<div class="code-row">' +
            '<input class="input" id="edu-code" inputmode="numeric" maxlength="6" placeholder="6 位数字验证码">' +
            '<button type="button" class="btn btn-soft code-btn" id="edu-send">获取验证码</button>' +
          '</div>' +
          '<div class="dev-code-tip" id="edu-devtip" style="display:none"></div>' +
        '</div>' +
        '<button class="btn btn-primary" type="submit" id="edu-submit">完成校园认证</button>' +
        '<a class="skip-link" href="' + esc(nextUrl) + '">暂不认证，先逛逛（仅可浏览与收藏）</a>' +
      '</form>';

    var sendBtn = $('#edu-send'), devTip = $('#edu-devtip');
    sendBtn.addEventListener('click', async function(){
      var eduEmail = ($('#edu-email').value || '').trim().toLowerCase();
      if (!/^[a-zA-Z0-9._%+-]+@njust\.edu\.cn$/.test(eduEmail)){
        toast('请输入正确的 @njust.edu.cn 南理工教育邮箱');
        return;
      }
      sendBtn.disabled = true;
      try {
        var res = await window.Store.sendEduCode(eduEmail);
        startCountdown(sendBtn, 60);
        if (res.devMode && res.devCode){
          devTip.style.display = 'block';
          devTip.innerHTML = '当前未填写 <code>.env</code> 发信授权码（演示验证码：<b>' + esc(res.devCode) + '</b>）；在项目根目录 <code>.env</code> 填入 QQ/163 邮箱授权码保存后即可真实验证码直达收件箱，无需重启服务。';
        } else {
          devTip.style.display = 'none';
          toast('验证码已发送至 ' + eduEmail);
        }
      } catch(err){
        sendBtn.disabled = false;
        toast(err.message || '发送失败');
      }
    });

    $('#edu-form').addEventListener('submit', async function(e){
      e.preventDefault();
      var eduEmail = ($('#edu-email').value || '').trim().toLowerCase();
      var code = ($('#edu-code').value || '').trim();
      if (!/^[a-zA-Z0-9._%+-]+@njust\.edu\.cn$/.test(eduEmail)){
        toast('仅支持 @njust.edu.cn 教育邮箱');
        return;
      }
      if (!/^\d{6}$/.test(code)){
        toast('请输入 6 位数字验证码');
        return;
      }
      var btn = $('#edu-submit');
      btn.disabled = true;
      try {
        await window.Store.verifyEdu(eduEmail, code);
        toast('南理工教育邮箱认证成功！');
        setTimeout(function(){ location.href = nextUrl; }, 500);
      } catch(err){
        btn.disabled = false;
        toast(err.message || '认证失败');
      }
    });
  };

  /* 首页：校徽首屏 + 未认证横幅 + 分类宫格 + 校区快筛 + 服务端分页流 */
  pages.home = async function(){
    var campusEl = $('#campus-label');
    if (campusEl) campusEl.textContent = window.Store.me().campus;

    var banner = $('#home-edu-banner');
    if (banner){
      if (window.Store.isLoggedIn() && !window.Store.isEduVerified()){
        banner.innerHTML =
          '<a class="edu-banner" href="verify-edu.html?next=home.html">' +
            '<div><b>尚未关联 @njust.edu.cn 教育邮箱</b><span>当前仅可浏览收藏，认证后解锁发布与交易</span></div>' +
            '<span class="go">去认证</span>' +
          '</a>';
      } else {
        banner.innerHTML = '';
      }
    }

    var cats = $('#cats');
    if (cats){
      cats.innerHTML = window.CATS.map(function(c){
        return '<a class="cat" href="category.html?cat='+encodeURIComponent(c.id)+'">' +
          '<span class="bubble" style="background:'+c.bg+';color:'+c.fg+'"><svg><use href="#'+c.icon+'"/></svg></span>' +
          '<span class="lbl">'+esc(c.label)+'</span></a>';
      }).join('');
    }
    var flowEl = $('#flow'), moreWrap = $('#home-loadmore'), moreBtn = $('#home-more-btn');
    var campus = '全部', page = 1, total = 0, hasMore = false, loading = false;
    var items = [];

    function render(){
      flowEl.innerHTML = items.length ? flow(items) : emptyState('该校区暂无在售闲置', '切换其他校区或发布第一件闲置吧', 'publish.html', '去发布');
      if ($('#count')) $('#count').textContent = total;
      if (moreWrap) moreWrap.style.display = hasMore ? 'flex' : 'none';
      var end = $('#endnote');
      if (end) end.textContent = hasMore ? '— 上拉或点击加载更多（已显示 '+items.length+' / '+total+' 件）—' : '— 没有更多了 · 共 '+total+' 件 —';
    }

    async function loadPage(nextPage, reset){
      if (loading) return;
      loading = true;
      if (moreBtn) moreBtn.disabled = true;
      try {
        var res = await window.Store.listItemsPage({ campus: campus, page: nextPage, limit: 8 });
        page = res.page;
        total = res.total;
        hasMore = res.hasMore;
        items = reset ? res.items : items.concat(res.items);
        render();
      } finally {
        loading = false;
        if (moreBtn) moreBtn.disabled = false;
      }
    }

    $$('#home-campus-chips .chip').forEach(function(ch){
      ch.addEventListener('click', function(){
        $$('#home-campus-chips .chip').forEach(function(x){ x.classList.remove('on'); });
        ch.classList.add('on');
        campus = ch.getAttribute('data-campus') || '全部';
        loadPage(1, true);
      });
    });

    if (flowEl){
      await loadPage(1, true);
      if (moreBtn) moreBtn.addEventListener('click', function(){ if (hasMore) loadPage(page + 1, false); });
      window.addEventListener('scroll', function(){
        if (hasMore && !loading && window.innerHeight + window.scrollY >= document.body.offsetHeight - 140){
          loadPage(page + 1, false);
        }
      }, {passive:true});
      var startY = null;
      document.addEventListener('touchstart', function(e){ if (window.scrollY === 0) startY = e.touches[0].clientY; }, {passive:true});
      document.addEventListener('touchend', function(e){
        if (startY !== null){
          var dy = e.changedTouches[0].clientY - startY;
          if (dy > 64){
            loadPage(1, true).then(function(){ toast('已刷新最新闲置'); });
          }
          startY = null;
        }
      }, {passive:true});
      var rfBtn = $('#refresh-btn');
      if (rfBtn) rfBtn.addEventListener('click', function(){
        loadPage(1, true).then(function(){ toast('已刷新最新闲置'); });
      });
    }
    if (window.LitaoNative && typeof sessionStorage !== 'undefined' && sessionStorage.getItem('litao.upd.checked') !== '1'){
      sessionStorage.setItem('litao.upd.checked', '1');
      if (window._ltCheckUpdate) window._ltCheckUpdate(false);
    }
  };

  /* 分类页：分类 + 校区 + 价格 + 排序 + 服务端分页 */
  pages.category = async function(){
    var wrap = $('#results'), moreWrap = $('#cat-loadmore'), moreBtn = $('#cat-more-btn');
    if (!wrap) return;

    function syncChips(groupSel, attr, targetVal, fallbackVal){
      var chips = $$(groupSel + ' .chip');
      chips.forEach(function(x){ x.classList.remove('on'); });
      var matched = chips.filter(function(x){ return x.getAttribute(attr) === String(targetVal); })[0];
      if (!matched && fallbackVal !== undefined){
        matched = chips.filter(function(x){ return x.getAttribute(attr) === String(fallbackVal); })[0];
      }
      if (!matched) matched = chips[0];
      if (matched) matched.classList.add('on');
      return matched ? matched.getAttribute(attr) : targetVal;
    }

    var cat = syncChips('#catchips', 'data-cat', qs('cat') || '全部', '全部');
    var campus = syncChips('#campuschips', 'data-campus', qs('campus') || '全部', '全部');
    var sort = syncChips('#sortchips', 'data-sort', qs('sort') || '综合', '综合');
    var maxPrice = parseInt(syncChips('#pricechips', 'data-price', qs('price') || '0', '0'), 10) || 0;
    var page = 1, hasMore = false, items = [];

    function updateUrl(){
      try {
        var params = [];
        if (cat && cat !== '全部') params.push('cat=' + encodeURIComponent(cat));
        if (campus && campus !== '全部') params.push('campus=' + encodeURIComponent(campus));
        if (sort && sort !== '综合') params.push('sort=' + encodeURIComponent(sort));
        if (maxPrice) params.push('price=' + encodeURIComponent(maxPrice));
        var next = location.pathname + (params.length ? '?' + params.join('&') : '');
        history.replaceState(null, '', next);
      } catch(e){}
    }
    async function loadCatPage(nextPage, reset){
      var res = await window.Store.listItemsPage({ cat:cat, campus:campus, sort:sort, maxPrice:maxPrice, page:nextPage, limit:12 });
      page = res.page;
      hasMore = res.hasMore;
      items = reset ? res.items : items.concat(res.items);
      wrap.innerHTML = items.length ? flow(items)
        : emptyState('暂无符合条件的闲置', '试试放宽价格区间或切换其他校区/分类吧', 'category.html', '查看全部');
      $('#rescount').textContent = res.total;
      if (moreWrap) moreWrap.style.display = hasMore ? 'flex' : 'none';
    }

    $$('#catchips .chip').forEach(function(ch){
      ch.addEventListener('click', function(e){
        e.preventDefault();
        cat = syncChips('#catchips', 'data-cat', ch.getAttribute('data-cat'));
        updateUrl(); loadCatPage(1, true);
      });
    });
    $$('#campuschips .chip').forEach(function(ch){
      ch.addEventListener('click', function(e){
        e.preventDefault();
        campus = syncChips('#campuschips', 'data-campus', ch.getAttribute('data-campus'));
        updateUrl(); loadCatPage(1, true);
      });
    });
    $$('#sortchips .chip').forEach(function(ch){
      ch.addEventListener('click', function(e){
        e.preventDefault();
        sort = syncChips('#sortchips', 'data-sort', ch.getAttribute('data-sort'));
        updateUrl(); loadCatPage(1, true);
      });
    });
    $$('#pricechips .chip').forEach(function(ch){
      ch.addEventListener('click', function(e){
        e.preventDefault();
        maxPrice = parseInt(syncChips('#pricechips', 'data-price', ch.getAttribute('data-price')), 10) || 0;
        updateUrl(); loadCatPage(1, true);
      });
    });
    if (moreBtn) moreBtn.addEventListener('click', function(){ if (hasMore) loadCatPage(page + 1, false); });
    await loadCatPage(1, true);
  };

  /* 搜索页：关键词 / 历史 / 热搜 / 结果 */
  pages.search = async function(){
    var input = $('#kw'), result = $('#result'), hist = $('#history');
    var kw = qs('kw') || '';
    if (input) input.value = kw;
    function renderHistory(){
      if (!hist) return;
      var h = window.Store.history();
      hist.innerHTML = h.length ? h.map(function(x){
        return '<a class="chip" href="search.html?kw='+encodeURIComponent(x)+'">'+esc(x)+'</a>';
      }).join('') + '<a class="chip" href="#" id="clearhist">清空</a>' : '<span style="font-size:14px;color:var(--muted)">暂无搜索历史</span>';
      var c = $('#clearhist');
      if (c) c.addEventListener('click', function(e){ e.preventDefault(); window.Store.clearHistory(); renderHistory(); toast('已清空搜索历史'); });
    }
    async function doSearch(fromSubmit){
      var k = (input && input.value.trim()) || '';
      if (fromSubmit && !k){ toast('请输入搜索关键词'); }
      if (k){
        window.Store.addHistory(k);
        renderHistory();
      }
      var arr = await window.Store.listItems(k ? { q:k } : {});
      $('#rescount').textContent = arr.length;
      $('#reshead').textContent = k ? '「'+k+'」的搜索结果' : '全部商品';
      result.innerHTML = k
        ? (arr.length ? flow(arr) : emptyState('没找到相关闲置','换个关键词试试，比如「教材」「台灯」「iPad」','home.html','回首页'))
        : flow(arr);
    }
    renderHistory();
    if ($('#hot')) $('#hot').innerHTML = window.HOT_WORDS.map(function(w){
      return '<a class="chip" href="search.html?kw='+encodeURIComponent(w)+'">'+esc(w)+'</a>';
    }).join('');
    var go = $('#go');
    if (go) go.addEventListener('click', function(e){ e.preventDefault(); doSearch(true); });
    if (input) input.addEventListener('keydown', function(e){ if (e.key === 'Enter'){ e.preventDefault(); doSearch(true); } });
    await doSearch(false);
  };

  /* 详情页：真实多图轮播 + 校徽认证 + 收藏 + 联系卖家 + 发起交易（受教育邮箱门禁保护） */
  pages.detail = async function(){
    var id = qs('id') || '001';
    var item = null;
    try {
      item = await window.Store.byId(id);
    } catch(err){
      $('#detail').innerHTML = emptyState('商品不存在', err.message || '可能已被卖家删除', 'home.html', '回首页');
      return;
    }
    if (!item) return;

    var root = $('#detail');
    var slides = (item.images && item.images.length) ? item.images : [item.ph || 'box'];
    var multi = slides.length > 1;
    var off = item.status !== '在售';
    var statusCls = item.status === '在售' ? 'on' : (item.status === '已预订' ? 'warn' : 'off');
    var soldOverlay = off ? '<span class="sold-out">'+esc(item.status)+'</span>' : '';

    var thumbStrip = multi
      ? '<div class="gthumbs" id="gthumbs">' + slides.map(function(s, i){
          return '<button type="button" class="gthumb'+(i===0?' on':'')+'" data-idx="'+i+'" aria-label="查看第'+(i+1)+'张">' +
            mediaHtml(s, item.ph, { alt: item.title + ' 缩略图 ' + (i+1) }) +
          '</button>';
        }).join('') + '</div>'
      : '';

    var eduBadge = item.seller.eduVerified
      ? '<span class="stat on"><img class="njust-mini" src="assets/njust-logo.svg" alt="南理工校徽">已认证</span>'
      : '<span class="stat warn">未认证</span>';
    var sellerCredit = (item.seller.soldCount || 0) + ' 笔成交' +
      (item.seller.ratingAvg ? (' · ★ ' + item.seller.ratingAvg + ' (' + (item.seller.reviewCount || 0) + ')') : '');

    root.innerHTML =
      '<div class="gallery" id="gallery">' +
        '<div id="gstage" style="cursor:zoom-in">'+mediaHtml(slides[0], item.ph, { style:'height:330px', overlay:soldOverlay, alt:item.title, eager:true })+'</div>' +
        (multi ? '<button type="button" class="gnav prev" id="gprev" aria-label="上一张"><svg class="ti-sm" viewBox="0 0 24 24"><use href="#i-back"/></svg></button>' +
                 '<button type="button" class="gnav next" id="gnext" aria-label="下一张"><svg class="ti-sm" viewBox="0 0 24 24"><use href="#i-chev"/></svg></button>' +
                 '<div class="dots" id="gdots">'+slides.map(function(_,i){ return '<button type="button" class="dot '+(i===0?'on':'')+'" data-idx="'+i+'" aria-label="第'+(i+1)+'张"></button>'; }).join('')+'</div>' : '') +
        '<span class="gcount" id="gcount">1 / '+slides.length+'</span>' +
      '</div>' +
      thumbStrip +
      '<div class="dbody"><div class="dhead"><span class="price"><small>¥</small>'+item.price+'</span>' +
        '<span class="stat '+statusCls+'">'+esc(item.status)+'</span></div>' +
        '<h1 class="dtitle">'+esc(item.title)+'</h1>' +
        '<div class="detail-meta-bar"><span>浏览 '+(item.views || 0)+'</span><span>·</span><span>想要 '+(item.favCount || 0)+'</span><span>·</span><span>'+esc(item.seller.campus)+'</span></div>' +
        '<div class="dtags"><span class="cond">'+esc(item.condition)+'</span><span class="cond">'+esc(item.category)+'</span>' +
          '<span class="cond">'+esc(item.trade||'面交')+'</span></div>' +
        '<div class="dsec"><h2>商品描述</h2><p>'+esc(item.description)+'</p></div>' +
        '<div class="dsec"><h2>交易信息</h2><div class="kv"><span>发布时间</span><b>'+esc(item.createTime)+'</b></div>' +
          '<div class="kv"><span>交易方式</span><b>'+esc(item.trade||'面交')+'</b></div>' +
          '<div class="kv"><span>所属校区</span><b>'+esc(item.seller.campus)+'</b></div></div>' +
        '<a class="sellerbox" href="seller.html?id='+encodeURIComponent(item.seller.id)+'">' +
          '<span class="avatar md">'+avatarInner(item.seller.name.charAt(0), item.seller.avatarUrl, item.seller.name)+'</span>' +
          '<div class="sinfo"><b>'+esc(item.seller.name)+'</b><small>'+esc(item.seller.campus)+' · '+esc(sellerCredit)+'</small></div>' +
          eduBadge + '</a>' +
        '<div class="dsec"><h2>校内问答留言</h2><div id="item-comments"><p style="font-size:13px;color:var(--muted)">正在加载留言…</p></div>' +
          '<form class="comment-form" id="comment-form">' +
            '<input class="input" id="comment-input" maxlength="200" placeholder="问问成色、配件或约看货时间…">' +
            '<button type="submit" class="btn btn-soft">留言</button>' +
          '</form></div>' +
        '<div class="dsec"><h2>交易安全提示</h2><p>理淘（Litao）强制要求完成 @njust.edu.cn 教育邮箱认证后方可联系卖家与发起交易；请校内当面验货交接，切勿脱离平台私下转账。</p></div>' +
      '</div>';

    var curSlide = 0;
    $('#gstage').addEventListener('click', function(){
      var imgSlides = slides.filter(isImgSrc);
      if (!imgSlides.length) return;
      var sIdx = imgSlides.indexOf(slides[curSlide]);
      openLightbox(imgSlides, sIdx >= 0 ? sIdx : 0);
    });

    if (multi){
      var idx = 0;
      var stage = $('#gstage'), countEl = $('#gcount');
      function showSlide(n){
        idx = (n + slides.length) % slides.length;
        curSlide = idx;
        stage.innerHTML = mediaHtml(slides[idx], item.ph, { style:'height:330px', overlay:soldOverlay, alt:item.title, eager:true });
        countEl.textContent = (idx + 1) + ' / ' + slides.length;
        $$('#gdots .dot').forEach(function(d, i){ d.classList.toggle('on', i === idx); });
        $$('#gthumbs .gthumb').forEach(function(t, i){ t.classList.toggle('on', i === idx); });
      }
      $('#gprev').addEventListener('click', function(e){ e.stopPropagation(); showSlide(idx - 1); });
      $('#gnext').addEventListener('click', function(e){ e.stopPropagation(); showSlide(idx + 1); });
      $$('#gdots .dot').forEach(function(d){
        d.addEventListener('click', function(e){ e.stopPropagation(); showSlide(parseInt(d.getAttribute('data-idx'), 10) || 0); });
      });
      $$('#gthumbs .gthumb').forEach(function(t){
        t.addEventListener('click', function(){ showSlide(parseInt(t.getAttribute('data-idx'), 10) || 0); });
      });
      var gal = $('#gallery'), sx = null, sy = null;
      gal.addEventListener('touchstart', function(e){ sx = e.touches[0].clientX; sy = e.touches[0].clientY; }, {passive:true});
      gal.addEventListener('touchend', function(e){
        if (sx === null) return;
        var dx = e.changedTouches[0].clientX - sx;
        var dy = e.changedTouches[0].clientY - sy;
        if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy)){ showSlide(dx < 0 ? idx + 1 : idx - 1); }
        sx = null; sy = null;
      }, {passive:true});
    }

    var shareBtn = $('#detail-share'), reportBtn = $('#detail-report');
    if (shareBtn){
      shareBtn.addEventListener('click', function(){
        var shareUrl = location.href;
        if (navigator.clipboard && navigator.clipboard.writeText){
          navigator.clipboard.writeText(shareUrl).then(function(){ toast('商品链接已复制，快分享给同学吧'); }).catch(function(){ toast('链接：' + shareUrl); });
        } else {
          toast('链接：' + shareUrl);
        }
      });
    }
    if (reportBtn){
      reportBtn.addEventListener('click', function(){ openReportDialog('item', item.id, item.title); });
    }

    async function loadComments(){
      var box = $('#item-comments');
      if (!box) return;
      try {
        var list = await window.Store.getComments(item.id);
        box.innerHTML = list.length ? '<div class="comment-list">' + list.map(function(c){
          return '<div class="comment-item">' +
            '<div class="comment-head">' +
              '<span class="avatar sm" style="width:26px;height:26px;font-size:12px">'+avatarInner(c.avatar, c.avatarUrl, c.name)+'</span>' +
              '<b>'+esc(c.name)+'</b>' +
              (c.isSeller ? '<span class="tag-seller">卖家</span>' : '') +
              '<span class="time">'+esc(c.campus)+' · '+esc(c.time)+'</span>' +
            '</div>' +
            '<div class="comment-txt">'+esc(c.text)+'</div>' +
          '</div>';
        }).join('') + '</div>' : '<p style="font-size:13px;color:var(--muted)">暂无同学留言，来问第一句吧～</p>';
      } catch(e){ box.innerHTML = ''; }
    }
    loadComments();
    var cForm = $('#comment-form');
    if (cForm){
      cForm.addEventListener('submit', async function(e){
        e.preventDefault();
        if (!window.Store.isLoggedIn()){ requireLoginGate('发表商品留言'); return; }
        if (!window.Store.isEduVerified()){ showEduGateModal('发表商品留言'); return; }
        var inp = $('#comment-input');
        var v = (inp.value || '').trim();
        if (!v){ toast('请输入留言内容'); return; }
        try {
          await window.Store.addComment(item.id, v);
          inp.value = '';
          toast('留言已发送');
          await loadComments();
        } catch(err){
          handleActionError(err, '发表商品留言');
        }
      });
    }

    var fav = $('#fav');
    function renderFav(){
      var on = window.Store.isFav(item.id);
      fav.classList.toggle('on', on);
      fav.querySelector('span').textContent = on ? '已收藏' : '收藏';
    }
    if (fav){
      renderFav();
      fav.addEventListener('click', async function(e){
        e.preventDefault();
        try {
          var on = await window.Store.toggleFav(item.id);
          renderFav();
          toast(on ? '已加入我的收藏' : '已取消收藏');
        } catch(err){
          handleActionError(err, '收藏商品');
        }
      });
    }

    var contact = $('#contact'), tradeBtn = $('#tradebtn');
    if (item.owner === 'me'){
      if (contact) contact.style.display = 'none';
      if (tradeBtn){
        tradeBtn.textContent = '管理我的商品';
        tradeBtn.addEventListener('click', function(){ location.href = 'my-posts.html'; });
      }
      return;
    }

    if (contact){
      contact.addEventListener('click', async function(){
        if (contact.disabled) return;
        contact.disabled = true;
        try {
          var th = await window.Store.startInquiry(item.id);
          location.href = 'chat.html?tid=' + encodeURIComponent(th.id);
        } catch(err){
          contact.disabled = false;
          handleActionError(err, '联系卖家');
        }
      });
    }

    if (tradeBtn){
      if (off){
        tradeBtn.textContent = item.status;
        tradeBtn.disabled = true;
      } else {
        tradeBtn.addEventListener('click', function(){
          if (!window.Store.isLoggedIn()){ requireLoginGate('发起交易'); return; }
          if (!window.Store.isEduVerified()){ showEduGateModal('发起交易'); return; }
          var defaultCampus = item.seller.campus || window.Store.me().campus || '南京校区';
          confirmDialog({
            title:'预约校内面交交易',
            desc:'确认以 ¥' + item.price + ' 预约购买「' + item.title + '」？发起后商品将锁定为已预订。',
            extraHtml:'<div style="margin-top:10px"><input class="input" id="lt-meetup-note" style="height:42px;font-size:14px" value="'+esc(defaultCampus)+'图书馆门口面交" maxlength="80" placeholder="填写期望面交地点与时间"></div>',
            confirmText:'确认发起交易',
            onConfirm:async function(mask){
              var noteEl = $('#lt-meetup-note', mask);
              var note = noteEl ? noteEl.value.trim() : '';
              try {
                await window.Store.createOrder(item.id, defaultCampus, note);
                toast('已发起交易预约，请前往「我的交易」查看');
                setTimeout(function(){ location.href = 'orders.html'; }, 600);
              } catch(err){
                // 断网时服务器可能已收到请求，不能直接说下单失败
                if (err.code === 'NETWORK_ERROR') toast('网络异常，请先到「我的交易」确认是否已下单');
                else handleActionError(err, '发起交易');
              }
            }
          });
        });
      }
    }
  };

  /* 卖家 / 个人公开主页 */
  pages.seller = async function(){
    var root = $('#seller-root');
    var uid = qs('id') || (window.Store.isLoggedIn() ? window.Store.me().id : '');
    if (!uid){
      root.innerHTML = emptyState('未找到该用户', '请先登录或从商品详情点击卖家进入主页', 'home.html', '回首页');
      return;
    }
    var data = null;
    try {
      data = await window.Store.getSeller(uid);
    } catch(err){
      root.innerHTML = emptyState('用户不存在', err.message || '该同学主页暂不可访问', 'home.html', '回首页');
      return;
    }
    var u = data.user, items = data.items || [], reviews = data.reviews || [];
    if ($('#seller-nav-title')) $('#seller-nav-title').textContent = u.isSelf ? '我的公开主页' : (u.name + '的主页');
    var repBtn = $('#seller-report-btn');
    if (repBtn && !u.isSelf && u.id !== 'sys'){
      repBtn.style.display = 'grid';
      repBtn.addEventListener('click', function(){ openReportDialog('user', u.id, u.name); });
    }

    function render(){
      var badge = u.eduVerified
        ? '<span class="auth-tag"><img class="njust-mini" src="assets/njust-logo.svg" alt="">南理工已认证</span>'
        : '<span class="auth-tag warn">未认证校园邮箱</span>';
      var acts = !u.isSelf && u.id !== 'sys'
        ? '<div class="sh-acts">' +
            '<button type="button" class="btn btn-ghost" id="sh-block" style="background:rgba(255,255,255,.16);border-color:rgba(255,255,255,.35);color:#fff">' +
              (u.isBlocked ? '已拉黑 · 点击解除' : '拉黑该用户') + '</button>' +
            '<button type="button" class="btn btn-ghost" id="sh-report" style="background:rgba(255,255,255,.16);border-color:rgba(255,255,255,.35);color:#fff">举报</button>' +
          '</div>'
        : '';

      root.innerHTML =
        '<section class="seller-hero">' +
          '<div class="sh-top">' +
            '<span class="avatar lg">'+avatarInner(u.avatar, u.avatarUrl, u.name)+'</span>' +
            '<div class="sh-info"><h2>'+esc(u.name)+' '+badge+'</h2>' +
            '<p>'+esc(u.campus)+(u.bio ? ' · ' + esc(u.bio) : ' · 南京理工大学校园交易同学')+'</p></div>' +
          '</div>' +
          '<div class="sh-stats">' +
            '<div><b>'+u.activeCount+'</b><small>在售闲置</small></div>' +
            '<div><b>'+u.soldCount+'</b><small>历史成交</small></div>' +
            '<div><b>'+(u.ratingAvg !== null ? ('★ ' + u.ratingAvg) : '暂无')+'</b><small>'+u.reviewCount+' 条评价</small></div>' +
          '</div>' +
          acts +
        '</section>' +
        '<div class="sh-sec">TA 的在售闲置 ('+items.length+')</div>' +
        '<div class="flow">'+(items.length ? items.map(card).join('') : emptyState('暂无在售商品', 'TA 目前没有挂出的在售闲置'))+'</div>' +
        '<div class="sh-sec">收到的评价 ('+reviews.length+')</div>' +
        (reviews.length ? reviews.map(function(rv){
          var stars = '★★★★★'.slice(0, rv.rating) + '☆☆☆☆☆'.slice(0, 5 - rv.rating);
          return '<div class="review-card">' +
            '<div class="review-head">' +
              '<span class="avatar sm">'+avatarInner(rv.reviewerAvatar, rv.reviewerAvatarUrl, rv.reviewerName)+'</span>' +
              '<div class="rv-meta"><b>'+esc(rv.reviewerName)+'</b><small>'+esc(rv.time)+'</small></div>' +
              '<span class="review-stars">'+stars+'</span>' +
            '</div>' +
            (rv.comment ? '<div class="review-body">'+esc(rv.comment)+'</div>' : '') +
            '<a class="review-item-ref" href="detail.html?id='+encodeURIComponent(rv.itemId)+'">商品：'+esc(rv.itemTitle)+'</a>' +
          '</div>';
        }).join('') : '<div style="padding:12px 20px 24px;font-size:13px;color:var(--muted)">暂未收到评价</div>');

      var blk = $('#sh-block');
      if (blk){
        blk.addEventListener('click', async function(){
          if (!window.Store.isLoggedIn()){ requireLoginGate('管理黑名单'); return; }
          try {
            var r = await window.Store.toggleBlock(u.id);
            u.isBlocked = !!r.blocked;
            toast(u.isBlocked ? '已拉黑，将不再展示 TA 的商品与消息' : '已解除拉黑');
            render();
          } catch(err){ toast(err.message || '操作失败'); }
        });
      }
      var rp = $('#sh-report');
      if (rp) rp.addEventListener('click', function(){ openReportDialog('user', u.id, u.name); });
    }
    render();
  };

  /* 发布与编辑页：登录 + 南理工教育邮箱门禁 + 实拍上传 + ?edit=<id> 回填编辑 */
  pages.publish = async function(){
    var form = $('#pubform');
    if (!window.Store.isLoggedIn()){
      form.outerHTML = gateCard(
        '登录后即可发布闲置',
        '请先使用邮箱登录或注册理淘账号，并关联南理工 @njust.edu.cn 教育邮箱。',
        '去登录 / 注册',
        'auth.html?next=' + encodeURIComponent(currentRelUrl())
      );
      return;
    }
    if (!window.Store.isEduVerified()){
      form.outerHTML = gateCard(
        '关联南理工教育邮箱后可发布',
        '您已登录账号（' + window.Store.me().emailMasked + '），完成 @njust.edu.cn 教育邮箱认证即可发布闲置商品。',
        '去关联教育邮箱',
        'verify-edu.html?next=' + encodeURIComponent(currentRelUrl())
      );
      return;
    }

    var editId = qs('edit');
    var editingItem = null;
    if (editId){
      try {
        editingItem = await window.Store.byId(editId);
        if (!editingItem || editingItem.owner !== 'me'){
          toast('无权编辑该商品或商品不存在');
          editId = '';
          editingItem = null;
        }
      } catch(e){
        editId = '';
        editingItem = null;
      }
    }

    var CAT_ART = { '教材':'book', '电子':'tablet', '生活':'lamp', '家具':'bed',
      '服饰':'shirt', '运动':'bike', '文具':'pen', '其他':'box' };
    var presets = window.PRESET_PHOTOS || [];
    var picked = editingItem && editingItem.images && editingItem.images.length
      ? editingItem.images.slice(0, 6)
      : [presets.length ? presets[0].src : 'book'];
    var userTouched = !!editingItem;
    var strip = $('#selected-strip'), thumbs = $('#thumbs'), thumbCount = $('#thumbcount');

    function renderAll(){
      if (thumbCount) thumbCount.textContent = picked.length;
      if (strip){
        var chips = picked.map(function(src, idx){
          return '<div class="selchip">' +
            mediaHtml(src, 'box', { alt: '已选图片 ' + (idx+1) }) +
            '<span class="upnum">'+(idx===0?'封面':(idx+1))+'</span>' +
            '<button type="button" class="del" data-del-idx="'+idx+'" aria-label="移除第'+(idx+1)+'张">' +
              '<svg viewBox="0 0 24 24"><use href="#i-close"/></svg>' +
            '</button></div>';
        }).join('');
        var uploadBtn = picked.length < 6
          ? '<label class="upbox" aria-label="上传本地实拍图">' +
              '<svg viewBox="0 0 24 24"><use href="#i-camera"/></svg>' +
              '<span>上传实拍</span>' +
              '<input type="file" id="file-upload" accept="image/*" multiple>' +
            '</label>'
          : '';
        strip.innerHTML = uploadBtn + chips;
        var fileInput = $('#file-upload');
        if (fileInput) fileInput.addEventListener('change', handleFiles);
        $$('[data-del-idx]', strip).forEach(function(btn){
          btn.addEventListener('click', function(){
            if (picked.length <= 1){ toast('至少保留 1 张商品图片'); return; }
            var i = parseInt(btn.getAttribute('data-del-idx'), 10);
            userTouched = true;
            picked.splice(i, 1);
            renderAll();
          });
        });
      }
      if (thumbs){
        thumbs.innerHTML = presets.map(function(p){
          var idx = picked.indexOf(p.src);
          var selected = idx >= 0;
          var badge = selected ? '<span class="upnum">'+(idx===0?'封面':(idx+1))+'</span>' : '';
          return '<button type="button" class="upthumb'+(selected?' selected':'')+'" data-src="'+esc(p.src)+'" aria-pressed="'+selected+'">' +
            mediaHtml(p.src, CAT_ART[p.cat] || 'box', { alt: p.label }) +
            badge +
            '<span class="uplbl">'+esc(p.label)+'</span>' +
          '</button>';
        }).join('');
        $$('#thumbs .upthumb').forEach(function(el){
          el.addEventListener('click', function(){
            userTouched = true;
            var src = el.getAttribute('data-src');
            var idx = picked.indexOf(src);
            if (idx >= 0){
              if (picked.length <= 1){ toast('至少保留 1 张商品图片'); return; }
              picked.splice(idx, 1);
            } else {
              if (picked.length >= 6){ toast('最多选择 6 张图片'); return; }
              picked.push(src);
            }
            renderAll();
          });
        });
      }
    }

    async function handleFiles(e){
      var files = Array.prototype.slice.call(e.target.files || []);
      if (!files.length) return;
      userTouched = true;
      var remain = 6 - picked.length;
      if (remain <= 0){ toast('最多选择 6 张图片'); return; }
      toast('正在上传实拍图…');
      for (var i = 0; i < Math.min(remain, files.length); i++){
        try {
          var url = await window.Store.uploadImage(files[i]);
          if (url && picked.length < 6) picked.push(url);
        } catch(err){
          handleActionError(err, '上传图片');
          break;
        }
      }
      renderAll();
    }

    renderAll();

    var price = $('#f-price'), title = $('#f-title'), desc = $('#f-desc');
    var condition = editingItem ? editingItem.condition : '九成新';
    var category = editingItem ? editingItem.category : '教材';
    var trade = editingItem ? editingItem.trade : '面交';
    function selectPill(sel, val){
      $$(sel + ' .pill').forEach(function(x){
        x.classList.toggle('on', x.getAttribute('data-v') === val);
      });
    }
    if (editingItem){
      if ($('#pub-heading')) $('#pub-heading').textContent = '编辑闲置';
      if ($('#pub-submit')) $('#pub-submit').textContent = '保存修改';
      document.title = '编辑闲置 · 理淘';
      title.value = editingItem.title;
      price.value = editingItem.price;
      desc.value = editingItem.description;
      selectPill('#category', category);
      selectPill('#condition', condition);
      selectPill('#trade', trade);
    }

    function bindPills(sel, cb){
      $$(sel + ' .pill').forEach(function(el){
        el.addEventListener('click', function(e){
          e.preventDefault();
          $$(sel + ' .pill').forEach(function(x){ x.classList.remove('on'); });
          el.classList.add('on'); cb(el.getAttribute('data-v'));
        });
      });
    }
    bindPills('#condition', function(v){ condition = v; });
    bindPills('#category',  function(v){
      category = v;
      if (!userTouched){
        var m = presets.filter(function(p){ return p.cat === v; })[0];
        if (m){ picked = [m.src]; renderAll(); }
      }
    });
    bindPills('#trade', function(v){ trade = v; });

    form.addEventListener('submit', async function(e){
      e.preventDefault();
      var ok = true;
      [title, price, desc].forEach(function(el){ el.classList.remove('err'); });
      if (!title.value.trim()){ title.classList.add('err'); ok = false; }
      var pv = Number(price.value);
      if (price.value === '' || isNaN(pv) || pv < 0 || pv > 99999){ price.classList.add('err'); ok = false; }
      if (!desc.value.trim()){ desc.classList.add('err'); ok = false; }
      if (!ok){ toast('请填写合法的标题、价格（0-99999）和描述'); return; }
      try {
        var payload = {
          title:title.value.trim(), price:pv,
          category:category, condition:condition, description:desc.value.trim(),
          trade:trade, images:picked.slice(), ph:CAT_ART[category] || 'box'
        };
        var item = editingItem
          ? await window.Store.updateItem(editingItem.id, payload)
          : await window.Store.publish(payload);
        toast(editingItem ? '修改已保存！' : '发布成功！已出现在首页');
        setTimeout(function(){ location.href = 'detail.html?id='+encodeURIComponent(item.id); }, 600);
      } catch(err){
        handleActionError(err, editingItem ? '修改商品' : '发布商品');
      }
    });
  };

  /* 我的发布 */
  pages.myposts = async function(){
    var wrap = $('#myposts');
    if (!window.Store.isLoggedIn()){
      wrap.innerHTML = gateCard('登录后管理我的发布', '登录并关联南理工教育邮箱后，即可发布和管理闲置。', '去登录', 'auth.html?next=my-posts.html');
      return;
    }
    async function render(){
      var arr = await window.Store.myPosts();
      $('#postcount').textContent = arr.length;
      wrap.innerHTML = arr.length ? arr.map(function(i){
        var canToggle = i.status === '在售' || i.status === '已下架';
        var extra = (i.adminTakedown ? '<p style="flex:1 1 100%;margin:0;font-size:13px;color:var(--danger)">已被管理员下架，不能自行上架</p>' : '') +
          '<div class="manage">' +
          (canToggle ? '<a class="btn btn-sm btn-soft" href="publish.html?edit='+encodeURIComponent(i.id)+'">编辑</a>' : '') +
          (canToggle && !i.adminTakedown ? '<button type="button" class="btn btn-sm '+(i.status==='在售'?'btn-ghost':'btn-soft')+'" data-toggle="'+esc(i.id)+'" data-cur="'+esc(i.status)+'">'+(i.status==='在售'?'下架':'上架')+'</button>' : '') +
          '<button type="button" class="btn btn-sm btn-danger" data-del="'+esc(i.id)+'">删除</button></div>';
        return rowcard(i, extra, { showStatus:true });
      }).join('') : emptyState('还没发布过闲置','点底部中间的「+」，把第一件闲置挂上来吧','publish.html','去发布');
      $$('[data-toggle]', wrap).forEach(function(b){
        b.addEventListener('click', async function(){
          var id = b.getAttribute('data-toggle');
          var next = b.getAttribute('data-cur') === '在售' ? '已下架' : '在售';
          try {
            await window.Store.setStatus(id, next);
            await render();
            toast(next === '在售' ? '已重新上架' : '已下架，首页不再显示');
          } catch(err){
            handleActionError(err, '管理商品状态');
          }
        });
      });
      $$('[data-del]', wrap).forEach(function(b){
        b.addEventListener('click', function(){
          var id = b.getAttribute('data-del');
          confirmDialog({
            title:'删除这件闲置？',
            desc:'删除后将无法恢复，也会同步从收藏夹移除。',
            confirmText:'确认删除',
            danger:true,
            onConfirm:async function(){
              try {
                await window.Store.remove(id);
                await render();
                toast('已删除');
              } catch(err){ toast(err.message || '删除失败'); }
            }
          });
        });
      });
    }
    await render();
  };

  /* 我的收藏 */
  pages.favorites = async function(){
    var wrap = $('#favlist');
    if (!window.Store.isLoggedIn()){
      wrap.innerHTML = gateCard('登录后查看收藏', '使用邮箱登录理淘账号，即可同步保存你心动的商品。', '去登录', 'auth.html?next=favorites.html');
      return;
    }
    async function render(){
      var arr = await window.Store.favItems();
      $('#favcount').textContent = arr.length;
      wrap.innerHTML = arr.length ? arr.map(function(i){
        var extra = '<div class="manage"><button type="button" class="btn btn-sm btn-ghost" data-unfav="'+esc(i.id)+'">取消收藏</button></div>';
        return rowcard(i, extra, { showStatus:true });
      }).join('')
        : emptyState('收藏夹还是空的','在商品详情点「收藏」，喜欢的闲置就存到这里','home.html','去逛逛');
      $$('[data-unfav]', wrap).forEach(function(b){
        b.addEventListener('click', async function(){
          await window.Store.toggleFav(b.getAttribute('data-unfav'));
          await render();
          toast('已取消收藏');
        });
      });
    }
    await render();
  };

  /* 我的交易 */
  pages.orders = async function(){
    var wrap = $('#orderlist');
    if (!window.Store.isLoggedIn()){
      wrap.innerHTML = gateCard('登录后查看我的交易', '关联南理工教育邮箱后，即可在详情页发起面交预约并追踪订单。', '去登录', 'auth.html?next=orders.html');
      return;
    }
    async function render(){
      var arr = await window.Store.orders();
      $('#ordercount').textContent = arr.length;
      wrap.innerHTML = arr.length ? arr.map(function(o){
        var stCls = o.status === '已完成' ? 'on' : (o.status === '待面交' ? 'warn' : 'off');
        var roleLbl = o.role === 'buyer' ? '我买到的 · 卖家 ' : '我卖出的 · 买家 ';
        var acts = '';
        if (o.status === '待面交'){
          acts = '<div class="order-acts">' +
            '<button type="button" class="btn btn-sm btn-ghost" data-oact="cancel" data-oid="'+esc(o.id)+'">取消交易</button>' +
            (o.role === 'buyer'
              ? '<button type="button" class="btn btn-sm btn-primary" data-oact="complete" data-oid="'+esc(o.id)+'">确认已验货成交</button>'
              : '<span class="stat warn" style="height:36px">等待买家验货确认</span>') +
          '</div>';
        } else if (o.status === '已完成'){
          acts = '<div class="order-acts">' +
            (o.myReviewed
              ? '<span class="stat on">已评价 ★'+o.myRating+'</span>'
              : '<button type="button" class="btn btn-sm btn-soft" data-rev-oid="'+esc(o.id)+'" data-rev-name="'+esc(o.partnerName)+'">去评价</button>') +
          '</div>';
        }
        return '<div class="order-card">' +
          '<div class="order-head"><span>'+esc(roleLbl + o.partnerName)+' · '+esc(o.campus)+'</span><span class="stat '+stCls+'">'+esc(o.status)+'</span></div>' +
          '<a class="order-body" href="detail.html?id='+encodeURIComponent(o.itemId)+'">' +
            mediaHtml(o.cover, o.ph, { alt:o.title }) +
            '<div class="order-info"><div class="ttl">'+esc(o.title)+'</div>' +
            '<div class="meta">'+esc(o.meetupNote)+'</div>' +
            '<span class="price" style="font-size:16px;margin-top:4px;display:inline-block"><small>¥</small>'+o.price+'</span></div>' +
          '</a>' + acts + '</div>';
      }).join('')
        : emptyState('还没有交易预约','去商品详情点击「发起交易」，即可预约校内当面验货','home.html','去逛逛');

      $$('[data-oact]', wrap).forEach(function(btn){
        btn.addEventListener('click', function(){
          var oid = btn.getAttribute('data-oid');
          var act = btn.getAttribute('data-oact');
          var isDone = act === 'complete';
          confirmDialog({
            title: isDone ? '确认已当面验货成交？' : '取消此次交易预约？',
            desc: isDone ? '确认后交易单将标记为「已完成」，商品自动变为「已售出」。' : '取消后商品将恢复「在售」状态，其他同学可继续购买。',
            confirmText: isDone ? '确认成交' : '确认取消',
            danger: !isDone,
            onConfirm:async function(){
              try {
                await window.Store.updateOrder(oid, act);
                await render();
                toast(isDone ? '恭喜成交！' : '已取消交易');
              } catch(err){
                handleActionError(err, '处理交易订单');
              }
            }
          });
        });
      });

      $$('[data-rev-oid]', wrap).forEach(function(btn){
        btn.addEventListener('click', function(){
          var oid = btn.getAttribute('data-rev-oid');
          var pname = btn.getAttribute('data-rev-name');
          var rating = 5;
          confirmDialog({
            title: '评价本次交易 · ' + pname,
            desc: '真实校园互评将计入对方信用主页。',
            extraHtml:
              '<div class="star-picker" id="rv-stars">' +
                [1,2,3,4,5].map(function(n){ return '<button type="button" class="star-btn on" data-star="'+n+'">★</button>'; }).join('') +
              '</div>' +
              '<textarea class="textarea" id="rv-comment" style="height:78px;font-size:13px" maxlength="160" placeholder="说说面交准时度、成色符合情况…（选填）"></textarea>',
            confirmText: '提交评价',
            onConfirm: async function(mask){
              var comment = ($('#rv-comment', mask) && $('#rv-comment', mask).value.trim()) || '';
              try {
                await window.Store.submitReview(oid, rating, comment);
                toast('评价成功，感谢反馈！');
                await render();
              } catch(err){
                handleActionError(err, '提交交易评价');
              }
            }
          });
          var mask = ensureModal();
          $$('#rv-stars .star-btn', mask).forEach(function(sbtn){
            sbtn.addEventListener('click', function(){
              rating = parseInt(sbtn.getAttribute('data-star'), 10) || 5;
              $$('#rv-stars .star-btn', mask).forEach(function(x){
                x.classList.toggle('on', (parseInt(x.getAttribute('data-star'), 10) || 0) <= rating);
              });
            });
          });
        });
      });
    }
    await render();
  };

  /* 消息列表（5s 实时轮询） */
  pages.messages = async function(){
    var wrap = $('#msglist');
    if (!window.Store.isLoggedIn()){
      wrap.outerHTML = gateCard('登录后查看校内消息', '使用邮箱登录后即可接收系统通知与同学咨询；关联教育邮箱后可主动联系卖家。', '去登录 / 注册', 'auth.html?next=messages.html');
      return;
    }
    async function loadThreads(){
      var arr = await window.Store.messages();
      wrap.innerHTML = arr.length ? arr.map(function(m){
        var av = m.avatarImg
          ? '<span class="avatar md avatar-crest"><img src="'+esc(m.avatarImg)+'" alt="'+esc(m.name)+'"></span>'
          : '<span class="avatar md" style="background:'+esc(m.bg)+';color:#fff">'+avatarInner(m.avatar, m.partnerAvatarUrl, m.name)+'</span>';
        var thumb = m.linkedItem
          ? '<span class="msg-thumb">'+ph(m.linkedItem,'','width:100%;height:100%')+'</span>'
          : '';
        return '<a class="listrow" href="chat.html?tid='+encodeURIComponent(m.id)+'">' +
          av +
          '<span class="tx"><b>'+esc(m.name)+ (m.unread?' <span class="unread">'+m.unread+'</span>':'') +'</b>' +
          '<small>'+esc(m.text)+'</small></span>' +
          thumb +
          '<span class="tail">'+esc(m.time)+'<svg class="chev" viewBox="0 0 24 24"><use href="#i-chev"/></svg></span></a>';
      }).join('') : emptyState('还没有消息','去商品详情点「联系卖家」，就能发起一条咨询','home.html','去逛逛');
      if (window.Store.pollUnread) window.Store.pollUnread();
    }
    await loadThreads();
    setInterval(function(){ if (document.visibilityState === 'visible') loadThreads(); }, 5000);
    document.addEventListener('visibilitychange', function(){ if (document.visibilityState === 'visible') loadThreads(); });
  };

  /* 聊天页（2.5s 增量实时轮询 + 发图片 + 拉黑/举报菜单） */
  pages.chat = async function(){
    if (!window.Store.isLoggedIn()){
      $('#chatlog').innerHTML = gateCard('请先登录后查看对话', '登录后即可查看历史会话与发送消息。', '去登录', 'auth.html?next=' + encodeURIComponent(currentRelUrl()));
      return;
    }
    var tid = qs('tid');
    var thread = null;
    try {
      if (!tid){
        var all = await window.Store.messages();
        tid = all.length ? all[0].id : '';
      }
      if (tid) thread = await window.Store.threadById(tid);
    } catch(err){
      thread = null;
    }
    if (!thread){
      $('#chatname').textContent = '理淘消息';
      $('#chatlog').innerHTML = emptyState('暂无会话', '去首页挑一件心仪的闲置联系卖家吧', 'home.html', '去逛逛');
      return;
    }

    $('#chatname').textContent = thread.name;
    var linkedItem = thread.linkedItem;
    var itemLink = $('#chatitemlink');
    if (itemLink){
      if (linkedItem){
        itemLink.setAttribute('href', 'detail.html?id=' + encodeURIComponent(linkedItem.id));
      } else {
        itemLink.style.display = 'none';
      }
    }
    var moreBtn = $('#chat-more');
    if (moreBtn && !thread.system && thread.partnerId){
      moreBtn.style.display = 'grid';
      moreBtn.addEventListener('click', function(){
        confirmDialog({
          title: '会话对象 · ' + thread.name,
          desc: '可查看对方校内主页或进行安全管控。',
          extraHtml:
            '<div style="display:flex;flex-direction:column;gap:8px;margin-top:10px">' +
              '<a class="btn btn-soft" href="seller.html?id='+encodeURIComponent(thread.partnerId)+'">查看 TA 的校园主页</a>' +
              '<button type="button" class="btn btn-ghost" id="cm-block">'+(thread.partnerBlocked?'解除拉黑':'拉黑对方（不再接收消息）')+'</button>' +
              '<button type="button" class="btn btn-danger" id="cm-report">举报该用户</button>' +
            '</div>',
          confirmText: '关闭',
          cancelText: '返回'
        });
        var mask = ensureModal();
        $('#cm-block', mask).addEventListener('click', async function(){
          mask.classList.remove('open');
          try {
            var r = await window.Store.toggleBlock(thread.partnerId);
            thread.partnerBlocked = !!r.blocked;
            toast(thread.partnerBlocked ? '已拉黑对方' : '已解除拉黑');
          } catch(err){ toast(err.message || '操作失败'); }
        });
        $('#cm-report', mask).addEventListener('click', function(){
          mask.classList.remove('open');
          openReportDialog('user', thread.partnerId, thread.name);
        });
      });
    }

    var cardEl = $('#chatitemcard');
    if (cardEl){
      if (linkedItem){
        cardEl.innerHTML =
          '<a class="chat-item-card" href="detail.html?id='+encodeURIComponent(linkedItem.id)+'">' +
            ph(linkedItem,'','width:46px;height:46px;border-radius:8px') +
            '<div class="cinfo"><div class="cttl">'+esc(linkedItem.title)+'</div>' +
            '<div class="cprice">¥'+linkedItem.price+' · '+esc(linkedItem.seller.campus)+'</div></div>' +
            '<span class="cbtn">看商品</span>' +
          '</a>';
      } else if (thread.system){
        cardEl.innerHTML =
          '<div class="chat-item-card">' +
            '<span class="avatar sm avatar-crest"><img src="assets/njust-logo.svg" alt="南理工校徽"></span>' +
            '<div class="cinfo"><div class="cttl">南京理工大学 · 理淘官方服务通知</div>' +
            '<div class="meta" style="font-size:12px;color:var(--muted)">需关联 @njust.edu.cn 教育邮箱方可参与交易</div></div>' +
          '</div>';
      }
    }

    var log = $('#chatlog');
    var logsCache = [];
    var lastId = thread.lastId || 0;

    function mergeLogs(incoming){
      var seen = Object.create(null);
      var out = [];
      logsCache.concat(incoming || []).forEach(function(m){
        if (!m) return;
        var key = m.id ? ('id:' + m.id) : ('tmp:' + out.length + ':' + (m.text || '') + ':' + (m.imageUrl || ''));
        if (seen[key]) return;
        seen[key] = true;
        out.push(m);
        if (m.id && m.id > lastId) lastId = m.id;
      });
      out.sort(function(a, b){ return (a.id || 0) - (b.id || 0); });
      logsCache = out;
    }
    mergeLogs(thread.logs || []);

    function bubbleHtml(l){
      var inner = '';
      if (l.imageUrl && isImgSrc(l.imageUrl)){
        inner += '<img class="bubble-img" src="'+esc(l.imageUrl)+'" alt="聊天图片">';
      }
      if (l.text){
        inner += '<span>'+esc(l.text)+'</span>';
      }
      return '<div class="bubble '+(l.dir==='out'?'out':'in')+'">'+inner+'</div>';
    }
    function bindBubbleClicks(){
      $$('.bubble-img', log).forEach(function(img){
        img.addEventListener('click', function(){ openLightbox([img.getAttribute('src')], 0); });
      });
    }

    var input = $('#chatinput'), send = $('#chatsend'), imgInput = $('#chat-img-input');
    var sending = false, polling = false;
    var QUICK_PHRASES = ['你好，请问还在吗？', '可以小刀一点吗？', '方便校内面交吗？'];

    function renderLogs(logs, scroll){
      if (logs && logs !== logsCache){
        logsCache = [];
        mergeLogs(logs);
      }
      if (!logsCache.length && !thread.system){
        log.innerHTML =
          '<div class="chatmeta">已连接卖家，直接输入消息或轻点下方快捷语沟通</div>' +
          '<div class="chat-quick">' +
            QUICK_PHRASES.map(function(q){ return '<button type="button" data-quick="'+esc(q)+'">'+esc(q)+'</button>'; }).join('') +
          '</div>';
        $$('[data-quick]', log).forEach(function(b){
          b.addEventListener('click', function(){ sendText(b.getAttribute('data-quick')); });
        });
      } else {
        log.innerHTML = logsCache.map(bubbleHtml).join('');
        bindBubbleClicks();
      }
      if (scroll !== false) log.scrollTop = log.scrollHeight;
    }
    renderLogs(logsCache, true);

    async function sendText(v){
      var text = (v || '').trim();
      if (!text || sending) return;
      if (!window.Store.isEduVerified()){ showEduGateModal('发送交易消息'); return; }
      sending = true;
      send.disabled = true;
      try {
        var res = await window.Store.sendChat(thread.id, text, '');
        if (input.value.trim() === text) input.value = '';
        if (res.lastId && res.lastId > lastId) lastId = res.lastId;
        renderLogs(res.logs || [], true);
      } catch(err){
        handleActionError(err, '发送交易消息');
      } finally {
        sending = false;
        send.disabled = false;
      }
    }
    function sendMsg(){ return sendText(input.value); }
    if (imgInput){
      imgInput.addEventListener('change', async function(e){
        var file = e.target.files && e.target.files[0];
        e.target.value = '';
        if (!file) return;
        if (!window.Store.isEduVerified()){ showEduGateModal('发送聊天图片'); return; }
        toast('正在发送图片…');
        try {
          var url = await window.Store.uploadImage(file);
          var res = await window.Store.sendChat(thread.id, '', url);
          if (res.lastId && res.lastId > lastId) lastId = res.lastId;
          renderLogs(res.logs || [], true);
        } catch(err){
          handleActionError(err, '发送图片消息');
        }
      });
    }
    send.addEventListener('click', sendMsg);
    input.addEventListener('keydown', function(e){ if (e.key==='Enter'){ e.preventDefault(); sendMsg(); } });

    async function pollChat(){
      if (document.visibilityState !== 'visible' || polling || sending) return;
      polling = true;
      try {
        var polled = await window.Store.threadPoll(thread.id, lastId);
        var fresh = polled.logs || [];
        if (fresh.length){
          var before = logsCache.length;
          mergeLogs(fresh);
          if (polled.lastId && polled.lastId > lastId) lastId = polled.lastId;
          if (logsCache.length > before) renderLogs(logsCache, true);
        }
      } catch(e){}
      finally {
        polling = false;
      }
    }
    setInterval(pollChat, 2500);
    document.addEventListener('visibilitychange', pollChat);
  };

  /* 我的 */
  pages.profile = function(){
    var logged = window.Store.isLoggedIn();
    var u = window.Store.me();
    $('#me-avatar').innerHTML = avatarInner(u.avatar, u.avatarUrl, u.name);
    $('#me-name').textContent = u.name;
    var tag = $('#me-auth-tag'), tagTxt = $('#me-auth-txt'), act = $('#campus-action');
    var eduSub = $('#me-edu-sub'), eduPill = $('#me-edu-pill');
    var sellerRow = $('#me-seller-link'), creditSub = $('#me-credit-sub');

    if (!logged){
      tag.className = 'auth-tag warn';
      tagTxt.textContent = '未登录';
      $('#me-campus').textContent = '使用常用邮箱注册，关联南理工邮箱即可交易';
      act.innerHTML = '<a class="campus-verify-btn" href="auth.html?next=profile.html">立即登录 / 邮箱注册</a>';
      eduSub.textContent = '登录后可关联 @njust.edu.cn 教育邮箱';
      eduPill.className = 'stat off'; eduPill.textContent = '未登录';
      if (sellerRow) sellerRow.style.display = 'none';
    } else if (!u.eduVerified){
      tag.className = 'auth-tag warn';
      tagTxt.textContent = '未认证教育邮箱';
      $('#me-campus').textContent = u.campus + ' · ' + (u.bio || u.emailMasked || '');
      act.innerHTML = '<a class="campus-verify-btn" href="verify-edu.html?next=profile.html">关联 @njust.edu.cn 解锁发布与交易 →</a>';
      eduSub.textContent = '尚未绑定南理工教育邮箱，当前仅支持浏览收藏';
      eduPill.className = 'stat warn'; eduPill.textContent = '去认证';
    } else {
      tag.className = 'auth-tag';
      tagTxt.textContent = '校内已认证';
      $('#me-campus').textContent = u.campus + ' · ' + (u.bio || u.eduEmailMasked || '');
      act.innerHTML = '';
      eduSub.textContent = '已绑定 ' + (u.eduEmailMasked || '@njust.edu.cn') + ' · 可直接用于登录';
      eduPill.className = 'stat on'; eduPill.textContent = '已认证';
    }
    if (logged && sellerRow){
      sellerRow.style.display = 'flex';
      sellerRow.setAttribute('href', 'seller.html?id=' + encodeURIComponent(u.id));
      if (creditSub){
        creditSub.textContent = (u.soldCount || 0) + ' 笔成交 · ' +
          (u.ratingAvg ? ('★ ' + u.ratingAvg + ' (' + u.reviewCount + '条评价)') : '暂无交易评价');
      }
    }

    $('#postcount').textContent = u.postCount || 0;
    $('#favcount').textContent = u.favCount || 0;
    if ($('#ordercount')) $('#ordercount').textContent = u.orderCount || 0;
    $('#msgcount').textContent = u.msgCount || 0;

    // 点头像直接换：选完图片即上传并保存
    var avEdit = $('#me-avatar-edit'), avFile = $('#me-avatar-file');
    $('#me-avatar-cam').style.display = logged ? 'grid' : 'none';
    avEdit.addEventListener('click', function(e){
      if (logged) return;
      e.preventDefault();
      location.href = 'auth.html?next=profile.html';
    });
    avFile.addEventListener('change', async function(){
      var f = avFile.files && avFile.files[0];
      if (!f) return;
      avEdit.classList.add('busy');
      toast('正在上传头像…');
      try {
        var url = await window.Store.uploadAvatar(f);
        u = await window.Store.updateMe({ avatarUrl: url });
        $('#me-avatar').innerHTML = avatarInner(u.avatar, u.avatarUrl, u.name);
        toast('头像已更新');
      } catch(err){ toast(err.message || '头像上传失败'); }
      finally {
        avFile.value = '';
        avEdit.classList.remove('busy');
      }
    });
  };

  /* 设置 */
  pages.settings = function(){
    var campusWrap = $('#campus-pills'), campusCur = $('#campus-cur'), notifyBtn = $('#notify-switch');
    var emailEl = $('#set-email'), loginLink = $('#set-login-link');
    var eduDesc = $('#set-edu-desc'), eduBadge = $('#set-edu-badge');
    var adminRow = $('#set-admin-row'), profRow = $('#set-profile-edit'), bioPrev = $('#set-bio-preview');
    var pwRow = $('#set-pw-row'), blocksRow = $('#set-blocks-row');
    var updateRow = $('#set-update-row'), verDesc = $('#set-version-desc'), delRow = $('#set-del-account');
    var logoutWrap = $('#logout-wrap'), logoutBtn = $('#logout-btn');
    var resetBtn = $('#reset'), extraWrap = $('#extra-tools-wrap');
    var aboutVer = $('#about-version'), aboutTitle = $('#about-version-title');

    var localVerName = (window.LitaoNative && window.LitaoNative.getVersionName) ? window.LitaoNative.getVersionName() : '1.3.3';
    if (verDesc) verDesc.textContent = '当前版本 v' + localVerName;
    if (aboutTitle) aboutTitle.textContent = '理淘 Litao · v' + localVerName;

    if (aboutVer && window.LitaoNative && window.LitaoNative.openServerConfig){
      var tapCount = 0, tapTimer = null;
      aboutVer.addEventListener('click', function(){
        tapCount++;
        clearTimeout(tapTimer);
        tapTimer = setTimeout(function(){ tapCount = 0; }, 3000);
        if (tapCount >= 5){
          tapCount = 0;
          window.LitaoNative.openServerConfig();
        }
      });
    }

    function render(){
      var logged = window.Store.isLoggedIn();
      var u = window.Store.me();
      if (emailEl) emailEl.textContent = logged ? (u.name + ' · ' + (u.emailMasked || u.email)) : '尚未登录理淘账号';
      if (loginLink){
        loginLink.textContent = logged ? '查看主页' : '去登录';
        loginLink.href = logged ? ('seller.html?id=' + encodeURIComponent(u.id)) : 'auth.html?next=settings.html';
      }
      if (adminRow) adminRow.style.display = (logged && u.isAdmin) ? 'flex' : 'none';
      if (profRow) profRow.style.display = logged ? 'flex' : 'none';
      if (pwRow) pwRow.style.display = logged ? 'flex' : 'none';
      if (blocksRow) blocksRow.style.display = logged ? 'flex' : 'none';
      if (delRow) delRow.style.display = logged ? 'flex' : 'none';
      if (bioPrev && logged){
        bioPrev.textContent = (u.avatarUrl ? '已设置头像 · ' : '默认文字头像 · ') + (u.bio || '未填写个人简介');
      }
      if (eduDesc && eduBadge){
        if (!logged){
          eduDesc.textContent = '请先登录账号再关联 @njust.edu.cn';
          eduBadge.className = 'stat off'; eduBadge.textContent = '未登录';
        } else if (u.eduVerified){
          eduDesc.textContent = '已认证：' + (u.eduEmailMasked || u.eduEmail) + '（可直接用于登录）';
          eduBadge.className = 'stat on'; eduBadge.textContent = '已认证';
        } else {
          eduDesc.textContent = '未关联，无法发布商品与发起交易';
          eduBadge.className = 'stat warn'; eduBadge.textContent = '去认证';
        }
      }
      if (logoutWrap) logoutWrap.style.display = logged ? 'block' : 'none';
      var showDev = !!(u.devEndpointsEnabled);
      if (resetBtn) resetBtn.style.display = showDev ? 'flex' : 'none';
      if (extraWrap) extraWrap.style.display = showDev ? 'block' : 'none';

      if (campusCur) campusCur.textContent = u.campus;
      if (campusWrap){
        var list = window.CAMPUSES || ['南京校区','江阴校区','盱眙基地'];
        campusWrap.innerHTML = list.map(function(c){
          return '<button type="button" class="pill'+(c===u.campus?' on':'')+'" data-campus="'+esc(c)+'">'+esc(c)+'</button>';
        }).join('');
        $$('.pill', campusWrap).forEach(function(p){
          p.addEventListener('click', async function(){
            if (!window.Store.isLoggedIn()){ requireLoginGate('修改常驻校区'); return; }
            var next = p.getAttribute('data-campus');
            try {
              await window.Store.updateMe({ campus: next });
              render();
              toast('已切换到 ' + next);
            } catch(err){ toast(err.message || '切换失败'); }
          });
        });
      }
      if (notifyBtn){
        notifyBtn.setAttribute('aria-checked', u.notify ? 'true' : 'false');
      }
    }

    if (profRow){
      profRow.addEventListener('click', function(e){
        e.preventDefault();
        var u = window.Store.me();
        var nextAvatarUrl = u.avatarUrl || '';
        confirmDialog({
          title: '编辑个人资料',
          desc: '上传校内个人头像、修改昵称或一句话介绍。',
          extraHtml:
            '<div style="display:flex;align-items:center;gap:12px;margin-top:10px">' +
              '<label class="avatar md" id="pf-av-prev" for="pf-av-file" style="cursor:pointer">'+avatarInner(u.avatar, nextAvatarUrl, u.name)+'</label>' +
              '<label class="btn btn-soft btn-sm" style="position:relative;overflow:hidden">上传头像<input type="file" id="pf-av-file" accept="image/*" style="position:absolute;inset:0;opacity:0"></label>' +
            '</div>' +
            '<div style="margin-top:10px"><input class="input" id="pf-name" style="height:44px" maxlength="20" value="'+esc(u.name)+'" placeholder="校园昵称"></div>' +
            '<div style="margin-top:8px"><input class="input" id="pf-bio" style="height:44px" maxlength="80" value="'+esc(u.bio || '')+'" placeholder="一句话介绍自己（如：电光院研二，图书馆面交方便）"></div>',
          confirmText: '保存资料',
          onConfirm: async function(mask){
            var name = ($('#pf-name', mask).value || '').trim();
            var bio = ($('#pf-bio', mask).value || '').trim();
            if (!name){ toast('昵称不能为空'); return; }
            try {
              await window.Store.updateMe({ name: name, bio: bio, avatarUrl: nextAvatarUrl });
              render();
              toast('个人资料已更新');
            } catch(err){ toast(err.message || '保存失败'); }
          }
        });
        var mask = ensureModal();
        $('#pf-av-file', mask).addEventListener('change', async function(ev){
          var f = ev.target.files && ev.target.files[0];
          if (!f) return;
          toast('正在上传头像…');
          try {
            nextAvatarUrl = await window.Store.uploadAvatar(f);
            $('#pf-av-prev', mask).innerHTML = avatarInner(u.avatar, nextAvatarUrl, u.name);
            toast('头像已上传，点「保存资料」生效');
          } catch(err){ toast(err.message || '头像上传失败'); }
        });
      });
    }

    if (pwRow){
      pwRow.addEventListener('click', function(e){
        e.preventDefault();
        confirmDialog({
          title: '修改登录密码',
          desc: '新密码需至少 6 位字符。',
          extraHtml:
            '<div style="margin-top:10px"><input class="input" id="pw-old" type="password" style="height:44px" placeholder="当前密码"></div>' +
            '<div style="margin-top:8px"><input class="input" id="pw-new" type="password" style="height:44px" minlength="6" maxlength="64" placeholder="新密码（至少 6 位）"></div>' +
            '<div style="margin-top:8px"><input class="input" id="pw-new2" type="password" style="height:44px" minlength="6" maxlength="64" placeholder="再次确认新密码"></div>',
          confirmText: '确认修改',
          onConfirm: async function(mask){
            var oldPw = $('#pw-old', mask).value || '';
            var newPw = $('#pw-new', mask).value || '';
            var newPw2 = $('#pw-new2', mask).value || '';
            if (!oldPw || newPw.length < 6){ toast('请填写当前密码及至少 6 位新密码'); return; }
            if (newPw !== newPw2){ toast('两次输入的新密码不一致'); return; }
            try {
              await window.Store.changePassword(oldPw, newPw);
              toast('密码修改成功');
            } catch(err){ toast(err.message || '密码修改失败'); }
          }
        });
      });
    }

    if (blocksRow){
      blocksRow.addEventListener('click', async function(e){
        e.preventDefault();
        try {
          var list = await window.Store.getBlocks();
          confirmDialog({
            title: '黑名单管理 (' + list.length + ')',
            desc: list.length ? '已拉黑的用户无法向你发送消息，首页也不展示其商品。' : '你还没有拉黑过任何同学。',
            extraHtml: list.length ? '<div style="margin-top:10px;max-height:220px;overflow-y:auto">' + list.map(function(b){
              return '<div style="display:flex;align-items:center;gap:8px;padding:8px 0;border-bottom:1px dashed var(--line)" data-brow="'+esc(b.id)+'">' +
                '<span class="avatar sm">'+avatarInner(b.avatar, b.avatarUrl, b.name)+'</span>' +
                '<div style="flex:1;min-width:0"><b style="font-size:13px;display:block">'+esc(b.name)+'</b><small style="font-size:11px;color:var(--muted)">'+esc(b.campus)+'</small></div>' +
                '<button type="button" class="btn btn-sm btn-ghost" data-unblock="'+esc(b.id)+'">解除</button>' +
              '</div>';
            }).join('') + '</div>' : '',
            confirmText: '完成'
          });
          var mask = ensureModal();
          $$('[data-unblock]', mask).forEach(function(btn){
            btn.addEventListener('click', async function(){
              var uid = btn.getAttribute('data-unblock');
              try {
                await window.Store.toggleBlock(uid);
                var row = $('[data-brow="'+uid+'"]', mask);
                if (row) row.remove();
                toast('已解除拉黑');
              } catch(err){ toast(err.message || '操作失败'); }
            });
          });
        } catch(err){ toast(err.message || '加载失败'); }
      });
    }

    if (notifyBtn){
      notifyBtn.addEventListener('click', async function(){
        if (!window.Store.isLoggedIn()){ requireLoginGate('修改通知偏好'); return; }
        var next = !window.Store.me().notify;
        try {
          await window.Store.updateMe({ notify: next });
          render();
          if (window.LT_REFRESH_BADGE) window.LT_REFRESH_BADGE();
          toast(next ? '已开启新消息提醒' : '已关闭新消息提醒');
        } catch(err){ toast(err.message || '保存失败'); }
      });
    }
    if (resetBtn){
      resetBtn.addEventListener('click', function(e){
        e.preventDefault();
        confirmDialog({
          title:'恢复示例商品状态？',
          desc:'将 13 件预设示例商品恢复为「在售」，保留你的真实注册账号与交易数据。',
          confirmText:'确认恢复',
          onConfirm:async function(){
            try {
              await window.Store.resetSeed();
              render();
              toast('示例商品已恢复在售');
            } catch(err){ toast(err.message || '恢复失败'); }
          }
        });
      });
    }
    if (updateRow){
      updateRow.addEventListener('click', function(e){
        e.preventDefault();
        if (window._ltCheckUpdate) window._ltCheckUpdate(true);
      });
    }
    if (delRow){
      delRow.addEventListener('click', function(e){
        e.preventDefault();
        confirmDialog({
          title: '确认永久注销账号？',
          desc: '注销后将清除你的账号、头像、聊天及已发布闲置且不可恢复；如有历史交易，对方的订单和评价会保留，你的名字显示为「已注销用户」。须输入当前登录密码验证。',
          extraHtml: '<div style="margin-top:10px"><input class="input" id="del-pw" type="password" style="height:44px" placeholder="请输入当前登录密码"></div>',
          confirmText: '确认注销',
          danger: true,
          onConfirm: async function(mask){
            var pw = ($('#del-pw', mask) && $('#del-pw', mask).value) || '';
            if (!pw){ toast('请输入登录密码'); return; }
            try {
              await window.Store.deleteAccount(pw);
              toast('账号已注销');
              setTimeout(function(){ location.href = 'home.html'; }, 500);
            } catch(err){ toast(err.message || '注销失败'); }
          }
        });
      });
    }
    if (logoutBtn){
      logoutBtn.addEventListener('click', function(){
        confirmDialog({
          title:'退出当前账号？',
          desc:'退出后仍可浏览公开商品，发布与交易需重新登录。',
          confirmText:'确认退出',
          danger:true,
          onConfirm:async function(){
            await window.Store.logout();
            toast('已退出登录');
            setTimeout(function(){ location.href = 'home.html'; }, 400);
          }
        });
      });
    }
    render();
  };

  /* 运营审核后台 */
  pages.admin = async function(){
    var root = $('#adm-root');
    if (!window.Store.isLoggedIn()){
      root.innerHTML = gateCard('请先登录管理员账号', '登录后方可进入校园运营审核后台。', '去登录', 'auth.html?next=admin.html');
      return;
    }
    if (!window.Store.me().isAdmin){
      root.innerHTML = emptyState('无管理员权限', '请在服务端 .env 配置 ADMIN_EMAILS 后重新访问', 'settings.html', '返回设置');
      return;
    }

    var tab = 'reports', kw = '', repStatus = '待处理';
    async function load(){
      try {
        var ov = await window.Store.adminOverview();
        var bodyHtml = '';
        if (tab === 'reports'){
          var reps = await window.Store.adminReports(repStatus);
          bodyHtml =
            '<div class="chips" style="padding:0 16px 10px">' +
              ['待处理','全部','已下架商品','已封禁用户','已驳回'].map(function(st){
                return '<button type="button" class="chip'+(repStatus===st?' on':'')+'" data-repst="'+st+'">'+st+'</button>';
              }).join('') +
            '</div>' +
            (reps.length ? reps.map(function(r){
              var isPend = r.status === '待处理';
              return '<div class="adm-card">' +
                '<div class="adm-card-top"><b>'+(r.targetType==='item'?'商品举报':'用户举报')+' · '+esc(r.reason)+'</b><span class="stat '+(isPend?'warn':'on')+'">'+esc(r.status)+'</span></div>' +
                '<div class="adm-card-meta">对象：'+esc(r.targetLabel)+'（状态：'+esc(r.targetStatus)+'）<br>举报人：'+esc(r.reporterName)+' · '+esc(r.time) +
                  (r.detail ? ('<br>详情：'+esc(r.detail)) : '') +
                  (r.handledNote ? ('<br>处理备注：'+esc(r.handledNote)) : '') +
                '</div>' +
                (isPend ? '<div class="adm-acts">' +
                  '<button type="button" class="btn btn-sm btn-ghost" data-rh="dismiss" data-rid="'+esc(r.id)+'">驳回</button>' +
                  (r.targetType==='item' ? '<button type="button" class="btn btn-sm btn-soft" data-rh="takedown_item" data-rid="'+esc(r.id)+'">下架商品</button>' : '') +
                  (r.targetOwnerId ? '<button type="button" class="btn btn-sm btn-danger" data-rh="ban_user" data-rid="'+esc(r.id)+'">封禁账号</button>' : '') +
                '</div>' : '') +
              '</div>';
            }).join('') : emptyState('暂无举报记录', '当前筛选下没有待核实举报'));
        } else if (tab === 'items'){
          var items = await window.Store.adminItems(kw, '全部');
          bodyHtml =
            '<div class="adm-toolbar"><input class="input" id="adm-q" value="'+esc(kw)+'" placeholder="搜索商品标题或卖家"><button type="button" class="btn btn-soft" id="adm-search-go">搜索</button></div>' +
            (items.length ? items.map(function(it){
              var off = it.status !== '在售';
              return '<div class="adm-card">' +
                '<div class="adm-card-top"><b>'+esc(it.title)+'</b><span class="stat '+(off?'off':'on')+'">'+esc(it.status)+'</span></div>' +
                '<div class="adm-card-meta">¥'+it.price+' · '+esc(it.category)+' · 卖家：'+esc(it.seller.name)+'（'+esc(it.seller.campus)+'）</div>' +
                '<div class="adm-acts">' +
                  '<a class="btn btn-sm btn-ghost" href="detail.html?id='+encodeURIComponent(it.id)+'">查看</a>' +
                  '<button type="button" class="btn btn-sm '+(off?'btn-soft':'btn-danger')+'" data-itd="'+esc(it.id)+'" data-next="'+(off?'在售':'已下架')+'">'+(off?'恢复上架':'强制下架')+'</button>' +
                '</div></div>';
            }).join('') : emptyState('没有匹配商品'));
        } else {
          var users = await window.Store.adminUsers(kw);
          bodyHtml =
            '<div class="adm-toolbar"><input class="input" id="adm-q" value="'+esc(kw)+'" placeholder="搜索昵称或邮箱"><button type="button" class="btn btn-soft" id="adm-search-go">搜索</button></div>' +
            (users.length ? users.map(function(u){
              return '<div class="adm-card">' +
                '<div class="adm-card-top"><b>'+esc(u.name)+(u.isAdmin?' (管理员)':'')+'</b><span class="stat '+(u.isBanned?'off':'on')+'">'+(u.isBanned?'已封禁':(u.eduVerified?'已认证':'未认证'))+'</span></div>' +
                '<div class="adm-card-meta">'+esc(u.campus)+' · '+esc(u.emailMasked)+(u.eduEmailMasked?' · 校邮 '+esc(u.eduEmailMasked):'')+(u.banReason?'<br>封禁原因：'+esc(u.banReason):'')+'</div>' +
                (!u.isAdmin ? '<div class="adm-acts">' +
                  '<button type="button" class="btn btn-sm '+(u.isBanned?'btn-soft':'btn-danger')+'" data-uban="'+esc(u.id)+'" data-next="'+(u.isBanned?'0':'1')+'">'+(u.isBanned?'解除封禁':'封禁账号')+'</button>' +
                '</div>' : '') + '</div>';
            }).join('') : emptyState('没有匹配用户'));
        }

        root.innerHTML =
          '<div class="adm-head">' +
            '<div class="adm-stat"><b>'+ov.pendingReportCount+'</b><small>待处理举报</small></div>' +
            '<div class="adm-stat"><b>'+ov.activeItemCount+'</b><small>在售商品</small></div>' +
            '<div class="adm-stat"><b>'+ov.userCount+'</b><small>注册用户 ('+ov.eduVerifiedCount+'认证)</small></div>' +
          '</div>' +
          (ov.seedItemCount > 0 ? '<div style="padding:0 16px 10px"><button type="button" class="btn btn-sm btn-ghost" id="adm-purge-seed" style="width:100%">清理 '+ov.seedItemCount+' 条示例商品（仅留真实用户发布）</button></div>' : '') +
          '<div class="adm-tabs">' +
            '<button type="button" class="chip'+(tab==='reports'?' on':'')+'" data-admtab="reports">举报审核</button>' +
            '<button type="button" class="chip'+(tab==='items'?' on':'')+'" data-admtab="items">商品管控</button>' +
            '<button type="button" class="chip'+(tab==='users'?' on':'')+'" data-admtab="users">用户管控</button>' +
          '</div>' + bodyHtml;

        $$('[data-admtab]', root).forEach(function(b){
          b.addEventListener('click', function(){ tab = b.getAttribute('data-admtab'); kw = ''; load(); });
        });
        $$('[data-repst]', root).forEach(function(b){
          b.addEventListener('click', function(){ repStatus = b.getAttribute('data-repst'); load(); });
        });
        var sBtn = $('#adm-search-go', root);
        if (sBtn) sBtn.addEventListener('click', function(){ kw = ($('#adm-q', root).value || '').trim(); load(); });
        var purge = $('#adm-purge-seed', root);
        if (purge) purge.addEventListener('click', function(){
          confirmDialog({
            title: '确认清理预设示例商品？',
            desc: '将移除预设的示例商品，保留所有真实用户与交易数据；有「待面交」订单的会跳过。',
            confirmText: '确认清理',
            danger: true,
            onConfirm: async function(){
              var res = await window.Store.adminPurgeSeed();
              toast('已清理 ' + (res.deletedCount || 0) + ' 条示例商品' + (res.skippedCount ? '，' + res.skippedCount + ' 条有待面交订单已跳过' : ''));
              load();
            }
          });
        });
        $$('[data-rh]', root).forEach(function(b){
          b.addEventListener('click', async function(){
            try {
              var res = await window.Store.adminHandleReport(b.getAttribute('data-rid'), b.getAttribute('data-rh'), '管理员审核处理');
              toast('处理完成：' + res.status);
              load();
            } catch(err){ toast(err.message || '处理失败'); }
          });
        });
        $$('[data-itd]', root).forEach(function(b){
          b.addEventListener('click', async function(){
            try {
              await window.Store.adminTakedownItem(b.getAttribute('data-itd'), b.getAttribute('data-next'));
              toast('商品状态已更新');
              load();
            } catch(err){ toast(err.message || '操作失败'); }
          });
        });
        $$('[data-uban]', root).forEach(function(b){
          b.addEventListener('click', async function(){
            try {
              var nextBan = b.getAttribute('data-next') === '1';
              await window.Store.adminBanUser(b.getAttribute('data-uban'), nextBan, nextBan ? '管理员核查封禁' : '');
              toast(nextBan ? '已封禁该账号并踢下线' : '已解除封禁');
              load();
            } catch(err){ toast(err.message || '操作失败'); }
          });
        });
      } catch(err){
        root.innerHTML = emptyState('加载后台失败', err.message || '请稍后重试', 'settings.html', '返回设置');
      }
    }
    var refBtn = $('#adm-refresh');
    if (refBtn) refBtn.addEventListener('click', load);
    await load();
  };

  /* —— 启动 —— */
  document.addEventListener('DOMContentLoaded', async function(){
    window.LT = { esc:esc, qs:qs, ph:ph, mediaHtml:mediaHtml, card:card, flow:flow, rowcard:rowcard,
                  emptyState:emptyState, toast:toast, confirm:confirmDialog };
    window.QN = window.LT;
    await window.Store.bootstrap();
    if (window.LT_REFRESH_BADGE) window.LT_REFRESH_BADGE();
    if (window.Store.isOfflineFile){
      toast('请运行 uvicorn 后端以启用真实注册与交易');
    }
    var page = document.body.getAttribute('data-page');
    if (page && pages[page]) {
      try { await pages[page](); } catch(err){ console.error('[理淘] '+page+' 初始化失败', err); }
    }
  });
})();
