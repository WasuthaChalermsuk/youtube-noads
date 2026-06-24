#!/usr/bin/env python3
"""Fix JS escaping in Python r-string."""
import re, sys

PATH = r'C:\Users\zeeso\scripts\youtube-noads\app.py'

# Read file
with open(PATH, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# =====================================================================
# Helper: count occurrences for reporting
# =====================================================================

def find_and_replace(old_val, new_val, desc):
    global changes
    count = content.count(old_val)
    if count > 0:
        content = content.replace(old_val, new_val)
        changes += count
        print(f"  {desc}: replaced {count} occurrence(s)")
        print(f"    old (repr): {repr(old_val[:60])}")
        print(f"    new (repr): {repr(new_val[:60])}")
    else:
        # Try to find similar patterns
        print(f"  {desc}: NOT FOUND")
        # Show what's around there
        for m in re.finditer(re.escape(old_val[:10]).replace(r'\ ', ' '), content):
            print(f"    nearby: {repr(content[m.start():m.start()+60])}")
    return content

# =====================================================================
# Fix 1: Video card onclick handlers (lines 568, 733, 1232)
# Old in file: hash=\\'#/watch?url=...'\\'\\">
#   where \\' is TWO backslash chars + quote
#   and   \\"> is TWO backslash chars + ">
# New in file: hash=\\'#/watch?url=...'\\'\\">
#   where \' is ONE backslash char + quote
#   and   \"> is ONE backslash char + ">
#
# In Python string: \\\\' = TWO backslashes + quote (old)
# In Python string: \\' = ONE backslash + quote (new)
# =====================================================================

print("\n=== Fix 1: hash= onclick patterns ===")

# Pattern: window.location.hash=\\'#/watch?url=
# The \\' between hash= and # needs to become \'
old_hash = "window.location.hash=\\'#/watch"
new_hash = "window.location.hash=\\'#/watch"
content = find_and_replace(old_hash, new_hash, "hash=\\'#/watch")

# Pattern at end: '\\'\\"> 
# The \\'\\"> needs to become \'\\">  (actually \'\\"> = \' + \">)
old_end = "'\\'\\\">"
new_end = "'\\'\\\">"
content = find_and_replace(old_end, new_end, "'\\'\\\">")

# Also fix variant with spaces around vu
old_spaced = "vu + '\\'\\\">"
new_spaced = "vu + '\\'\\\">"
content = find_and_replace(old_spaced, new_spaced, "vu + '\\'\\\">")

# And with '+' directly
old_plus = "+'\\'\\\">"
new_plus = "+'\\'\\\">"
content = find_and_replace(old_plus, new_plus, "+'\\'\\\">")

# =====================================================================
# Fix 2: Card channel onclick (line 582)
# =====================================================================
print("\n=== Fix 2: channel onclick ===")

old_chan = "window.location.hash=\\'#/?q='
new_chan = "window.location.hash=\\'#/?q='
content = find_and_replace(old_chan, new_chan, "hash=\\'#/?q=")

# This is tricky because of single quotes. Let me check what's actually in the file.
# The file contains: hash=\\'#/?q='+encodeURIComponent
# Wait, the read_file showed: hash=\\'#/?q='+encodeURIComponent
# So the \\' before #/?q also needs fixing
idx = content.find("hash=\\#/?q=")
if idx >= 0:
    print(f"  Found hash=/* at pos {idx}")
else:
    print(f"  Checking hash patterns:")
    for m in re.finditer(r'window\.location\.hash(.*?)(?:#|$)', content):
        snippet = content[m.start():m.start()+40]
        print(f"    {repr(snippet)}")

# Let me find what's actually in the file around the channel onclick
chan_idx = content.find("event.stopPropagation();window.location.hash")
if chan_idx >= 0:
    snippet = content[chan_idx:chan_idx+80]
    print(f"  Channel onclick found: {repr(snippet)}")

# =====================================================================
# Fix 3: onerror handlers (lines 571, 736, 1235)
# =====================================================================
print("\n=== Fix 3: onerror handlers ===")

old_onerr = "onerror=\"this.parentNode.innerHTML=\\'<div class=thumb-placeholder>"
new_onerr = "onerror=\"this.parentNode.innerHTML=\\'<div class=thumb-placeholder>"
content = find_and_replace(old_onerr, new_onerr, "onerror innerHTML=\\'<div")

# End of onerror: movie</div>\\'\\">
old_onerr_end = "</div>\\'\\\">"
new_onerr_end = "</div>\\'\\\">"
content = find_and_replace(old_onerr_end, new_onerr_end, "onerror end </div>\\'\\\">")

# =====================================================================
# Fix 4: Quality selector (lines 1006, 1014) - \\\\' -> \\'
# Old in file: \\\\'auto\\\\' (4 backslashes + quote)
# New in file: \\'auto\\' (1 backslash + quote)
# =====================================================================
print("\n=== Fix 4: Quality selector ===")

old_q_auto = "\\\\'auto\\\\'"
new_q_auto = "\\'auto\\'"
content = find_and_replace(old_q_auto, new_q_auto, "selectQuality(\\\\'auto\\\\' -> selectQuality(\\'auto\\'")

# \\\\'' -> \\'' (the second argument quote)
old_q_dq = "\\\\''"
new_q_dq = "\\''"
content = find_and_replace(old_q_dq, new_q_dq, "\\\\'' -> \\''")

# '\\\\')\"> -> '\\')\"> (end of line)
old_q_end = "'\\\\')\\\">"
new_q_end = "'\\')\\\">"
content = find_and_replace(old_q_end, new_q_end, "'\\\\')\\\"> -> '\\')\\\">")

# Format quality lines: \\\\'' + f.format_id + '\\\\',\\\\''
old_q_fmt = "\\\\'"
new_q_fmt = "\\'"
# But we need to be careful - don't replace \\' in .replace(/'/g,"\\'")
# Let me check the context first
fmt_idx = content.find("f.format_id")
if fmt_idx >= 0:
    snippet = content[fmt_idx-30:fmt_idx+60]
    print(f"  Format context: {repr(snippet)}")

# =====================================================================
# Fix 5: unsubscribe button (line 1219)
# \\'' -> \\'' (fix double-backslash before quote)
# And fix the \"\\'\" -> "\\'" (remove backslash before JS string double-quote)
# =====================================================================
print("\n=== Fix 5: unsubscribe button ===")

# Check what's around unsubscribeChannel
unsub_idx = content.find("unsubscribeChannel")
if unsub_idx >= 0:
    snippet = content[unsub_idx:unsub_idx+100]
    print(f"  unsubscribeChannel context: {repr(snippet)}")
    
    # Fix backslash before quote in onclick argument
    # Pattern: onclick="unsubscribeChannel(\\'' + esc(ch).replace(/'/g,\"\\'\") + '\\')\">
    # Should be: onclick="unsubscribeChannel(\'' + esc(ch).replace(/'/g,"\\'") + '\')">
    old_unsub = "unsubscribeChannel(\\''"
    new_unsub = "unsubscribeChannel(\\''"
    if old_unsub in content:
        # These are same... need different approach
        pass
    
    # Fix \" around replace argument - should be " not \"
    old_replace_quotes = '\\"\\\\\'\\"'
    new_replace_quotes = '"\\\\\'"'
    content = find_and_replace(old_replace_quotes, new_replace_quotes, "replace() quote escaping")

# =====================================================================
# Verify no remaining issues
# =====================================================================
print("\n=== Verification ===")

# Check remaining 4-backslash patterns
remaining_4bs = content.count("\\\\\\\\'")
print(f"  Remaining \\\\' (4bs+quote): {remaining_4bs}")

# Check if there are still \\'> patterns (should be \')
remaining_2bs = content.count("\\\\'")
print(f"  Remaining occurrences of \\\\' (2bs+quote): {remaining_2bs}")

# Let me find all \\' patterns to inspect
for m in re.finditer(r"\\\\'", content):
    pos = m.start()
    context = content[max(0,pos-20):pos+30]
    # Skip if it's in .replace(/'/g,"\\'")
    if "replace" in context[m.start()-pos+20-15:pos-start+20+15]:
        continue
    print(f"  \\\\' at pos {pos}: ..., {repr(context)}, ...")

print(f"\nTotal replacements: {changes}")

# Write back
with open(PATH, 'w', encoding='utf-8') as f:
    f.write(content)
print(f"File written to {PATH}")
