"""
No Ads YouTube — personal web app
Proxies YouTube video streams through local server, no ads, no tracking.
"""

import re, asyncio, time
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, HTMLResponse
import yt_dlp
import httpx

app = FastAPI(title="No Ads YouTube")

# Stream URL cache: {url: (expiry, stream_url)}
_stream_cache = {}

def get_cached_stream_url(video_url: str, format_spec: str = None, force_refresh: bool = False) -> str:
    """Get stream URL from cache or yt-dlp. Cache for 30 seconds."""
    cache_key = f"{video_url}::{format_spec or 'default'}"
    now = time.time()
    
    if not force_refresh:
        cached = _stream_cache.get(cache_key)
        if cached and cached[0] > now:
            return cached[1]
    
    # Try multiple format specs with retry - prioritize formats with both video+audio
    formats_to_try = []
    if format_spec:
        formats_to_try = [format_spec]
    else:
        formats_to_try = [
            "best[ext=mp4][vcodec!=none][acodec!=none]",  # MP4 with both video+audio
            "18",  # Format 18: 360p MP4 with audio (always has both)
            "best[ext=webm][vcodec!=none][acodec!=none]",  # WebM with both
            "best[vcodec!=none][acodec!=none]",  # Any container with both
            "best[ext=mp4]",  # MP4 (may be DASH)
            "best",  # Best quality (may be DASH)
        ]
    
    opts_base = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": False,
        "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    }
    
    stream_url = None
    last_error = None
    for fmt in formats_to_try:
        try:
            opts = {**opts_base, "format": fmt}
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(video_url, download=False)
                stream_url = info.get("url")
                
                # Check if this format has both video and audio
                vcodec = info.get("vcodec", "none")
                acodec = info.get("acodec", "none")
                
                if stream_url and vcodec != "none" and acodec != "none":
                    # Perfect - has both video and audio
                    break
                elif stream_url:
                    # Has URL but may be DASH (video-only or audio-only)
                    # Check requested_formats for merged format
                    req_fmts = info.get("requested_formats", [])
                    if len(req_fmts) >= 2:
                        # DASH format - need to find one with both
                        # Skip this and try next format spec
                        stream_url = None
                        continue
                    else:
                        # Single format with both codecs
                        break
                else:
                    # No URL, try to get from formats list
                    formats = info.get("formats", [])
                    # Find format with both video and audio
                    for f in reversed(formats):
                        if f.get("vcodec") and f.get("vcodec") != "none" and f.get("acodec") and f.get("acodec") != "none":
                            stream_url = f.get("url")
                            break
                    if stream_url:
                        break
        except Exception as e:
            last_error = e
            print(f"Format {fmt} failed: {e}")
            continue
    
    if stream_url:
        _stream_cache[cache_key] = (now + 30, stream_url)  # 30s cache
    elif last_error:
        raise last_error
    
    return stream_url

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,user-scalable=no,viewport-fit=cover">
<meta name="theme-color" content="#0f0f0f">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="No Ads">
<meta name="mobile-web-app-capable" content="yes">
<link rel="manifest" href="/manifest.json">
<title>No Ads YouTube</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">
<link href="https://fonts.googleapis.com/icon?family=Material+Icons" rel="stylesheet">
<style>
*,*::before,*::after{margin:0;padding:0;box-sizing:border-box}
html,body{height:100%}
body{font-family:'Roboto',Arial,sans-serif;background:#0f0f0f;color:#fff;overflow-x:hidden}

/* Header */
.header{position:fixed;top:0;left:0;right:0;height:56px;background:#0f0f0f;display:flex;align-items:center;justify-content:space-between;padding:0 16px;z-index:1000;border-bottom:1px solid #272727}
.header-left{display:flex;align-items:center;gap:12px}
.hamburger{background:none;border:none;color:#fff;font-size:20px;cursor:pointer;width:40px;height:40px;border-radius:50%;display:flex;align-items:center;justify-content:center;transition:background .2s}
.hamburger:hover{background:#272727}
.logo{display:flex;align-items:center;cursor:pointer;text-decoration:none;user-select:none}
.logo-icon{color:#ff0000;font-size:28px;margin-right:4px}
.logo-text{color:#fff;font-size:20px;font-weight:700;letter-spacing:-.5px}

.header-center{flex:1;display:flex;justify-content:center;max-width:640px;margin:0 24px}
.search-container{display:flex;width:100%;max-width:600px}
.search-container input{flex:1;height:40px;padding:0 16px;background:#121212;border:1px solid #303030;border-right:none;border-radius:20px 0 0 20px;color:#fff;font-size:16px;font-family:'Roboto',sans-serif;outline:none}
.search-container input:focus{border-color:#1c62b9}
.search-container button{width:64px;height:40px;background:#222;border:1px solid #303030;border-left:none;border-radius:0 20px 20px 0;color:#fff;font-size:16px;cursor:pointer;display:flex;align-items:center;justify-content:center;transition:background .2s}
.search-container button:hover{background:#333}

.header-right{display:flex;align-items:center;gap:8px}
.user-icon{width:32px;height:32px;border-radius:50%;background:#272727;border:none;color:#fff;font-size:14px;cursor:pointer;display:flex;align-items:center;justify-content:center;transition:background .2s}
.user-icon:hover{background:#3f3f3f}

/* App Layout */
.app-container{display:flex;padding-top:56px;min-height:100vh}

/* Sidebar */
.sidebar{position:fixed;left:0;top:56px;bottom:0;width:240px;background:#0f0f0f;overflow-y:auto;padding:12px 0;z-index:900}
.sidebar::-webkit-scrollbar{width:4px}
.sidebar::-webkit-scrollbar-thumb{background:#555;border-radius:2px}
.sidebar-item{display:flex;align-items:center;gap:20px;padding:10px 24px;cursor:pointer;font-size:14px;color:#ddd;transition:background .15s;white-space:nowrap;border:none;background:none;width:100%;text-align:left;font-family:'Roboto',sans-serif}
.sidebar-item:hover{background:#272727}
.sidebar-item.active{background:#272727;color:#fff;font-weight:500}
.sidebar-item .sicon{font-size:18px;width:24px;text-align:center;flex-shrink:0}

/* Main Content */
.main-content{flex:1;margin-left:240px;padding:24px;min-height:calc(100vh - 56px)}

/* Video Grid */
.video-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:16px}
@media(max-width:1200px){.video-grid{grid-template-columns:repeat(3,1fr)}}
@media(max-width:900px){.video-grid{grid-template-columns:repeat(2,1fr)}}
@media(max-width:600px){.video-grid{grid-template-columns:1fr}}

.video-card{cursor:pointer;transition:transform .2s ease;border-radius:12px;overflow:hidden}
.video-card:hover{transform:scale(1.02)}
.card-thumb{position:relative;width:100%;aspect-ratio:16/9;background:#222;border-radius:12px;overflow:hidden}
.card-thumb img{width:100%;height:100%;object-fit:cover;transition:transform .3s ease;display:block}
.video-card:hover .card-thumb img{transform:scale(1.05)}
.card-duration{position:absolute;bottom:4px;right:4px;background:rgba(0,0,0,.8);color:#fff;font-size:12px;padding:2px 4px;border-radius:4px;font-weight:500;letter-spacing:.3px}
.thumb-placeholder{width:100%;height:100%;display:flex;align-items:center;justify-content:center;font-size:32px;color:#555}
.card-info{padding:8px 4px;display:flex;gap:12px}
.card-avatar{width:36px;height:36px;border-radius:50%;overflow:hidden;flex-shrink:0;background:#272727}
.card-avatar img{width:100%;height:100%;object-fit:cover}
.card-info-content{flex:1;min-width:0}
.card-title{font-size:14px;font-weight:500;line-height:1.4;max-height:2.8em;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;color:#f1f1f1;margin-bottom:4px;word-break:break-word}
.card-channel{font-size:12px;color:#aaa}
.channel-name{cursor:pointer;transition:color .15s}
.channel-name:hover{color:#fff}
.card-meta{font-size:12px;color:#aaa;margin-top:2px}

/* Watch Page */
.watch-container{display:flex;gap:24px;max-width:100%;padding:24px}
.watch-main{flex:1;min-width:0}
.watch-sidebar{width:400px;flex-shrink:0}
@media(max-width:1000px){.watch-container{flex-direction:column}.watch-sidebar{width:100%}}

.player-container{width:100%;aspect-ratio:16/9;background:#000;border-radius:12px;overflow:hidden;margin-bottom:16px;position:relative}
.player-container video{width:100%;height:100%;display:block;outline:none}

.video-info-section{padding:0 4px}
.video-info-title{font-size:20px;font-weight:700;margin-bottom:12px;color:#f1f1f1;line-height:1.3}
.video-info-channel-row{display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;flex-wrap:wrap;gap:12px}
.channel-info-left{display:flex;align-items:center;gap:12px}
.channel-avatar-large{width:40px;height:40px;border-radius:50%;overflow:hidden;background:#272727;flex-shrink:0}
.channel-avatar-large img{width:100%;height:100%;object-fit:cover}
.channel-details{display:flex;flex-direction:column;gap:2px}
.channel-name-large{font-size:14px;font-weight:500;color:#f1f1f1;display:flex;align-items:center;gap:4px}
.verified-icon{font-size:14px;color:#aaa}
.channel-subs{font-size:12px;color:#aaa}
.video-actions-row{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px}
.action-buttons-left,.action-buttons-right{display:flex;align-items:center;gap:8px}
.video-action-btn{display:flex;align-items:center;gap:6px;padding:8px 16px;background:#272727;border:none;border-radius:20px;color:#fff;font-size:14px;cursor:pointer;transition:background .2s;font-family:'Roboto',sans-serif}
.video-action-btn:hover{background:#3f3f3f}

/* Related */
.section-title{font-size:20px;font-weight:700;margin-bottom:16px;color:#f1f1f1}
.related-list{display:flex;flex-direction:column;gap:12px}
.related-card{display:flex;gap:12px;cursor:pointer;transition:background .15s;border-radius:8px;padding:8px}
.related-card:hover{background:#272727}
.related-thumb{width:240px;height:135px;flex-shrink:0;background:#222;border-radius:8px;overflow:hidden;position:relative}
.related-thumb img{width:100%;height:100%;object-fit:cover;display:block}
.related-info{flex:1;min-width:0}
.related-title{font-size:14px;font-weight:500;line-height:1.3;max-height:2.6em;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;color:#f1f1f1;margin-bottom:4px;word-break:break-word}
.related-channel{font-size:12px;color:#aaa}
.related-meta{font-size:12px;color:#aaa}

/* Loading */
.loading-spinner{display:flex;justify-content:center;align-items:center;padding:60px 0;width:100%}
.spinner{width:40px;height:40px;border:4px solid #333;border-top-color:#ff0000;border-radius:50%;animation:spin .8s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}

/* Error */
.error-banner{background:#2a0000;color:#ff4444;padding:12px 16px;border-radius:8px;margin-bottom:16px;font-size:14px;line-height:1.4}

/* Empty State */
.empty-state{text-align:center;padding:80px 20px;color:#555;width:100%}
.empty-state .empty-icon{font-size:48px;margin-bottom:16px}
.empty-state p{font-size:16px;line-height:1.5}

/* Up Next Overlay for auto-play */
.upnext-overlay{position:absolute;bottom:12px;right:12px;background:rgba(0,0,0,.85);border-radius:8px;padding:12px 16px;display:none;flex-direction:column;gap:6px;z-index:100;max-width:280px;backdrop-filter:blur(8px);border:1px solid rgba(255,255,255,.1)}
.upnext-content{display:flex;flex-direction:column;gap:4px}
.upnext-label{font-size:11px;color:#aaa;text-transform:uppercase;letter-spacing:.5px;font-weight:500}
.upnext-title{font-size:13px;font-weight:500;color:#fff;line-height:1.3;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.upnext-countdown{font-size:12px;color:#ff4444;font-weight:500}
.upnext-cancel{background:#333;border:none;color:#fff;padding:4px 12px;border-radius:4px;cursor:pointer;font-size:12px;font-family:'Roboto',sans-serif;transition:background .2s;margin-top:4px;align-self:flex-start}
.upnext-cancel:hover{background:#555}

/* Keyboard shortcut toast */
.shortcut-toast{position:fixed;bottom:80px;left:50%;transform:translateX(-50%);background:rgba(0,0,0,.85);color:#fff;padding:8px 20px;border-radius:8px;font-size:14px;z-index:9999;pointer-events:none;opacity:0;transition:opacity .3s;backdrop-filter:blur(4px);border:1px solid rgba(255,255,255,.1)}
.shortcut-toast.show{opacity:1}
.volume-osd{position:fixed;bottom:120px;left:50%;transform:translateX(-50%);background:rgba(0,0,0,.8);backdrop-filter:blur(8px);border:1px solid rgba(255,255,255,.15);border-radius:16px;padding:16px 24px;display:flex;flex-direction:column;align-items:center;gap:8px;z-index:9999;min-width:100px;transition:opacity .25s}
.volume-osd .vol-icon{font-size:36px;color:#fff}
.volume-osd .vol-pct{font-size:28px;font-weight:700;color:#fff;line-height:1}

/* Theatre mode */
.theatre-mode .player-container{max-width:75vw;margin:0 auto;border-radius:0}
.theatre-mode .watch-main{background:#000;padding:24px 0 0 0;margin:-24px -24px 0 -24px;width:calc(100% + 48px)}

/* Video description panel */
.video-description{background:#272727;border-radius:12px;padding:12px 16px;margin-bottom:16px;font-size:14px;line-height:1.5;color:#ddd;cursor:pointer;position:relative}
.video-description .desc-text{white-space:pre-wrap;word-wrap:break-word;overflow:hidden}
.video-description.collapsed .desc-text{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;max-height:3em}
.video-description .desc-toggle{color:#aaa;font-size:12px;font-weight:500;margin-top:6px;display:inline-block;cursor:pointer}
.video-description .desc-toggle:hover{color:#fff}

/* Channel search */
.channel-link{cursor:pointer;display:inline-flex;align-items:center;gap:4px;font-size:14px;color:#aaa;transition:color .2s}
.channel-link:hover{color:#fff}
.channel-link .channel-search-icon{font-size:16px;opacity:0;transition:opacity .2s}
.channel-link:hover .channel-search-icon{opacity:.7}

/* Subscribe button */
.subscribe-btn{display:inline-flex;align-items:center;gap:6px;padding:8px 16px;border-radius:20px;border:none;font-size:14px;font-weight:500;cursor:pointer;font-family:'Roboto',sans-serif;transition:all .2s}
.subscribe-btn.not-subscribed{background:#fff;color:#0f0f0f}
.subscribe-btn.not-subscribed:hover{background:#ddd}
.subscribe-btn.subscribed{background:#272727;color:#fff}
.subscribe-btn.subscribed:hover{background:#3f3f3f}
.subscribe-btn .sub-icon{font-size:18px}

/* Share toast */
.share-toast{position:fixed;bottom:40px;left:50%;transform:translateX(-50%);background:#333;color:#fff;padding:10px 24px;border-radius:24px;font-size:14px;z-index:9999;opacity:0;transition:opacity .3s;pointer-events:none}
.share-toast.show{opacity:1}

/* Subscriptions page */
.subscription-channel{background:#272727;border-radius:12px;padding:16px;margin-bottom:16px}
.subscription-channel-title{font-size:18px;font-weight:500;margin-bottom:12px;display:flex;align-items:center;gap:8px}

/* Quality selector dropdown */
.quality-dropdown-container{position:relative;display:inline-block}
.quality-menu{position:absolute;bottom:100%;right:0;background:#212121;border:1px solid #383838;border-radius:12px;padding:8px 0;min-width:200px;z-index:999;box-shadow:0 4px 12px rgba(0,0,0,.5);margin-bottom:8px;display:none}
.quality-menu-header{padding:8px 16px;font-size:13px;color:#aaa;text-transform:uppercase;letter-spacing:.5px;border-bottom:1px solid #383838;user-select:none}
.quality-option{padding:10px 16px;font-size:14px;color:#eee;cursor:pointer;display:flex;align-items:center;justify-content:space-between;transition:background .15s;user-select:none}
.quality-option:hover{background:#383838}
.quality-option.active{color:#3ea6ff}
.quality-option .qcheck{visibility:hidden}
.quality-option.active .qcheck{visibility:visible}

/* Premium Features CSS */

/* Playback Speed Menu */
.speed-menu{position:absolute;bottom:100%;right:0;background:#212121;border:1px solid #383838;border-radius:12px;padding:8px 0;min-width:160px;z-index:999;box-shadow:0 4px 12px rgba(0,0,0,.5);margin-bottom:8px;display:none}
.speed-menu-header{padding:8px 16px;font-size:13px;color:#aaa;text-transform:uppercase;letter-spacing:.5px;border-bottom:1px solid #383838}
.speed-option{padding:10px 16px;font-size:14px;color:#eee;cursor:pointer;display:flex;align-items:center;justify-content:space-between;transition:background .15s}
.speed-option:hover{background:#383838}
.speed-option.active{color:#3ea6ff}
.speed-option .scheck{visibility:hidden}
.speed-option.active .scheck{visibility:visible}

/* Mini Player */
.mini-player{position:fixed;bottom:20px;right:20px;width:320px;height:180px;background:#000;border-radius:12px;overflow:hidden;box-shadow:0 8px 24px rgba(0,0,0,.6);z-index:9999;display:none}
.mini-player video{width:100%;height:100%}
.mini-player-close{position:absolute;top:8px;right:8px;background:rgba(0,0,0,.7);border:none;color:#fff;width:28px;height:28px;border-radius:50%;cursor:pointer;display:flex;align-items:center;justify-content:center;font-size:16px}
.mini-player-close:hover{background:rgba(255,255,255,.2)}

/* Ambient Mode */
.ambient-mode .player-container{position:relative}
.ambient-mode .player-container::before{content:'';position:absolute;top:-50%;left:-50%;right:-50%;bottom:-50%;background:inherit;filter:blur(80px) brightness(0.6);z-index:-1;opacity:0.7;pointer-events:none}

/* Watch Later / Like / Dislike */
.video-action-btn.liked{background:#3ea6ff;color:#0f0f0f}
.video-action-btn.disliked{background:#ff4444;color:#fff}

/* Description Expand */
.video-description-full{background:#272727;border-radius:12px;padding:16px;margin-bottom:16px}
.video-description-full .desc-title{font-size:14px;font-weight:500;margin-bottom:8px;color:#f1f1f1}
.video-description-full .desc-text{font-size:14px;line-height:1.6;color:#ddd;white-space:pre-wrap;word-wrap:break-word}
.video-description-full .desc-toggle{color:#aaa;font-size:12px;font-weight:500;margin-top:8px;cursor:pointer;display:inline-block}
.video-description-full .desc-toggle:hover{color:#fff}

/* Stats for Nerds */
.stats-panel{position:absolute;bottom:60px;left:12px;background:rgba(0,0,0,.9);border:1px solid rgba(255,255,255,.2);border-radius:8px;padding:12px 16px;font-size:12px;color:#fff;z-index:100;display:none;min-width:280px}
.stats-panel .stat-row{display:flex;justify-content:space-between;margin-bottom:4px}
.stats-panel .stat-label{color:#aaa}
.stats-panel .stat-value{color:#fff;font-weight:500}

/* Chapter Markers */
.chapter-marker{position:absolute;top:0;bottom:0;width:3px;background:#ff0000;z-index:10;cursor:pointer}
.chapter-marker:hover{width:5px;background:#ff4444}

/* Audio Only Mode */
.audio-only-mode .player-container video{display:none}
.audio-only-mode .player-container::after{content:'🎵';position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);font-size:64px;opacity:0.3}

/* Equalizer */
.equalizer-panel{position:absolute;bottom:60px;right:12px;background:rgba(0,0,0,.9);border:1px solid rgba(255,255,255,.2);border-radius:8px;padding:16px;z-index:100;display:none}
.equalizer-panel .eq-band{display:flex;align-items:center;gap:8px;margin-bottom:8px}
.equalizer-panel .eq-band label{width:60px;font-size:12px;color:#aaa}
.equalizer-panel .eq-band input[type=range]{flex:1}

/* Dark/Light Mode */
.light-mode{background:#fff!important;color:#0f0f0f!important}
.light-mode .header{background:#fff;border-bottom-color:#e5e5e5}
.light-mode .sidebar{background:#fff}
.light-mode .sidebar-item{color:#0f0f0f}
.light-mode .sidebar-item:hover,.light-mode .sidebar-item.active{background:#f2f2f2}
.light-mode .video-action-btn{background:#f2f2f2;color:#0f0f0f}
.light-mode .video-action-btn:hover{background:#e5e5e5}
.light-mode .video-info-title{color:#0f0f0f}
.light-mode .video-info-channel{color:#606060}
.light-mode .section-title{color:#0f0f0f}
.light-mode .card-title{color:#0f0f0f}
.light-mode .card-channel,.light-mode .card-meta{color:#606060}

/* Continue Watching Progress Bar */
.continue-progress{position:absolute;bottom:0;left:0;height:3px;background:#ff0000;z-index:10}

/* ===== MOBILE RESPONSIVE ===== */

/* Sidebar overlay */
.sidebar-overlay{position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,.6);z-index:950;opacity:0;pointer-events:none;transition:opacity .3s}
.sidebar-overlay.active{opacity:1;pointer-events:auto}

/* Bottom Navigation */
.bottom-nav{display:none;position:fixed;bottom:0;left:0;right:0;height:56px;background:#0f0f0f;border-top:1px solid #272727;z-index:1000;justify-content:space-around;align-items:center;padding:0 8px}
.bottom-nav-item{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;padding:6px 12px;border:none;background:none;color:#aaa;font-size:10px;cursor:pointer;font-family:'Roboto',sans-serif;transition:color .2s;min-width:56px}
.bottom-nav-item .bn-icon{font-size:22px}
.bottom-nav-item.active{color:#fff}
.bottom-nav-item:hover{color:#fff}

/* Touch seek indicators */
.seek-indicator{position:absolute;top:0;bottom:0;width:40%;display:flex;align-items:center;justify-content:center;z-index:50;pointer-events:none;opacity:0;transition:opacity .2s}
.seek-indicator.left{left:0}
.seek-indicator.right{right:0}
.seek-indicator.show{opacity:1}
.seek-indicator-inner{background:rgba(0,0,0,.7);border-radius:50%;width:60px;height:60px;display:flex;align-items:center;justify-content:center;backdrop-filter:blur(4px)}
.seek-indicator-inner .material-icons{font-size:32px;color:#fff}
.seek-indicator-text{position:absolute;bottom:20%;font-size:13px;color:#fff;font-weight:500;background:rgba(0,0,0,.6);padding:2px 8px;border-radius:4px}

/* Mobile player controls overlay */
.player-touch-zone{position:absolute;top:0;left:0;right:0;bottom:60px;z-index:20}

@media(max-width:768px){
  /* Header */
  .header{padding:0 8px;height:48px}
  .header-center{margin:0 8px}
  .search-container input{height:36px;font-size:14px;padding:0 12px;border-radius:18px}
  .search-container button{width:48px;height:36px;border-radius:0 18px 18px 0}
  .logo-text{font-size:16px}
  .logo-icon{font-size:24px!important}
  .header-right{gap:4px}
  .user-icon{width:28px;height:28px;font-size:12px}

  /* Sidebar becomes drawer */
  .sidebar{transform:translateX(-100%);transition:transform .3s ease;top:0;z-index:960;width:280px;padding-top:56px}
  .sidebar.open{transform:translateX(0)}

  /* Main content */
  .main-content{margin-left:0;padding:12px 8px 72px 8px;min-height:calc(100vh - 48px - 56px);padding-top:56px}

  /* Video grid */
  .video-grid{grid-template-columns:1fr!important;gap:12px}
  .card-info{padding:6px 2px}
  .card-title{font-size:14px}
  .card-avatar{display:none}

  /* Watch page */
  .watch-container{flex-direction:column;padding:8px 0;gap:12px}
  .watch-sidebar{width:100%}
  .player-container{border-radius:0;margin-bottom:8px}
  .video-info-section{padding:0 8px}
  .video-info-title{font-size:16px;margin-bottom:8px}
  .video-info-channel-row{gap:8px}
  .action-buttons-left,.action-buttons-right{gap:4px}
  .video-action-btn{padding:6px 10px;font-size:12px}
  .video-action-btn .material-icons{font-size:16px}
  .channel-avatar-large{width:32px;height:32px}
  .channel-name-large{font-size:13px}
  .channel-subs{font-size:11px}
  .subscribe-btn{padding:6px 12px;font-size:12px}

  /* Related videos */
  .related-card{padding:4px}
  .related-thumb{width:160px;height:90px}
  .related-title{font-size:13px}

  /* Bottom nav visible */
  .bottom-nav{display:flex}

  /* Sidebar items hidden on bottom nav pages */
  .sidebar-item[data-route="/history"]{display:none}

  /* Quality menu */
  .quality-menu{right:-8px;min-width:160px}

  /* Subscriptions page */
  .subscription-channel{padding:8px;margin-bottom:8px}
  .subscription-channel-title{font-size:14px}

  /* Description */
  .video-description{padding:8px 12px;font-size:13px}

  /* Up next overlay */
  .upnext-overlay{bottom:8px;right:8px;max-width:200px;padding:8px 12px}
  .upnext-title{font-size:12px}

  /* Mini player */
  .mini-player{width:200px;height:112px;bottom:64px;right:8px}

  /* Share toast */
  .share-toast{bottom:64px;font-size:13px}

  /* Shortcut toast */
  .shortcut-toast{bottom:72px;font-size:13px}

  /* Section title */
  .section-title{font-size:16px;margin-bottom:12px}

  /* Error banner */
  .error-banner{font-size:13px;padding:8px 12px}

  /* Empty state */
  .empty-state{padding:40px 16px}
  .empty-state p{font-size:14px}
}

@media(max-width:400px){
  .related-thumb{width:140px;height:78px}
  .video-action-btn{padding:4px 8px;font-size:11px;gap:4px}
  .video-action-btn span:not(.material-icons){display:none}
}

/* Landscape mobile */
@media(max-height:500px) and (orientation:landscape){
  .player-container{max-height:80vh}
  .bottom-nav{height:40px}
  .bottom-nav-item .bn-label{display:none}
  .bottom-nav-item{padding:4px 12px}
  .main-content{padding-bottom:48px}
}
</style>
</head>
<body>

<header class="header">
  <div class="header-left">
    <button class="hamburger" aria-label="Menu"><span class="material-icons">menu</span></button>
    <a class="logo" href="#/">
      <span class="logo-icon material-icons" style="font-size:28px">play_arrow</span>
      <span class="logo-text">No Ads</span>
    </a>
  </div>
  <div class="header-center">
    <div class="search-container">
      <input type="text" id="searchInput" placeholder="Search" autofocus>
      <button id="searchBtn" aria-label="Search"><span class="material-icons">search</span></button>
    </div>
  </div>
  <div class="header-right">
    <button class="user-icon" aria-label="User"><span class="material-icons">account_circle</span></button>
  </div>
</header>

<div class="app-container">
  <nav class="sidebar">
    <button class="sidebar-item active" data-route="/"><span class="sicon"><span class="material-icons">home</span></span> Home</button>
    <button class="sidebar-item" data-route="/trending"><span class="sicon"><span class="material-icons">whatshot</span></span> Trending</button>
    <button class="sidebar-item" data-route="/subscriptions"><span class="sicon"><span class="material-icons">subscriptions</span></span> Subscriptions</button>
    <button class="sidebar-item" data-route="/library"><span class="sicon"><span class="material-icons">video_library</span></span> Library</button>
    <button class="sidebar-item" data-route="/history"><span class="sicon"><span class="material-icons">history</span></span> History</button>
  </nav>
  <main class="main-content" id="mainContent">
  </main>
</div>

<div id="shortcutToast" class="shortcut-toast"></div>
<div id="volumeOsd" class="volume-osd" style="display:none"><span class="vol-icon" id="volIcon">volume_up</span><span class="vol-pct" id="volPct">100</span></div>
<div id="shareToast" class="share-toast">Link copied!</div>
<script>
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

    function timeAgo(uploadDate){
      if(!uploadDate) return '';
      // uploadDate format: YYYYMMDD
      const year = parseInt(uploadDate.substring(0, 4));
      const month = parseInt(uploadDate.substring(4, 6)) - 1;
      const day = parseInt(uploadDate.substring(6, 8));
      const uploadTime = new Date(year, month, day).getTime();
      const now = Date.now();
      const diffMs = now - uploadTime;
      const diffSec = Math.floor(diffMs / 1000);
      const diffMin = Math.floor(diffSec / 60);
      const diffHour = Math.floor(diffMin / 60);
      const diffDay = Math.floor(diffHour / 24);
      const diffWeek = Math.floor(diffDay / 7);
      const diffMonth = Math.floor(diffDay / 30);
      const diffYear = Math.floor(diffDay / 365);

      if(diffYear > 0) return diffYear + ' year' + (diffYear > 1 ? 's' : '') + ' ago';
      if(diffMonth > 0) return diffMonth + ' month' + (diffMonth > 1 ? 's' : '') + ' ago';
      if(diffWeek > 0) return diffWeek + ' week' + (diffWeek > 1 ? 's' : '') + ' ago';
      if(diffDay > 0) return diffDay + ' day' + (diffDay > 1 ? 's' : '') + ' ago';
      if(diffHour > 0) return diffHour + ' hour' + (diffHour > 1 ? 's' : '') + ' ago';
      if(diffMin > 0) return diffMin + ' minute' + (diffMin > 1 ? 's' : '') + ' ago';
      return 'just now';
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
      var ago = timeAgo(v.upload_date);
      if(ago) metaParts.push(ago);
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

    // Fetch video info
    fetch('/api/info?url=' + encodeURIComponent(url))
      .then(function(r) {
        if (!r.ok) throw new Error('Failed to load video info');
        return r.json();
      })
      .then(function(info) {
        var title = info.title || '';
        var channel = info.channel || '';
        var thumbnail = info.thumbnail || '';
        var duration = info.duration || 0;
        var description = info.description || '';
        var upload_date = info.upload_date || '';

        // Store for history
        videoDataMap[url] = { title: title, channel: channel, url: url };

        // Build video info HTML - YouTube style
        var infoHtml =
          '<div class="video-info-title">' + esc(title) + '</div>' +
          '<div class="video-info-channel-row">' +
            '<div class="channel-info-left">' +
              '<div class="channel-avatar-large"><img src="https://yt3.ggpht.com/a/default-user=s88" alt=""></div>' +
              '<div class="channel-details">' +
                '<div class="channel-name-large">' + esc(channel) + ' <span class="material-icons verified-icon">check_circle</span></div>' +
                '<div class="channel-subs">4.29 ล้าน คน' + (upload_date ? ' • ' + timeAgo(upload_date) : '') + '</div>' +
              '</div>' +
            '</div>' +
            '<button class="subscribe-btn not-subscribed" id="subscribeBtn" data-channel="' + esc(channel) + '">ติดตาม</button>' +
          '</div>' +
          '<div class="video-actions-row">' +
            '<div class="action-buttons-left">' +
              '<button class="video-action-btn" id="likeBtn" onclick="toggleLike(\'' + encodeURIComponent(url) + '\')">' +
                '<span class="material-icons">thumb_up</span> <span id="likeCount">2.7 ล้าน</span>' +
              '</button>' +
              '<button class="video-action-btn" id="dislikeBtn" onclick="toggleDislike(\'' + encodeURIComponent(url) + '\')">' +
                '<span class="material-icons">thumb_down</span>' +
              '</button>' +
            '</div>' +
            '<div class="action-buttons-right">' +
              '<button class="video-action-btn" onclick="shareVideo()">' +
                '<span class="material-icons">share</span> แชร์' +
              '</button>' +
              '<button class="video-action-btn" onclick="addToWatchLater(\'' + encodeURIComponent(url) + '\',\'' + esc(title).replace(/'/g, "\'") + '\',\'' + esc(channel).replace(/'/g, "\'") + '\',\'' + (info.thumbnail || '') + '\')">' +
                '<span class="material-icons">bookmark</span> บันทึก' +
              '</button>' +
              '<div class="quality-dropdown-container">' +
                '<button class="video-action-btn" id="qualityBtn" onclick="toggleQualityMenu()">' +
                  '<span class="material-icons">settings</span>' +
                '</button>' +
                '<div class="quality-menu" id="qualityMenu">' +
                  '<div class="quality-menu-header">คุณภาพวิดีโอ</div>' +
                '</div>' +
              '</div>' +
            '</div>' +
          '</div>';

        var section = document.getElementById('videoInfoSection');
        if (section) section.innerHTML = infoHtml;

        // Update subscribe button state
        updateSubscribeBtn(channel);

        // Setup player with saved volume
        var player = document.getElementById('videoPlayer');
        if (player) {
          var savedVolume = localStorage.getItem('ytPlayerVolume');
          if (savedVolume !== null) {
            player.volume = parseFloat(savedVolume);
          } else {
            player.volume = 1;
          }

          // Volume change listener
          player.addEventListener('volumechange', function() {
            localStorage.setItem('ytPlayerVolume', player.volume);
            showVolumeOSD(Math.round(player.volume * 100));
          });

          // Build stream URL with saved quality
          var savedQuality = localStorage.getItem('ytQuality');
          var streamUrl = '/api/stream?url=' + encodeURIComponent(url);
          if (savedQuality && savedQuality !== 'auto') {
            streamUrl += '&format_id=' + encodeURIComponent(savedQuality);
          }
          player.src = streamUrl;
          player.load();

          // Restore playback speed
          var savedSpeed = parseFloat(localStorage.getItem('ytPlaybackSpeed')) || 1;
          player.playbackRate = savedSpeed;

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

          // Try autoplay after a short delay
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
      })
      .catch(function(e) {
        console.error('Video info error:', e);
        var section = document.getElementById('videoInfoSection');
        if (section) section.innerHTML = '<div class="error-banner">' + esc(e.message) + '</div>';
      });
  }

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

  // ===== MOBILE: Sidebar Drawer =====
  var sidebar = document.querySelector('.sidebar');
  var sidebarOverlay = document.getElementById('sidebarOverlay');
  var hamburger = document.querySelector('.hamburger');

  function openSidebar() {
    if (sidebar) sidebar.classList.add('open');
    if (sidebarOverlay) sidebarOverlay.classList.add('active');
    document.body.style.overflow = 'hidden';
  }

  function closeSidebar() {
    if (sidebar) sidebar.classList.remove('open');
    if (sidebarOverlay) sidebarOverlay.classList.remove('active');
    document.body.style.overflow = '';
  }

  window.closeSidebar = closeSidebar;

  if (hamburger) {
    hamburger.addEventListener('click', function() {
      if (sidebar && sidebar.classList.contains('open')) {
        closeSidebar();
      } else {
        openSidebar();
      }
    });
  }

  // Close sidebar when clicking a sidebar item on mobile
  sidebarItems.forEach(function(item) {
    item.addEventListener('click', function() {
      if (window.innerWidth <= 768) {
        closeSidebar();
      }
    });
  });

  // ===== MOBILE: Bottom Navigation =====
  var bottomNavItems = document.querySelectorAll('.bottom-nav-item');

  function bottomNavClick(el) {
    var route = el.getAttribute('data-route');
    window.location.hash = '#' + route;
  }
  window.bottomNavClick = bottomNavClick;

  function updateBottomNav(path) {
    bottomNavItems.forEach(function(item) {
      item.classList.remove('active');
      var route = item.getAttribute('data-route');
      if (route === '/' && (path === '#/' || path === '#')) {
        item.classList.add('active');
      } else if (route === '/trending' && path === '#/trending') {
        item.classList.add('active');
      } else if (route === '/subscriptions' && path === '#/subscriptions') {
        item.classList.add('active');
      } else if (route === '/library' && (path === '#/library' || path === '#/history')) {
        item.classList.add('active');
      }
    });
  }

  // Patch router to update bottom nav
  var origRouter = router;
  var _routerPatched = false;

  // Use MutationObserver on hash to sync bottom nav
  window.addEventListener('hashchange', function() {
    var hash = window.location.hash || '#/';
    var path = hash.split('?')[0];
    updateBottomNav(path);
  });

  // Initial bottom nav sync
  (function() {
    var hash = window.location.hash || '#/';
    var path = hash.split('?')[0];
    updateBottomNav(path);
  })();

  // ===== MOBILE: Touch Gestures on Player =====
  var lastTapTime = 0;
  var lastTapX = 0;
  var tapTimeout = null;

  function setupTouchGestures() {
    var playerContainer = document.querySelector('.player-container');
    if (!playerContainer) return;

    // Remove old listeners by replacing element (clean approach)
    playerContainer.addEventListener('touchend', handlePlayerTouch, { passive: false });
  }

  function handlePlayerTouch(e) {
    // Only on mobile
    if (window.innerWidth > 768) return;

    var player = document.getElementById('videoPlayer');
    if (!player) return;

    var now = Date.now();
    var touch = e.changedTouches[0];
    var rect = e.currentTarget.getBoundingClientRect();
    var tapX = touch.clientX - rect.left;
    var relX = tapX / rect.width; // 0 to 1

    // Double tap detection (within 300ms)
    if (now - lastTapTime < 300 && Math.abs(tapX - lastTapX) < 100) {
      e.preventDefault();
      clearTimeout(tapTimeout);

      if (relX < 0.35) {
        // Double tap left = seek -10s
        player.currentTime = Math.max(0, player.currentTime - 10);
        showSeekIndicator('left', -10);
      } else if (relX > 0.65) {
        // Double tap right = seek +10s
        player.currentTime = Math.min(player.duration || 0, player.currentTime + 10);
        showSeekIndicator('right', 10);
      } else {
        // Double tap center = play/pause
        if (player.paused) {
          player.play().catch(function() {});
        } else {
          player.pause();
        }
      }

      lastTapTime = 0; // Reset to prevent triple-tap
    } else {
      lastTapTime = now;
      lastTapX = tapX;

      // Single tap = toggle controls visibility (let default video controls handle it)
      tapTimeout = setTimeout(function() {
        // Single tap - do nothing special, native controls handle it
      }, 300);
    }
  }

  function showSeekIndicator(side, seconds) {
    var playerContainer = document.querySelector('.player-container');
    if (!playerContainer) return;

    // Remove existing indicators
    var existing = playerContainer.querySelectorAll('.seek-indicator');
    existing.forEach(function(el) { el.remove(); });

    var indicator = document.createElement('div');
    indicator.className = 'seek-indicator ' + side;
    indicator.innerHTML =
      '<div class="seek-indicator-inner">' +
        '<span class="material-icons">' + (side === 'left' ? 'replay_10' : 'forward_10') + '</span>' +
      '</div>' +
      '<div class="seek-indicator-text">' + Math.abs(seconds) + 's</div>';

    playerContainer.appendChild(indicator);
    indicator.classList.add('show');

    setTimeout(function() {
      indicator.classList.remove('show');
      setTimeout(function() { indicator.remove(); }, 200);
    }, 600);
  }

  // Setup touch gestures when watch page renders
  var origRenderWatch = renderWatch;
  // We'll use a MutationObserver to detect when videoPlayer appears
  var playerObserver = new MutationObserver(function(mutations) {
    var player = document.getElementById('videoPlayer');
    if (player) {
      setupTouchGestures();
    }
  });
  playerObserver.observe(mainContent, { childList: true, subtree: true });

  // ===== MOBILE: Swipe back gesture =====
  var swipeStartX = 0;
  var swipeStartY = 0;
  var swipeStartTime = 0;

  document.addEventListener('touchstart', function(e) {
    if (window.innerWidth > 768) return;
    var touch = e.touches[0];
    // Only start from left edge (back gesture)
    if (touch.clientX < 20) {
      swipeStartX = touch.clientX;
      swipeStartY = touch.clientY;
      swipeStartTime = Date.now();
    }
  }, { passive: true });

  document.addEventListener('touchend', function(e) {
    if (window.innerWidth > 768) return;
    if (swipeStartX > 20) return; // Not from edge

    var touch = e.changedTouches[0];
    var dx = touch.clientX - swipeStartX;
    var dy = Math.abs(touch.clientY - swipeStartY);
    var dt = Date.now() - swipeStartTime;

    // Swipe right from edge = go back
    if (dx > 80 && dy < 60 && dt < 400) {
      if (window.location.hash && window.location.hash !== '#/' && window.location.hash !== '#') {
        window.history.back();
      }
    }
    swipeStartX = 0;
  }, { passive: true });

  // ===== MOBILE: Prevent pull-to-refresh on player =====
  document.addEventListener('touchmove', function(e) {
    if (window.innerWidth > 768) return;
    var player = document.getElementById('videoPlayer');
    if (player && e.target.closest('.player-container')) {
      e.preventDefault();
    }
  }, { passive: false });

  // ===== PWA: Service Worker Registration =====
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(function(err) {
      console.log('SW registration failed:', err);
    });
  }

  })();
</script>

<div id="sidebarOverlay" class="sidebar-overlay" onclick="closeSidebar()"></div>

<nav class="bottom-nav" id="bottomNav">
  <button class="bottom-nav-item active" data-route="/" onclick="bottomNavClick(this)">
    <span class="bn-icon material-icons">home</span>
    <span class="bn-label">Home</span>
  </button>
  <button class="bottom-nav-item" data-route="/trending" onclick="bottomNavClick(this)">
    <span class="bn-icon material-icons">whatshot</span>
    <span class="bn-label">Trending</span>
  </button>
  <button class="bottom-nav-item" data-route="/subscriptions" onclick="bottomNavClick(this)">
    <span class="bn-icon material-icons">subscriptions</span>
    <span class="bn-label">Subs</span>
  </button>
  <button class="bottom-nav-item" data-route="/library" onclick="bottomNavClick(this)">
    <span class="bn-icon material-icons">video_library</span>
    <span class="bn-label">Library</span>
  </button>
</nav>

<div id="equalizerPanel" class="equalizer-panel">
  <div class="eq-band"><label>Bass</label><input type="range" min="-10" max="10" value="0" onchange="setEQ(0, this.value)"></div>
  <div class="eq-band"><label>Mid</label><input type="range" min="-10" max="10" value="0" onchange="setEQ(1, this.value)"></div>
  <div class="eq-band"><label>Treble</label><input type="range" min="-10" max="10" value="0" onchange="setEQ(2, this.value)"></div>
</div>
<div id="miniPlayer" class="mini-player">
  <button class="mini-player-close" onclick="toggleMiniPlayer()"><span class="material-icons">close</span></button>
  <video id="miniPlayerVideo" controls></video>
</div>
</body>
</html>"""


@app.get("/")
async def index():
    return HTMLResponse(content=HTML_PAGE)


@app.get("/api/info")
async def get_info(url: str):
    """Get video metadata (title, channel, thumbnail) from YouTube URL."""
    if not re.search(r'(youtube\.com|youtu\.be)', url):
        from fastapi import HTTPException
        raise HTTPException(400, "Not a valid YouTube URL")

    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return {
                "title": info.get("title", ""),
                "channel": info.get("channel") or info.get("uploader", ""),
                "thumbnail": info.get("thumbnail", ""),
                "duration": info.get("duration"),
                "description": info.get("description", ""),
                "upload_date": info.get("upload_date"),
                "view_count": info.get("view_count"),
            }
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(400, f"Failed to fetch video: {str(e)}")


@app.get("/api/stream")
async def stream_video(url: str, request: Request, format_id: str = None):
    """Proxy or redirect the video stream from YouTube."""
    try:
        stream_url = get_cached_stream_url(url, format_id)
        if not stream_url:
            stream_url = get_cached_stream_url(url, format_id, force_refresh=True)
        if not stream_url:
            from fastapi import HTTPException
            raise HTTPException(502, "No streamable URL found")
    except Exception as e:
        print(f"Stream extraction failed: {e}")
        from fastapi import HTTPException
        raise HTTPException(502, f"Failed to extract stream: {str(e)}")

    # Cloud mode: redirect directly to YouTube CDN (saves bandwidth)
    import os
    if os.environ.get("DIRECT_STREAM"):
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url=stream_url, status_code=302)

    # Local mode: proxy the stream (full control, no ads)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.youtube.com/",
        "Origin": "https://www.youtube.com",
    }
    range_header = request.headers.get("range")
    if range_header:
        headers["Range"] = range_header

    client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0))
    try:
        req = client.build_request("GET", stream_url, headers=headers)
        resp = await client.send(req, stream=True)

        if resp.status_code >= 400:
            await client.aclose()
            from fastapi import HTTPException
            raise HTTPException(502, f"Stream returned {resp.status_code}")

        resp_headers = {
            k: v for k, v in resp.headers.items()
            if k.lower() in (
                "content-type", "content-length", "content-range",
                "accept-ranges", "etag", "last-modified", "cache-control"
            )
        }

        return StreamingResponse(
            resp.aiter_bytes(),
            status_code=resp.status_code,
            headers=resp_headers,
        )
    except httpx.TimeoutException:
        await client.aclose()
        from fastapi import HTTPException
        raise HTTPException(504, "Stream timeout")
    except Exception as e:
        await client.aclose()
        from fastapi import HTTPException
        raise HTTPException(502, f"Stream error: {str(e)}")


@app.get("/api/formats")
async def get_formats(url: str):
    """Get available video formats with resolution info."""
    if not re.search(r'(youtube\.com|youtu\.be)', url):
        from fastapi import HTTPException
        raise HTTPException(400, "Not a valid YouTube URL")

    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            formats = info.get("formats", [])

            seen_heights = set()
            result_formats = []

            for f in formats:
                vcodec = f.get("vcodec") or ""
                height = f.get("height")

                if not height:
                    continue
                if vcodec in ("none", ""):
                    continue

                if height <= 240:
                    group = 240
                elif height <= 360:
                    group = 360
                elif height <= 480:
                    group = 480
                elif height <= 720:
                    group = 720
                elif height <= 1080:
                    group = 1080
                elif height <= 1440:
                    group = 1440
                else:
                    group = 2160

                if group in seen_heights:
                    continue
                seen_heights.add(group)

                format_spec = f"best[height<={group}][ext=mp4]/best[height<={group}]"

                result_formats.append({
                    "format_id": format_spec,
                    "height": group,
                    "ext": "mp4",
                })

            result_formats.sort(key=lambda x: x["height"], reverse=True)
            return {"formats": result_formats}
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(400, f"Failed to fetch formats: {str(e)}")




@app.get("/api/subtitles")
async def get_subtitles(url: str):
    """Get available subtitles for a video."""
    if not re.search(r'(youtube\.com|youtu\.be)', url):
        from fastapi import HTTPException
        raise HTTPException(400, "Not a valid YouTube URL")
    
    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": ["en", "th"],
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            subtitles = info.get("subtitles", {})
            auto_subs = info.get("automatic_captions", {})
            
            result = []
            for lang, subs in subtitles.items():
                for sub in subs:
                    if sub.get("ext") in ["vtt", "srt"]:
                        result.append({
                            "lang": lang,
                            "ext": sub["ext"],
                            "url": sub["url"],
                            "auto": False
                        })
            
            for lang, subs in auto_subs.items():
                for sub in subs:
                    if sub.get("ext") in ["vtt", "srt"]:
                        result.append({
                            "lang": lang,
                            "ext": sub["ext"],
                            "url": sub["url"],
                            "auto": True
                        })
            
            return {"subtitles": result[:20]}  # Limit to 20 subtitles
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(400, f"Failed to fetch subtitles: {str(e)}")


@app.get("/api/download")
async def download_video(url: str, quality: str = "best"):
    """Get download URL for a video."""
    if not re.search(r'(youtube\.com|youtu\.be)', url):
        from fastapi import HTTPException
        raise HTTPException(400, "Not a valid YouTube URL")
    
    format_map = {
        "best": "best[ext=mp4][vcodec!=none][acodec!=none]/best",
        "1080p": "best[height<=1080][ext=mp4]/best[height<=1080]",
        "720p": "best[height<=720][ext=mp4]/best[height<=720]",
        "480p": "best[height<=480][ext=mp4]/best[height<=480]",
        "360p": "best[height<=360][ext=mp4]/best[height<=360]",
        "audio": "bestaudio[ext=m4a]/bestaudio",
    }
    
    format_spec = format_map.get(quality, format_map["best"])
    
    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "skip_download": True,
        "format": format_spec,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            download_url = info.get("url")
            
            if not download_url:
                formats = info.get("formats", [])
                if formats:
                    download_url = formats[-1].get("url")
            
            if download_url:
                return {
                    "url": download_url,
                    "title": info.get("title", ""),
                    "ext": info.get("ext", "mp4"),
                    "filesize": info.get("filesize"),
                }
            else:
                from fastapi import HTTPException
                raise HTTPException(502, "No download URL found")
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(502, f"Failed to get download URL: {str(e)}")


@app.get("/api/search")
async def search_videos(q: str):
    """Search YouTube videos via yt-dlp extractor."""
    search_query = f"ytsearch20:{q}"
    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            results = ydl.extract_info(search_query, download=False)
            entries = results.get("entries", [])
            return {
                "results": [
                    {
                        "title": e.get("title", ""),
                        "url": e.get("url") or f"https://www.youtube.com/watch?v={e.get('id', '')}",
                        "channel": e.get("channel") or e.get("uploader", ""),
                        "channel_id": e.get("channel_id", ""),
                        "channel_url": e.get("channel_url") or e.get("uploader_url", ""),
                        "channel_verified": e.get("channel_is_verified", False),
                        "thumbnail": e.get("thumbnail") or f"https://i.ytimg.com/vi/{e.get('id', '')}/hqdefault.jpg",
                        "duration": e.get("duration"),
                        "views": e.get("view_count"),
                        "id": e.get("id", ""),
                    }
                    for e in entries if e
                ]
            }
    except Exception as e:
        from fastapi import HTTPException
        raise HTTPException(400, f"Search failed: {str(e)}")


@app.get("/manifest.json")
async def manifest():
    """PWA manifest for installability."""
    from fastapi.responses import JSONResponse
    return JSONResponse({
        "name": "No Ads YouTube",
        "short_name": "NoAds",
        "description": "YouTube without ads, no tracking",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0f0f0f",
        "theme_color": "#0f0f0f",
        "orientation": "any",
        "icons": [
            {
                "src": "/icon-192",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any maskable"
            },
            {
                "src": "/icon-512",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any maskable"
            }
        ]
    })


@app.get("/icon-{size}")
async def app_icon(size: int):
    """Generate app icon as SVG (YouTube-style play button)."""
    if size not in (192, 512):
        from fastapi import HTTPException
        raise HTTPException(404, "Icon not found")
    
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}">
  <rect width="{size}" height="{size}" rx="{size//8}" fill="#0f0f0f"/>
  <rect x="{size*0.15}" y="{size*0.25}" width="{size*0.7}" height="{size*0.5}" rx="{size*0.12}" fill="#ff0000"/>
  <polygon points="{size*0.4},{size*0.35} {size*0.4},{size*0.65} {size*0.65},{size*0.5}" fill="#fff"/>
</svg>'''
    
    from fastapi.responses import Response
    return Response(content=svg, media_type="image/svg+xml")


@app.get("/sw.js")
async def service_worker():
    """Minimal service worker for offline caching."""
    js = """
const CACHE_NAME = 'nads-v1';
const ASSETS = ['/', '/manifest.json'];

self.addEventListener('install', e => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE_NAME).then(c => c.addAll(ASSETS)));
});

self.addEventListener('activate', e => {
  e.waitUntil(clients.claim());
});

self.addEventListener('fetch', e => {
  // Network-first for API, cache-first for static
  if (e.request.url.includes('/api/')) {
    e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
  } else {
    e.respondWith(
      caches.match(e.request).then(r => r || fetch(e.request).then(resp => {
        const clone = resp.clone();
        caches.open(CACHE_NAME).then(c => c.put(e.request, clone));
        return resp;
      }))
    );
  }
});
"""
    from fastapi.responses import Response
    return Response(content=js, media_type="application/javascript")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8765, reload=False)
