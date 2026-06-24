"""
Quick tunnel for youtube-noads using pyngrok
Usage: python tunnel.py

This will:
1. Install pyngrok if not present
2. Start ngrok tunnel to localhost:8765
3. Print public URL
"""

import subprocess
import sys
import time
import urllib.request

def install_pyngrok():
    """Install pyngrok using uv (since pip is not available)"""
    print("📦 Installing pyngrok...")
    try:
        subprocess.run(['uv', 'pip', 'install', 'pyngrok'], check=True, capture_output=True)
        print("✅ pyngrok installed!")
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to install pyngrok: {e}")
        print("Try: uv pip install pyngrok")
        sys.exit(1)

def check_server():
    """Check if youtube-noads server is running"""
    try:
        urllib.request.urlopen('http://localhost:8765/', timeout=3)
        return True
    except:
        return False

def start_tunnel():
    """Start ngrok tunnel"""
    try:
        from pyngrok import ngrok
    except ImportError:
        install_pyngrok()
        from pyngrok import ngrok
    
    print("\n🚀 Starting tunnel to localhost:8765...")
    print("This may take a few seconds on first run (downloads ngrok binary)\n")
    
    # Create tunnel
    public_url = ngrok.connect(8765)
    
    print("=" * 60)
    print("✅ TUNNEL ACTIVE!")
    print("=" * 60)
    print(f"\n📱 Public URL: {public_url}")
    print(f"\n📲 Open this URL on your phone to access youtube-noads")
    print(f"   Example: {public_url}/watch?v=...")
    print("\n⚠️  Note:")
    print("   - Free tier: URL changes every restart")
    print("   - Bandwidth limited to 40KB/s (ngrok free)")
    print("   - For better speed, use Cloudflare Tunnel (see setup-tunnel.ps1)")
    print("\n⏹️  Press Ctrl+C to stop the tunnel")
    print("=" * 60)
    
    # Keep running
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\n🛑 Stopping tunnel...")
        ngrok.disconnect(public_url)
        ngrok.kill()
        print("✅ Tunnel closed")

if __name__ == "__main__":
    print("=== youtube-noads Quick Tunnel ===\n")
    
    # Check server
    if not check_server():
        print("⚠️  Server not running on port 8765")
        print("Starting server...\n")
        import os
        os.chdir(os.path.dirname(os.path.abspath(__file__)))
        proc = subprocess.Popen([sys.executable, 'app.py'])
        time.sleep(3)
        if not check_server():
            print("❌ Failed to start server")
            sys.exit(1)
        print("✅ Server started\n")
    
    start_tunnel()
