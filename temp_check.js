
(function(){
  'use strict';

  const mainContent = document.getElementById('mainContent');
  const searchInput = document.getElementById('searchInput');
  const searchBtn = document.getElementById('searchBtn');
  const sidebarItems = document.querySelectorAll('.sidebar-item');

  // ===== User Profile / History (localStorage) =====
  const LS_SEARCHES = 'ytHistory_searches';
  const LS_WATCHED = 'ytHistory_watched';

  function loadHistory(key) {
    try { return JSON.parse(localStorage.getItem(key)) || []; }
    catch(e) { return []; }
  }

  function saveHistory(key, data) {
    try { localStorage.setItem(key, JSON.stringify(data)); }
    catch(e) { /* ignore */ }
  }

  function addSearchQuery(query) {
    var searches = loadHistory(LS_SEARCHES);
    searches.push({ query: query, timestamp: Date.now() });
    if (searches.length > 100) searches = searches.slice(-100);
    saveHistory(LS_SEARCHES, searches);
  }

  function addWatchedVideo(video) {
    if (!video || !video.url) return;
    var watched = loadHistory(LS_WATCHED);
    // Avoid duplicates
    for (var i = 0; i < watched.length; i++) {
      if (watched[i].url === video.url) return;
    }
    var text = (video.title || '') + ' ' + (video.channel || '');
    var words = text.toLowerCase().split(/\s+/).filter(function(w) { return w.length > 2; });
    // Deduplicate keywords
    var keywords = [];
    for (var k = 0; k < words.length; k++) {
      if (keywords.indexOf(words[k]) === -1) keywords.push(words[k]);
    }
    watched.push({
      title: video.title || '',
      channel: video.channel || '',
      keywords: keywords,
      url: video.url,
      timestamp: Date.now()
    });
    if (watched.length > 50) watched = watched.slice(-50);
    saveHistory(LS_WATCHED, watched);
  }

  // Global map of video data (keyed by URL) for history tracking
  var videoDataMap = {};

  // ===== Auto-play state =====
  var autoPlayEnabled = true;
  var autoPlayTimer = null;
  var autoPlayCancelled = false;

  function cleanupAutoPlay() {
    if (autoPlayTimer) {
      clearInterval(autoPlayTimer);
      autoPlayTimer = null;
    }
    var overlay = document.querySelector('.upnext-overlay');
    if (overlay) overlay.remove();
  }

  // ===== Utility functions =====
  function fmtDur(s){
    if(s===null||s===undefined)return'';
    s=Math.floor(s);
    const h=Math.floor(s/3600),m=Math.floor((s%3600)/60),sec=s%60;
    if(h>0)return h+':'+String(m).padStart(2,'0')+':'+String(sec).padStart(2,'0');
    return m+':'+String(sec).padStart(2,'0');
  }

  function fmtViews(v){
    if(!v&&v!==0)return'';
    if(v>=1e6)return(v/1e6).toFixed(1)+'M';
    if(v>=1e3)return(v/1e3).toFixed(1)+'K';
    return String(v);
  }

  function esc(t){
    if(!t)return'';
    var d=document.createElement('div');
    d.textContent=t;
    return d.innerHTML;
  }

  function getHashRoute(){
    return window.location.hash||'#/';
  }

  // ===== Router =====
  function router(){
    cleanupAutoPlay();
    var hash=getHashRoute();
    var path=hash.split('?')[0];

    sidebarItems.forEach(function(el){
      el.classList.remove('active');
    });
    if(path==='#/'||path==='#/trending'){
      sidebarItems[0].classList.add('active');
    }else if(path==='#/subscriptions'){
      sidebarItems[2].classList.add('active');
    }

    if(path==='#/watch'){
      var params={};
      var qidx=hash.indexOf('?');
      if(qidx!==-1){
        hash.substring(qidx+1).split('&').forEach(function(p){
          var kv=p.split('=');
          params[decodeURIComponent(kv[0])]=decodeURIComponent(kv.slice(1).join('='));
        });
      }
      if(params.url){
        // Save video to watch history before rendering
        var vd = videoDataMap[params.url];
        if (vd) addWatchedVideo(vd);
        renderWatch(params.url);
      }else{
        window.location.hash='#/';
      }
    }else if(path==='#/subscriptions'){
      renderSubscriptions();
    }else{
      var params={};
      var qidx=hash.indexOf('?');
      if(qidx!==-1){
        hash.substring(qidx+1).split('&').forEach(function(p){
          var kv=p.split('=');
          params[decodeURIComponent(kv[0])]=decodeURIComponent(kv.slice(1).join('='));
        });
      }
      renderHome(params.q||'');
    }
  }

  // ===== Personalized Search Reranking =====
  function rerankResults(results) {
    var searches = loadHistory(LS_SEARCHES);
    var watched = loadHistory(LS_WATCHED);
    if (searches.length === 0 && watched.length === 0) return results;

    var now = Date.now();
    var SEVEN_DAYS = 7 * 24 * 60 * 60 * 1000;

    // Extract keywords from search history with recency info
    var searchKeywords = [];
    var searchKeywordRecent = {};
    for (var i = 0; i < searches.length; i++) {
      var words = (searches[i].query || '').toLowerCase().split(/\s+/);
      var isRecent = (now - (searches[i].timestamp || 0)) < SEVEN_DAYS;
      for (var j = 0; j < words.length; j++) {
        if (words[j].length > 2 && searchKeywords.indexOf(words[j]) === -1) {
          searchKeywords.push(words[j]);
          searchKeywordRecent[words[j]] = isRecent;
        } else if (words[j].length > 2 && isRecent) {
          // Mark existing keyword as recent if any source is recent
          searchKeywordRecent[words[j]] = true;
        }
      }
    }

    // Extract keywords and channels from watched videos with recency info
    var watchedKeywords = [];
    var watchedKeywordRecent = {};
    var watchedChannels = [];
    for (var k = 0; k < watched.length; k++) {
      var ch = (watched[k].channel || '').toLowerCase();
      if (ch && watchedChannels.indexOf(ch) === -1) watchedChannels.push(ch);
      var kw = watched[k].keywords || [];
      var isRecent = (now - (watched[k].timestamp || 0)) < SEVEN_DAYS;
      for (var m = 0; m < kw.length; m++) {
        if (watchedKeywords.indexOf(kw[m]) === -1) {
          watchedKeywords.push(kw[m]);
          watchedKeywordRecent[kw[m]] = isRecent;
        } else if (isRecent) {
          watchedKeywordRecent[kw[m]] = true;
        }
      }
    }

    // Score each result
    var scored = [];
    for (var i = 0; i < results.length; i++) {
      var v = results[i];
      var titleLower = (v.title || '').toLowerCase();
      var channelLower = (v.channel || '').toLowerCase();
      var score = 0;

      // +2 if channel matches a previously watched channel
      if (watchedChannels.indexOf(channelLower) !== -1) score += 2;

      // +1 for every keyword from search history matching in title
      // +0.5 extra if the keyword came from a recent search
      for (var s = 0; s < searchKeywords.length; s++) {
        if (titleLower.indexOf(searchKeywords[s]) !== -1) {
          score += 1;
          if (searchKeywordRecent[searchKeywords[s]]) score += 0.5;
        }
      }

      // +1 for every keyword from watched videos matching in title
      // +0.5 extra if the keyword came from a recently watched video
      for (var w = 0; w < watchedKeywords.length; w++) {
        if (titleLower.indexOf(watchedKeywords[w]) !== -1) {
          score += 1;
          if (watchedKeywordRecent[watchedKeywords[w]]) score += 0.5;
        }
      }

      scored.push({ video: v, score: score, idx: i });
    }

    // Sort by score descending, preserve original order for ties
    scored.sort(function(a, b) {
      if (b.score !== a.score) return b.score - a.score;
      return a.idx - b.idx;
    });

    var out = [];
    for (var i = 0; i < scored.length; i++) out.push(scored[i].video);
    return out;
  }

  // ===== renderHome (with personalized search) =====
  function renderHome(query){
    if(query){
      searchInput.value=query;
      addSearchQuery(query);
      mainContent.innerHTML='<div class="section-title">Search results for \"'+esc(query)+'\"</div><div class="video-grid" id="videoGrid"><div class="loading-spinner"><div class="spinner"></div></div></div>';
      fetch('/api/search?q='+encodeURIComponent(query))
        .then(function(r){
          if(!r.ok)throw new Error('Search failed');
          return r.json();
        })
        .then(function(data){
          var results=data.results||[];
          results = rerankResults(results);
          renderVideoGrid(results);
        })
        .catch(function(e){
          var grid=document.getElementById('videoGrid');
          if(grid) grid.innerHTML='<div class="error-banner">'+esc(e.message)+'</div>';
        });
      return;
    }

    // Personalized home feed (no query)
    searchInput.value='';

    var searches = loadHistory(LS_SEARCHES);
    var watched = loadHistory(LS_WATCHED);

    var keywords = [];
    for(var i=0;i<watched.length;i++){
      var ch = (watched[i].channel || '').trim();
      if(ch && keywords.indexOf(ch)===-1 && ch.length>2) keywords.push(ch);
    }
    for(var i=0;i<searches.length;i++){
      var q = (searches[i].query || '').trim();
      if(q && keywords.indexOf(q)===-1 && q.length>2) keywords.push(q);
    }
    for(var i=0;i<watched.length;i++){
      var kw = watched[i].keywords || [];
      for(var j=0;j<kw.length;j++){
        if(keywords.indexOf(kw[j])===-1 && kw[j].length>2) keywords.push(kw[j]);
      }
    }
    keywords = keywords.slice(0, 5);

    if(keywords.length===0){
      mainContent.innerHTML='<div class="section-title">Trending videos</div><div class="video-grid" id="videoGrid"><div class="loading-spinner"><div class="spinner"></div></div></div>';
      fetch('/api/search?q=trending')
        .then(function(r){
          if(!r.ok)throw new Error('Search failed');
          return r.json();
        })
        .then(function(data){
          var results=data.results||[];
          renderVideoGrid(results);
        })
        .catch(function(e){
          var grid=document.getElementById('videoGrid');
          if(grid) grid.innerHTML='<div class="error-banner">'+esc(e.message)+'</div>';
        });
      return;
    }

    mainContent.innerHTML='<div class="section-title">Recommended for you</div><div class="video-grid" id="videoGrid"><div class="loading-spinner"><div class="spinner"></div></div></div>';

    var fetches = keywords.map(function(kw){
      return fetch('/api/search?q='+encodeURIComponent(kw))
        .then(function(r){ return r.json(); })
        .then(function(data){ return data.results || []; })
        .catch(function(){ return []; });
    });

    Promise.all(fetches)
      .then(function(resultsArrays){
        var seen = {};
        var merged = [];
        for(var i=0;i<resultsArrays.length;i++){
          for(var j=0;j<resultsArrays[i].length;j++){
            var v = resultsArrays[i][j];
            if(!seen[v.url]){
              seen[v.url] = true;
              merged.push(v);
            }
          }
        }
        merged = rerankResults(merged);
        if(merged.length>40) merged=merged.slice(0,40);
        renderVideoGrid(merged);
      })
      .catch(function(e){
        var grid=document.getElementById('videoGrid');
        if(grid) grid.innerHTML='<div class="error-banner">'+esc(e.message)+'</div>';
      });
  }

  // ===== Render video grid helper =====
function renderVideoGrid(results){
    var grid=document.getElementById('videoGrid');
    if(!grid) return;
    if(results.length===0){
      grid.innerHTML='<div class="empty-state"><div class="empty-icon"><span class="material-icons" style="font-size:48px;color:#555">video_library</span></div><p>No videos found. Try a different search.</p></div>';
      return;
    }
    var html='';
    for(var i=0;i<results.length;i++){
      var v=results[i];
      var thumb=v.thumbnail||'';
      var dur=fmtDur(v.duration);
      var views=fmtViews(v.views);
      var vu=encodeURIComponent(v.url);
      videoDataMap[v.url] = { title: v.title, channel: v.channel, url: v.url };
      
      // Channel avatar
      var avatarUrl = v.channel_id ? 'https://yt3.ggpht.com/a/default-user=s88' : '';
      
      html+='<div class="video-card" onclick="window.location.hash=\'#/watch?url='+vu+'\'">';
      html+='<div class="card-thumb">';
      if(thumb){
        html+='<img src="'+thumb.replace(/"/g,'&quot;')+'" alt="" loading="lazy" onerror="this.parentNode.innerHTML=\'<div class=thumb-placeholder><span class=material-icons style=font-size:32px;color:#555>movie</span></div>\'">';
      }else{
        html+='<div class="thumb-placeholder"><span class="material-icons" style="font-size:32px;color:#555">movie</span></div>';
      }
      if(dur){
        html+='<span class="card-duration">'+dur+'</span>';
      }
      html+='</div>';
      html+='<div class="card-info">';
      
      // Channel avatar circle
      if(avatarUrl){
        html+='<div class="card-avatar"><img src="'+avatarUrl+'" alt=""></div>';
      }
      
      html+='<div class="card-info-content">';
      html+='<div class="card-title">'+esc(v.title)+'</div>';
      html+='<div class="card-channel">';
      html+='<span class="channel-name" onclick="event.stopPropagation();window.location.hash=\'#/?q='+encodeURIComponent(v.channel||'')+'\'">'+esc(v.channel);
      if(v.channel_verified){
        html+=' <span class="material-icons" style="font-size:14px;vertical-align:middle;color:#aaa" title="Verified">check_circle</span>';
      }
      html+='</span>';
      html+='</div>';
      
      // Views + time ago
      var metaParts = [];
      if(views) metaParts.push(views + ' views');
      if(metaParts.length > 0){
        html+='<div class="card-meta">'+metaParts.join(' • ')+'</div>';
      }
      
      html+='</div></div></div>';
    }
    grid.innerHTML=html;
  }

  // ===== Auto-play: "Up Next" overlay & cancel =====  // ===== Auto-play: "Up Next" overlay & cancel =====
  function setupAutoPlay(player, relatedVideos, currentUrl) {
    if (!player) return;

    // Find first related video that is not the current one
    var nextVideo = null;
    for (var i = 0; i < relatedVideos.length; i++) {
      if (relatedVideos[i].url !== currentUrl) {
        nextVideo = relatedVideos[i];
        break;
      }
    }
    if (!nextVideo) return;

    // Reset per-video cancellation flag
    autoPlayCancelled = false;

    // Build overlay
    var overlay = document.createElement('div');
    overlay.className = 'upnext-overlay';
    overlay.innerHTML =
      '<div class="upnext-content">' +
        '<div class="upnext-label">Up Next</div>' +
        '<div class="upnext-title">' + esc(nextVideo.title) + '</div>' +
        '<div class="upnext-countdown" id="upnextCountdown"></div>' +
        '<button class="upnext-cancel" id="upnextCancelBtn">Cancel</button>' +
      '</div>';

    var playerContainer = document.querySelector('.player-container');
    if (playerContainer) {
      playerContainer.appendChild(overlay);
    }

    var countdownEl = document.getElementById('upnextCountdown');
    var cancelBtn = document.getElementById('upnextCancelBtn');

    if (cancelBtn) {
      cancelBtn.addEventListener('click', function(e) {
        e.stopPropagation();
        autoPlayCancelled = true;
        overlay.style.display = 'none';
        if (autoPlayTimer) {
          clearInterval(autoPlayTimer);
          autoPlayTimer = null;
        }
      });
    }

    var countdownActive = false;

    function onTimeUpdate() {
      if (!autoPlayEnabled || autoPlayCancelled) return;
      if (!player.duration || !isFinite(player.duration)) return;

      var timeLeft = player.duration - player.currentTime;

      if (timeLeft <= 5 && timeLeft > 0 && !countdownActive) {
        countdownActive = true;
        var secs = Math.ceil(timeLeft);
        overlay.style.display = 'flex';
        countdownEl.textContent = 'Starting in ' + secs + '...';

        if (autoPlayTimer) clearInterval(autoPlayTimer);
        autoPlayTimer = setInterval(function() {
          secs--;
          if (secs > 0) {
            countdownEl.textContent = 'Starting in ' + secs + '...';
          } else {
            clearInterval(autoPlayTimer);
            autoPlayTimer = null;
          }
        }, 1000);
      }

      // If user seeks back past 5s, hide overlay
      if (timeLeft > 5 && countdownActive) {
        countdownActive = false;
        overlay.style.display = 'none';
        if (autoPlayTimer) {
          clearInterval(autoPlayTimer);
          autoPlayTimer = null;
        }
      }
    }

    function onEnded() {
      overlay.style.display = 'none';
      countdownActive = false;
      if (autoPlayTimer) {
        clearInterval(autoPlayTimer);
        autoPlayTimer = null;
      }
      if (autoPlayEnabled && !autoPlayCancelled && nextVideo) {
        window.location.hash = '#/watch?url=' + encodeURIComponent(nextVideo.url);
      }
    }

    player.addEventListener('timeupdate', onTimeUpdate);
    player.addEventListener('ended', onEnded);
  }

  // ===== loadRelated — fetch related videos using keywords from title =====
  function loadRelated(url, title, channel) {
    // Extract meaningful keywords from title
    var keywords = '';
    if (title) {
      // Remove emoji and special chars, take first 4 meaningful words
      var cleaned = title.replace(/[^\w\s]/g, ' ').replace(/\s+/g, ' ').trim();
      var words = cleaned.split(' ').filter(function(w) {
        return w.length > 2 && ['the','and','for','are','not','but','you','all','can','had','her','was','one','our','out','has','have','new','2024','2025','2026','2027','2028','with','that','this','from','they','been','what','when','more'].indexOf(w.toLowerCase()) === -1;
      });
      keywords = words.slice(0, 4).join(' ');
    }
    if (!keywords) {
      keywords = channel || 'trending music';
    }

    fetch('/api/search?q=' + encodeURIComponent(keywords))
      .then(function(r) {
        if (!r.ok) throw new Error('Failed to load related');
        return r.json();
      })
      .then(function(data) {
        var results = data.results || [];
        var list = document.getElementById('relatedList');
        if (!list) return;
        var filtered = [];
        for (var i = 0; i < results.length; i++) {
          if (results[i].url !== url) filtered.push(results[i]);
        }
        if (filtered.length === 0) {
          list.innerHTML = '<div class="empty-state"><div class="empty-icon"><span class="material-icons" style="font-size:48px;color:#555">video_library</span></div><p>No related videos</p></div>';
          return;
        }
        var relatedVideos = filtered.slice(0, 12);
        var html = '';
        for (var j = 0; j < relatedVideos.length; j++) {
          var v = relatedVideos[j];
          var thumb = v.thumbnail || '';
          var views = fmtViews(v.views);
          var vu = encodeURIComponent(v.url);
          videoDataMap[v.url] = { title: v.title, channel: v.channel, url: v.url };
          html += '<div class="related-card" onclick="window.location.hash=\'#/watch?url=' + vu + '\'\">' +
            '<div class="related-thumb">';
          if (thumb) {
            html += '<img src="' + thumb.replace(/"/g, '&quot;') + '" alt="" loading="lazy" onerror="this.parentNode.innerHTML=\'<div class=thumb-placeholder><span class=material-icons style=font-size:18px;color:#555>movie</span></div>\'\">';
          } else {
            html += '<div class="thumb-placeholder" style="font-size:18px"><span class="material-icons" style="font-size:18px;color:#555">movie</span></div>';
          }
          html += '</div>' +
            '<div class="related-info">' +
            '<div class="related-title">' + esc(v.title) + '</div>' +
            '<div class="related-channel">' + esc(v.channel) + '</div>' +
            (views ? '<div class="related-meta">' + views + ' views</div>' : '') +
            '</div></div>';
        }
        list.innerHTML = html;

        // Setup auto-play after related videos loaded
        var p = document.getElementById('videoPlayer');
        if (p && relatedVideos.length > 0) {
          if (p.readyState >= 1) {
            setupAutoPlay(p, relatedVideos, url);
          } else {
            p.addEventListener('loadedmetadata', function() {
              setupAutoPlay(p, relatedVideos, url);
            });
          }
        }
      })
      .catch(function(e) {
        var list = document.getElementById('relatedList');
        if (list) {
          list.innerHTML = '<div class="error-banner">' + esc(e.message) + '</div>';
        }
      });
  }

  // ===== NEW: Subscriptions (localStorage-based) =====
  const LS_SUBSCRIPTIONS = 'ytSubscriptions';

  function getSubscriptions() {
    try { return JSON.parse(localStorage.getItem(LS_SUBSCRIPTIONS)) || []; }
    catch(e) { return []; }
  }

  function saveSubscriptions(subs) {
    try { localStorage.setItem(LS_SUBSCRIPTIONS, JSON.stringify(subs)); }
    catch(e) {}
  }

  function isSubscribed(channel) {
    if (!channel) return false;
    var subs = getSubscriptions();
    var chLower = channel.toLowerCase();
    for (var i = 0; i < subs.length; i++) {
      if (subs[i].channel.toLowerCase() === chLower) return true;
    }
    return false;
  }

  function toggleSubscription(channel) {
    if (!channel) return false;
    var subs = getSubscriptions();
    var chLower = channel.toLowerCase();
    var idx = -1;
    for (var i = 0; i < subs.length; i++) {
      if (subs[i].channel.toLowerCase() === chLower) { idx = i; break; }
    }
    if (idx !== -1) {
      subs.splice(idx, 1);
    } else {
      subs.push({ channel: channel, subscribedAt: Date.now() });
    }
    saveSubscriptions(subs);
    return idx === -1; // true = now subscribed
  }

  // ===== NEW: Keyboard shortcut toast =====
  function showShortcutToast(text) {
    var toast = document.getElementById('shortcutToast');
    if (!toast) return;
    toast.textContent = text;
    toast.classList.add('show');
    if (window._shortcutToastTimer) clearTimeout(window._shortcutToastTimer);
    window._shortcutToastTimer = setTimeout(function() {
      toast.classList.remove('show');
    }, 1000);
  }

  function showVolumeOSD(pct) {
    var el = document.getElementById('volumeOsd');
    if (!el) return;
    var icon = document.getElementById('volIcon');
    var pctEl = document.getElementById('volPct');
    if (icon) {
      if (pct === 0) icon.textContent = 'volume_off';
      else if (pct < 30) icon.textContent = 'volume_mute';
      else if (pct < 70) icon.textContent = 'volume_down';
      else icon.textContent = 'volume_up';
    }
    if (pctEl) pctEl.textContent = pct;
    el.style.display = 'flex';
    el.style.opacity = '1';
    if (window._volTimer) clearTimeout(window._volTimer);
    window._volTimer = setTimeout(function() {
      el.style.opacity = '0';
      setTimeout(function() { el.style.display = 'none'; }, 300);
    }, 800);
  }

  // ===== Theatre Mode =====
  var theatreMode = false;
  function toggleTheatreMode() {
    theatreMode = !theatreMode;
    document.body.classList.toggle('theatre-mode', theatreMode);
    showShortcutToast(theatreMode ? 'Theatre mode on' : 'Theatre mode off');
  }

  // ===== Share =====
  function shareVideo() {
    navigator.clipboard.writeText(window.location.href).then(function() {
      var toast = document.getElementById('shareToast');
      if (toast) {
        toast.classList.add('show');
        setTimeout(function() { toast.classList.remove('show'); }, 2000);
      }
    }).catch(function() {
      showShortcutToast('Could not copy link');
    });
  }

  // ===== renderWatch — The Watch Page =====
  function renderWatch(url) {
      mainContent.innerHTML = '<div class="watch-container">' +
        '<div class="watch-main">' +
          '<div class="player-container">' +
            '<video id="videoPlayer" controls muted autoplay></video>' +
          '</div>' +
          '<div class="video-info-section" id="videoInfoSection">' +
            '<div class="loading-spinner"><div class="spinner"></div></div>' +
          '</div>' +
        '</div>' +
        '<div class="watch-sidebar">' +
          '<div class="related-list" id="relatedList">' +
            '<div class="loading-spinner"><div class="spinner"></div></div>' +
          '</div>' +
        '</div>' +
      '</div>';
          }
          player.src = streamUrl;
          player.load();
          
          // Restore playback position (Continue Watching)
          var savedPosition = getWatchPosition(url);
          if (savedPosition && savedPosition > 5) {
            player.currentTime = savedPosition;
            showShortcutToast('Resumed at ' + fmtDur(savedPosition));
          }
          
          // Restore playback speed
          var savedSpeed = parseFloat(localStorage.getItem('ytPlaybackSpeed')) || 1;
          player.playbackRate = savedSpeed;
          
          // Restore ambient mode
          if (localStorage.getItem('ytAmbientMode') === 'true') {
            ambientMode = true;
            document.body.classList.add('ambient-mode');
          }
          
          // Restore light mode
          if (localStorage.getItem('ytLightMode') === 'true') {
            lightMode = true;
            document.body.classList.add('light-mode');
          }
          
          // Restore audio only mode
          if (localStorage.getItem('ytAudioOnly') === 'true') {
            audioOnlyMode = true;
            document.body.classList.add('audio-only-mode');
          }
          
          // Save watch position periodically
          setInterval(function() {
            if (!player.paused && player.currentTime > 0) {
              saveWatchPosition(url, player.currentTime);
            }
          }, 5000);
          
          // Update stats periodically
          setInterval(updateStats, 1000);
          
          // Error handling
          player.addEventListener('error', function() {
            console.error('Video error:', player.error);
            var errorMsg = 'ไม่สามารถโหลดวิดีโอได้';
            if (player.error) {
              if (player.error.code === MediaError.MEDIA_ERR_NETWORK) {
                errorMsg = 'Network error - ลองใหม่อีกครั้ง';
              } else if (player.error.code === MediaError.MEDIA_ERR_SRC_NOT_SUPPORTED) {
                errorMsg = 'Format ไม่รองรับ - ลองเลือก quality อื่น';
              } else if (player.error.code === MediaError.MEDIA_ERR_DECODE) {
                errorMsg = 'Decode error - ลองเลือก quality อื่น';
              }
            }
            var container = document.querySelector('.player-container');
            if (container) {
              container.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:#fff;background:#000;text-align:center;padding:20px;"><div><div style="font-size:48px;margin-bottom:16px;">⚠️</div><div style="font-size:16px;margin-bottom:8px;">' + errorMsg + '</div><div style="font-size:12px;color:#aaa;margin-bottom:16px;">YouTube อาจ block การเข้าถึง - ลองใหม่อีกครั้งใน 30 วินาที</div><button onclick="location.reload()" style="padding:8px 16px;background:#ff0000;color:#fff;border:none;border-radius:4px;cursor:pointer;">ลองใหม่</button></div></div>';
            }
          });
          
          // Try autoplay after a short delay to ensure video is ready
          setTimeout(function() {
            player.play().catch(function(e) {
              console.log('Autoplay blocked:', e.message);
            });
          }, 100);
        }

        // Load related videos
        loadRelated(url, title, channel);

        // Fetch formats for quality selector
        fetch('/api/formats?url=' + encodeURIComponent(url))
          .then(function(r) {
            if (!r.ok) throw new Error('Failed to load formats');
            return r.json();
          })
          .then(function(formats) {
            renderQualityMenu(formats, url);
          })
          .catch(function() {
            var qBtn = document.getElementById('qualityBtn');
            if (qBtn) qBtn.style.display = 'none';
          });
        
        // Render speed menu
        renderSpeedMenu(url);
        
        // Update like/dislike button state
        updateLikeButton(url);
      })
      .catch(function(e) {
        console.error('Video info error:', e);
        var section = document.getElementById('videoInfoSection');
        if (section) section.innerHTML = '<div class="error-banner">' + esc(e.message) + '</div>';
      });
  }

  // ===== Subscribe button helpers =====
  function updateSubscribeBtn(channel) {
    var btn = document.getElementById('subscribeBtn');
    if (!btn) return;
    if (isSubscribed(channel)) {
      btn.className = 'subscribe-btn subscribed';
      btn.innerHTML = '<span class="sub-icon material-icons">notifications</span><span id="subBtnText">Subscribed</span>';
    } else {
      btn.className = 'subscribe-btn not-subscribed';
      btn.innerHTML = '<span class="sub-icon material-icons">notifications_none</span><span id="subBtnText">Subscribe</span>';
    }
  }

  function toggleSubscribe(channel) {
    if (!channel) return;
    var nowSubbed = toggleSubscription(channel);
    updateSubscribeBtn(channel);
    showShortcutToast(nowSubbed ? 'Subscribed to ' + channel : 'Unsubscribed from ' + channel);
  }

  // ===== Quality selector =====
  function renderQualityMenu(formats, url) {
    var menu = document.getElementById('qualityMenu');
    if (!menu) return;
    if (!formats || formats.length === 0) {
      var qBtn = document.getElementById('qualityBtn');
      if (qBtn) qBtn.style.display = 'none';
      return;
    }
    var savedQuality = localStorage.getItem('ytQuality');
    var html = '<div class="quality-menu-header">Video quality</div>';
    html += '<div class="quality-option' + (!savedQuality || savedQuality === 'auto' ? ' active' : '') + '" onclick="selectQuality(\'auto\',\'' + encodeURIComponent(url) + '\')">' +
      '<span>Auto</span>' +
      '<span class="qcheck material-icons">check</span>' +
    '</div>';
    for (var i = 0; i < formats.length; i++) {
      var f = formats[i];
      var label = f.format_note || f.height || f.format_id || 'Unknown';
      var active = f.format_id === savedQuality;
      html += '<div class="quality-option' + (active ? ' active' : '') + '" onclick="selectQuality(\'' + f.format_id + '\',\'' + encodeURIComponent(url) + '\')">' +
        '<span>' + esc(label) + '</span>' +
        '<span class="qcheck material-icons">check</span>' +
      '</div>';
    }
    menu.innerHTML = html;
  }

  function selectQuality(formatId, url) {
    if (formatId === 'auto') {
      localStorage.removeItem('ytQuality');
    } else {
      localStorage.setItem('ytQuality', formatId);
    }
    var player = document.getElementById('videoPlayer');
    if (player) {
      var streamUrl = '/api/stream?url=' + decodeURIComponent(url);
      if (formatId !== 'auto') {
        streamUrl += '&format_id=' + formatId;
      }
      player.src = streamUrl;
      player.play().catch(function() {});
    }
    toggleQualityMenu();
    showShortcutToast('Quality changed');
  }

  var qualityMenuOpen = false;
  function toggleQualityMenu() {
    var menu = document.getElementById('qualityMenu');
    if (!menu) return;
    qualityMenuOpen = !qualityMenuOpen;
    menu.style.display = qualityMenuOpen ? 'block' : 'none';
  }


  // ===== Premium Features =====
  
  // 1. Playback Speed
  var playbackSpeed = 1;
  var speedMenuOpen = false;
  
  function toggleSpeedMenu() {
    var menu = document.getElementById('speedMenu');
    if (!menu) return;
    speedMenuOpen = !speedMenuOpen;
    menu.style.display = speedMenuOpen ? 'block' : 'none';
  }
  
  function setSpeed(speed, url) {
    playbackSpeed = speed;
    var player = document.getElementById('videoPlayer');
    if (player) {
      player.playbackRate = speed;
    }
    localStorage.setItem('ytPlaybackSpeed', speed);
    toggleSpeedMenu();
    showShortcutToast('Speed: ' + speed + 'x');
  }
  
  function renderSpeedMenu(url) {
    var menu = document.getElementById('speedMenu');
    if (!menu) return;
    var speeds = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2];
    var savedSpeed = parseFloat(localStorage.getItem('ytPlaybackSpeed')) || 1;
    var html = '<div class="speed-menu-header">Playback speed</div>';
    for (var i = 0; i < speeds.length; i++) {
      var s = speeds[i];
      var active = s === savedSpeed;
      html += '<div class="speed-option' + (active ? ' active' : '') + '" onclick="setSpeed(' + s + ',\'' + encodeURIComponent(url) + '\')">' +
        '<span>' + s + 'x</span>' +
        '<span class="scheck material-icons">check</span>' +
      '</div>';
    }
    menu.innerHTML = html;
  }
  
  // 2. Picture-in-Picture
  function togglePiP() {
    var player = document.getElementById('videoPlayer');
    if (!player) return;
    if (document.pictureInPictureElement) {
      document.exitPictureInPicture();
      showShortcutToast('PiP off');
    } else if (document.pictureInPictureEnabled) {
      player.requestPictureInPicture().catch(function(e) {
        showShortcutToast('PiP not supported');
      });
      showShortcutToast('PiP on');
    } else {
      showShortcutToast('PiP not supported');
    }
  }
  
  // 3. Loop Video
  var loopEnabled = false;
  function toggleLoop() {
    var player = document.getElementById('videoPlayer');
    if (!player) return;
    loopEnabled = !loopEnabled;
    player.loop = loopEnabled;
    showShortcutToast(loopEnabled ? 'Loop on' : 'Loop off');
  }
  
  // 4. Continue Watching (save/restore position)
  function saveWatchPosition(url, time) {
    var positions = JSON.parse(localStorage.getItem('ytWatchPositions') || '{}');
    positions[url] = { time: time, timestamp: Date.now() };
    localStorage.setItem('ytWatchPositions', JSON.stringify(positions));
  }
  
  function getWatchPosition(url) {
    var positions = JSON.parse(localStorage.getItem('ytWatchPositions') || '{}');
    var pos = positions[url];
    if (pos && (Date.now() - pos.timestamp) < 7 * 24 * 60 * 60 * 1000) {
      return pos.time;
    }
    return null;
  }
  
  // 5. Mini Player
  var miniPlayerActive = false;
  function toggleMiniPlayer() {
    var miniPlayer = document.getElementById('miniPlayer');
    if (!miniPlayer) return;
    miniPlayerActive = !miniPlayerActive;
    miniPlayer.style.display = miniPlayerActive ? 'block' : 'none';
    if (miniPlayerActive) {
      var player = document.getElementById('videoPlayer');
      var miniVideo = document.getElementById('miniPlayerVideo');
      if (player && miniVideo) {
        miniVideo.src = player.src;
        miniVideo.currentTime = player.currentTime;
        miniVideo.play();
      }
    }
    showShortcutToast(miniPlayerActive ? 'Mini player on' : 'Mini player off');
  }
  
  // 7. Watch Later
  function addToWatchLater(url, title, channel, thumbnail) {
    var watchLater = JSON.parse(localStorage.getItem('ytWatchLater') || '[]');
    var exists = watchLater.some(function(v) { return v.url === url; });
    if (!exists) {
      watchLater.push({ url: url, title: title, channel: channel, thumbnail: thumbnail, timestamp: Date.now() });
      localStorage.setItem('ytWatchLater', JSON.stringify(watchLater));
      showShortcutToast('Added to Watch Later');
    } else {
      showShortcutToast('Already in Watch Later');
    }
  }
  
  function removeFromWatchLater(url) {
    var watchLater = JSON.parse(localStorage.getItem('ytWatchLater') || '[]');
    watchLater = watchLater.filter(function(v) { return v.url !== url; });
    localStorage.setItem('ytWatchLater', JSON.stringify(watchLater));
    showShortcutToast('Removed from Watch Later');
  }
  
  // 8. Like/Dislike
  function toggleLike(url) {
    var likes = JSON.parse(localStorage.getItem('ytLikes') || '{}');
    if (likes[url] === 'liked') {
      delete likes[url];
      showShortcutToast('Like removed');
    } else {
      likes[url] = 'liked';
      showShortcutToast('Liked');
    }
    localStorage.setItem('ytLikes', JSON.stringify(likes));
    updateLikeButton(url);
  }
  
  function toggleDislike(url) {
    var likes = JSON.parse(localStorage.getItem('ytLikes') || '{}');
    if (likes[url] === 'disliked') {
      delete likes[url];
      showShortcutToast('Dislike removed');
    } else {
      likes[url] = 'disliked';
      showShortcutToast('Disliked');
    }
    localStorage.setItem('ytLikes', JSON.stringify(likes));
    updateLikeButton(url);
  }
  
  function updateLikeButton(url) {
    var likes = JSON.parse(localStorage.getItem('ytLikes') || '{}');
    var likeBtn = document.getElementById('likeBtn');
    var dislikeBtn = document.getElementById('dislikeBtn');
    if (likeBtn) {
      likeBtn.className = 'video-action-btn' + (likes[url] === 'liked' ? ' liked' : '');
    }
    if (dislikeBtn) {
      dislikeBtn.className = 'video-action-btn' + (likes[url] === 'disliked' ? ' disliked' : '');
    }
  }
  
  // 10. Ambient Mode
  var ambientMode = false;
  function toggleAmbientMode() {
    ambientMode = !ambientMode;
    document.body.classList.toggle('ambient-mode', ambientMode);
    localStorage.setItem('ytAmbientMode', ambientMode);
    showShortcutToast(ambientMode ? 'Ambient mode on' : 'Ambient mode off');
  }
  
  // 11. Dark/Light Mode
  var lightMode = false;
  function toggleLightMode() {
    lightMode = !lightMode;
    document.body.classList.toggle('light-mode', lightMode);
    localStorage.setItem('ytLightMode', lightMode);
    showShortcutToast(lightMode ? 'Light mode' : 'Dark mode');
  }
  
  // 14. Stats for Nerds
  var statsVisible = false;
  function toggleStats() {
    statsVisible = !statsVisible;
    var panel = document.getElementById('statsPanel');
    if (panel) {
      panel.style.display = statsVisible ? 'block' : 'none';
      if (statsVisible) updateStats();
    }
    showShortcutToast(statsVisible ? 'Stats on' : 'Stats off');
  }
  
  function updateStats() {
    var player = document.getElementById('videoPlayer');
    if (!player || !statsVisible) return;
    var panel = document.getElementById('statsPanel');
    if (!panel) return;
    
    var stats = {
      'Resolution': player.videoWidth + 'x' + player.videoHeight,
      'Current Time': fmtDur(player.currentTime),
      'Duration': fmtDur(player.duration),
      'Playback Speed': player.playbackRate + 'x',
      'Volume': Math.round(player.volume * 100) + '%',
      'Buffered': player.buffered.length > 0 ? fmtDur(player.buffered.end(player.buffered.length - 1)) : '0:00'
    };
    
    var html = '';
    for (var key in stats) {
      html += '<div class="stat-row"><span class="stat-label">' + key + '</span><span class="stat-value">' + stats[key] + '</span></div>';
    }
    panel.innerHTML = html;
  }
  
  // 16. Audio Only Mode
  var audioOnlyMode = false;
  function toggleAudioOnly() {
    audioOnlyMode = !audioOnlyMode;
    document.body.classList.toggle('audio-only-mode', audioOnlyMode);
    localStorage.setItem('ytAudioOnly', audioOnlyMode);
    showShortcutToast(audioOnlyMode ? 'Audio only on' : 'Audio only off');
  }
  
  // Download Video
  function downloadVideo(encodedUrl) {
    var url = decodeURIComponent(encodedUrl);
    showShortcutToast('Preparing download...');
    fetch('/api/download?url=' + encodeURIComponent(url))
      .then(function(r) {
        if (!r.ok) throw new Error('Download failed');
        return r.json();
      })
      .then(function(data) {
        if (data.url) {
          var a = document.createElement('a');
          a.href = data.url;
          a.download = (data.title || 'video') + '.' + (data.ext || 'mp4');
          a.target = '_blank';
          document.body.appendChild(a);
          a.click();
          document.body.removeChild(a);
          showShortcutToast('Download started');
        }
      })
      .catch(function(e) {
        showShortcutToast('Download failed: ' + e.message);
      });
  }
  
  // Show Subtitles
  function showSubtitles(encodedUrl) {
    var url = decodeURIComponent(encodedUrl);
    fetch('/api/subtitles?url=' + encodeURIComponent(url))
      .then(function(r) {
        if (!r.ok) throw new Error('No subtitles');
        return r.json();
      })
      .then(function(data) {
        var subs = data.subtitles || [];
        if (subs.length === 0) {
          showShortcutToast('No subtitles available');
          return;
        }
        // Find English or Thai subtitle
        var sub = subs.find(function(s) { return s.lang === 'en' || s.lang === 'th'; }) || subs[0];
        if (sub && sub.url) {
          var player = document.getElementById('videoPlayer');
          if (player) {
            // Add subtitle track
            var track = document.createElement('track');
            track.kind = 'subtitles';
            track.label = sub.lang;
            track.srclang = sub.lang;
            track.src = sub.url;
            track.default = true;
            player.appendChild(track);
            showShortcutToast('Subtitles: ' + sub.lang);
          }
        }
      })
      .catch(function(e) {
        showShortcutToast('No subtitles available');
      });
  }
  
  // Expose new functions
  window.downloadVideo = downloadVideo;
  window.showSubtitles = showSubtitles;
  window.toggleSpeedMenu = toggleSpeedMenu;
  
  // Equalizer
  var equalizerVisible = false;
  var eqValues = [0, 0, 0];
  
  function toggleEqualizer() {
    equalizerVisible = !equalizerVisible;
    var panel = document.getElementById('equalizerPanel');
    if (panel) {
      panel.style.display = equalizerVisible ? 'block' : 'none';
    }
    showShortcutToast(equalizerVisible ? 'Equalizer on' : 'Equalizer off');
  }
  
  function setEQ(band, value) {
    eqValues[band] = parseInt(value);
    // Note: Web Audio API EQ would require more complex implementation
    // This is a placeholder for future enhancement
    showShortcutToast('EQ adjusted');
  }
  
  window.toggleEqualizer = toggleEqualizer;
  window.setEQ = setEQ;
  window.setSpeed = setSpeed;
  window.togglePiP = togglePiP;
  window.toggleLoop = toggleLoop;
  window.toggleMiniPlayer = toggleMiniPlayer;
  window.addToWatchLater = addToWatchLater;
  window.toggleLike = toggleLike;
  window.toggleDislike = toggleDislike;
  window.toggleAmbientMode = toggleAmbientMode;
  window.toggleLightMode = toggleLightMode;
  window.toggleStats = toggleStats;
  window.toggleAudioOnly = toggleAudioOnly;

  // Expose functions to global scope for onclick handlers
  window.toggleQualityMenu = toggleQualityMenu;
  window.selectQuality = selectQuality;
  window.shareVideo = shareVideo;
  window.toggleSubscribe = toggleSubscribe;
  window.toggleTheatreMode = toggleTheatreMode;

  // Close quality menu on click outside
  document.addEventListener('click', function(e) {
    if (qualityMenuOpen && !e.target.closest('.quality-dropdown-container')) {
      var menu = document.getElementById('qualityMenu');
      if (menu) menu.style.display = 'none';
      qualityMenuOpen = false;
    }
  });

  // ===== Keyboard Shortcuts =====
  function handleKeydown(e) {
    // Ignore if in input/textarea/select
    var tag = e.target.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

    var player = document.getElementById('videoPlayer');
    if (!player) return;

    var key = e.key;
    var ctrl = e.ctrlKey || e.metaKey;

    // Space / k = play/pause
    if (key === ' ' || key === 'k') {
      e.preventDefault();
      if (player.paused) {
        player.play().catch(function() {});
        showShortcutToast('Play');
      } else {
        player.pause();
        showShortcutToast('Pause');
      }
      return;
    }

    // j = seek -10s
    if (key === 'j' && !ctrl) {
      e.preventDefault();
      player.currentTime = Math.max(0, player.currentTime - 10);
      showShortcutToast('Jump back 10s');
      return;
    }

    // l = seek +10s
    if (key === 'l' && !ctrl) {
      e.preventDefault();
      player.currentTime = Math.min(player.duration || 0, player.currentTime + 10);
      showShortcutToast('Jump forward 10s');
      return;
    }

    // ArrowLeft = seek -5s
    if (key === 'ArrowLeft') {
      e.preventDefault();
      player.currentTime = Math.max(0, player.currentTime - 5);
      showShortcutToast('Rewind 5s');
      return;
    }

    // ArrowRight = seek +5s
    if (key === 'ArrowRight') {
      e.preventDefault();
      player.currentTime = Math.min(player.duration || 0, player.currentTime + 5);
      showShortcutToast('Forward 5s');
      return;
    }

    // f = fullscreen
    if (key === 'f' && !ctrl) {
      e.preventDefault();
      if (document.fullscreenElement) {
        document.exitFullscreen().catch(function() {});
        showShortcutToast('Exit fullscreen');
      } else {
        document.documentElement.requestFullscreen().catch(function() {});
        showShortcutToast('Fullscreen');
      }
      return;
    }

    // m = mute toggle
    if (key === 'm' && !ctrl) {
      e.preventDefault();
      player.muted = !player.muted;
      showShortcutToast(player.muted ? 'Muted' : 'Unmuted');
      showVolumeOSD(player.muted ? 0 : Math.round((player.volume || 0) * 100));
      return;
    }

    // t = theatre mode toggle
    if (key === 't' && !ctrl) {
      e.preventDefault();
      toggleTheatreMode();
      return;
    }

    // +/- = volume
    if (key === '=' || key === '+') {
      e.preventDefault();
      player.volume = Math.min(1, (player.volume || 0) + 0.1);
      showVolumeOSD(Math.round(player.volume * 100));
      return;
    }
    if (key === '-') {
      e.preventDefault();
      player.volume = Math.max(0, (player.volume || 0) - 0.1);
      showVolumeOSD(Math.round(player.volume * 100));
      return;
    }

    // 0-9 = seek to percentage
    var num = parseInt(key, 10);
    if (!isNaN(num) && num >= 0 && num <= 9 && !ctrl) {
      e.preventDefault();
      if (player.duration && isFinite(player.duration)) {
        player.currentTime = (num / 10) * player.duration;
      }
      showShortcutToast('Seek to ' + (num * 10) + '%');
      return;
    }
  }

  // ===== Search =====
  function performSearch() {
    var q = searchInput.value.trim();
    if (q) {
      window.location.hash = '#/?q=' + encodeURIComponent(q);
    }
  }

  // ===== Subscriptions Page =====
  function renderSubscriptions() {
    var subs = getSubscriptions();
    if (subs.length === 0) {
      mainContent.innerHTML = '<div class="section-title">Subscriptions</div>' +
        '<div class="empty-state">' +
          '<div class="empty-icon"><span class="material-icons" style="font-size:48px;color:#555">subscriptions</span></div>' +
          '<p>No subscriptions yet. Subscribe to channels from the watch page to see their videos here.</p>' +
        '</div>';
      return;
    }

    mainContent.innerHTML = '<div class="section-title">Subscriptions</div><div id="subscriptionsContent"></div>';

    var container = document.getElementById('subscriptionsContent');
    if (!container) return;

    container.innerHTML = '<div class="loading-spinner"><div class="spinner"></div></div>';

    var fetches = [];
    for (var i = 0; i < subs.length; i++) {
      fetches.push(
        (function(ch) {
          return fetch('/api/search?q=' + encodeURIComponent(ch))
            .then(function(r) { return r.json(); })
            .then(function(data) { return { channel: ch, results: data.results || [] }; })
            .catch(function() { return { channel: ch, results: [] }; });
        })(subs[i].channel)
      );
    }

    Promise.all(fetches)
      .then(function(channelResults) {
        var html = '';
        for (var i = 0; i < channelResults.length; i++) {
          var ch = channelResults[i].channel;
          var videos = channelResults[i].results;
          html += '<div class="subscription-channel">' +
            '<div class="subscription-channel-title">' +
              '<span class="material-icons">subscriptions</span> ' +
              esc(ch) +
              ' <button class="subscribe-btn subscribed" style="font-size:12px;padding:4px 12px;margin-left:8px" onclick="unsubscribeChannel(\'' + esc(ch).replace(/'/g,"\'") + '\')">' +
                '<span class="sub-icon material-icons">notifications</span> Subscribed' +
              '</button>' +
            '</div>';
          if (videos.length === 0) {
            html += '<div style="color:#555;padding:8px 0;font-size:14px">No videos found for this channel.</div>';
          } else {
            html += '<div class="video-grid">';
            for (var j = 0; j < Math.min(videos.length, 8); j++) {
              var v = videos[j];
              var vu = encodeURIComponent(v.url);
              var thumb = v.thumbnail || '';
              var dur = fmtDur(v.duration);
              html += '<div class="video-card" onclick="window.location.hash=\'#/watch?url=' + vu + '\'\">' +
                '<div class="card-thumb">';
              if (thumb) {
                html += '<img src="' + thumb.replace(/"/g,'&quot;') + '" alt="" loading="lazy" onerror="this.parentNode.innerHTML=\'<div class=thumb-placeholder><span class=material-icons style=font-size:32px;color:#555>movie</span></div>\'\">';
              } else {
                html += '<div class="thumb-placeholder"><span class="material-icons" style="font-size:32px;color:#555">movie</span></div>';
              }
              if (dur) {
                html += '<span class="card-duration">' + dur + '</span>';
              }
              html += '</div>' +
                '<div class="card-info">' +
                '<div class="card-info-content">' +
                '<div class="card-title">' + esc(v.title) + '</div>' +
                '</div></div></div>';
            }
            html += '</div>';
          }
          html += '</div>';
        }
        container.innerHTML = html;
      })
      .catch(function(e) {
        container.innerHTML = '<div class="error-banner">' + esc(e.message) + '</div>';
      });
  }

  function unsubscribeChannel(channel) {
    if (!channel) return;
    var subs = getSubscriptions();
    for (var i = 0; i < subs.length; i++) {
      if (subs[i].channel.toLowerCase() === channel.toLowerCase()) {
        subs.splice(i, 1);
        break;
      }
    }
    saveSubscriptions(subs);
    renderSubscriptions();
    showShortcutToast('Unsubscribed from ' + channel);
  }

  // ===== Event Listeners =====
  searchBtn.addEventListener('click', performSearch);
  searchInput.addEventListener('keydown', function(e) {
    if (e.key === 'Enter') performSearch();
  });

  sidebarItems.forEach(function(item) {
    item.addEventListener('click', function() {
      var route = this.getAttribute('data-route');
      window.location.hash = '#' + route;
    });
  });

  window.addEventListener('hashchange', router);
  document.addEventListener('keydown', handleKeydown);

  // ===== Initialize =====
  router();
  })();
